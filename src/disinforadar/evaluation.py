"""Chronological campaign evaluation with causal budgets and explicit labels.

This evaluates coordination review candidates, not automated maliciousness decisions.
Run ``python -m disinforadar.evaluation --help`` for the file-based interface.
"""

import argparse
import json
import math
import statistics
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from . import __version__
from .contracts import PostEvent, utc_now
from .coordination import coordination_snapshot
from .investigation import digest
from .scoring import CONFIG

VERSION = "campaign-replay-v1"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Milestone(StrictModel):
    at: datetime
    definition: str = Field(min_length=10, max_length=2000)
    evidence: str = Field(min_length=5, max_length=2000)

    @field_validator("at")
    @classmethod
    def timezone_required(cls, value):
        return PostEvent.timezone_required(value)


class Episode(StrictModel):
    id: str = Field(min_length=1, max_length=160)
    kind: Literal["coordinated", "organic"]
    intent: Literal["benign", "harmful", "unknown"]
    member_posts: list[str] = Field(min_length=1, max_length=5000)
    label_evidence: list[str] = Field(min_length=1, max_length=20)
    milestone: Milestone | None = None


class Manifest(StrictModel):
    schema_version: Literal[1] = 1
    dataset_id: str = Field(min_length=1, max_length=160)
    split: Literal["development", "test", "synthetic"]
    synthetic: bool
    annotation_coverage: Literal["exhaustive", "partial"]
    annotation_protocol: str = Field(min_length=20, max_length=4000)
    evaluation_start: datetime | None = None
    evaluation_end: datetime | None = None
    episodes: list[Episode] = Field(min_length=1, max_length=300)

    @field_validator("evaluation_start", "evaluation_end")
    @classmethod
    def timezone_required(cls, value):
        return PostEvent.timezone_required(value)

    @model_validator(mode="after")
    def synthetic_split(self):
        if self.synthetic != (self.split == "synthetic"):
            raise ValueError("Synthetic benchmarks must use the synthetic split")
        if (self.evaluation_start is None) != (self.evaluation_end is None):
            raise ValueError("Supply both evaluation_start and evaluation_end")
        if not self.synthetic and self.evaluation_start is None:
            raise ValueError("Real benchmarks require an explicit monitoring horizon")
        if self.evaluation_start and self.evaluation_end < self.evaluation_start:
            raise ValueError("Evaluation end precedes its start")
        return self


class Policy(StrictModel):
    version: str = "review-policy-v1"
    coordination_threshold: float = Field(default=0.6, ge=0, le=1)
    cadence_seconds: int = Field(default=30, ge=1, le=3600)
    alerts_per_utc_day: int = Field(default=20, ge=1, le=1000)
    episode_account_jaccard: float = Field(default=0.5, gt=0, le=1)
    minimum_anchor_retention: float = Field(default=0.5, gt=0, le=1)
    minimum_matching_accounts: int = Field(default=3, ge=3, le=100)
    matching_account_purity: float = Field(default=0.6, gt=0.5, le=1)


def _validate_corpus(posts, manifest):
    if not 1 <= len(posts) <= 5000:
        raise ValueError("Benchmark requires 1–5,000 observations")
    indexed = {p.identity: p for p in posts}
    if len(indexed) != len(posts):
        raise ValueError(
            "Duplicate observation identities must be resolved before evaluation"
        )
    if any(p.is_demo != manifest.synthetic for p in posts):
        raise ValueError("Observation synthetic flags must match the manifest")
    labels = {}
    ids = set()
    for episode in manifest.episodes:
        if episode.id in ids:
            raise ValueError("Episode IDs must be unique")
        ids.add(episode.id)
        for identity in episode.member_posts:
            if identity not in indexed:
                raise ValueError(
                    f"Annotation references missing observation: {identity}"
                )
            if identity in labels:
                raise ValueError(
                    "Each observation must have one exclusive episode label"
                )
            labels[identity] = episode.id
    if manifest.annotation_coverage == "exhaustive" and set(labels) != set(indexed):
        raise ValueError("Exhaustive annotation must label every observation")
    return indexed, labels


def replay(posts, manifest, policy=None, config=None):
    """Emit candidates online; labels are used only after emission for matching."""
    manifest = Manifest.model_validate(manifest)
    policy = Policy.model_validate(policy or {})
    config = json.loads(json.dumps(config or CONFIG))
    indexed, labels = _validate_corpus(posts, manifest)
    available = {
        p.identity: max(p.created_at, p.observed_at or p.created_at) for p in posts
    }
    first_available, last_available = min(available.values()), max(available.values())
    start = manifest.evaluation_start or first_available
    inferred_ticks = math.ceil(
        (last_available - start).total_seconds() / policy.cadence_seconds
    )
    end = manifest.evaluation_end or start + timedelta(
        seconds=inferred_ticks * policy.cadence_seconds
    )
    tick_count = math.floor((end - start).total_seconds() / policy.cadence_seconds) + 1
    if tick_count > 2000:
        raise ValueError(
            "Replay is limited to 2,000 ticks; split the corpus or increase cadence"
        )
    # Explicit horizons admit only scheduled polls at/before their endpoint.
    # Without one, the observation span rounds up to the next scheduled poll.
    ticks = [
        start + timedelta(seconds=i * policy.cadence_seconds) for i in range(tick_count)
    ]
    tracks = []
    emitted = []
    daily = Counter()
    truncated_ticks = 0
    suppressed = set()
    suppressed_ticks = 0
    for tick in ticks:
        snapshot = coordination_snapshot(posts, tick, config=config)
        truncated_ticks += int(snapshot["truncated"])
        used_tracks = set()
        for candidate in snapshot["campaigns"]:
            if candidate["signals"]["coordination"] < policy.coordination_threshold:
                continue
            accounts = set(candidate["accounts"])
            eligible = []
            for track in tracks:
                if (
                    track["id"] in used_tracks
                    or (tick - track["last_seen"]).total_seconds()
                    > config["coordination"]["window_seconds"]
                ):
                    continue
                overlap = len(accounts & track["accounts"]) / len(
                    accounts | track["accounts"]
                )
                anchor_retention = len(accounts & track["anchor_accounts"]) / len(
                    track["anchor_accounts"]
                )
                if (
                    overlap >= policy.episode_account_jaccard
                    and anchor_retention >= policy.minimum_anchor_retention
                ):
                    eligible.append((overlap, track))
            if eligible:
                # Greedy, causal lineage: strongest account overlap, stable creation order.
                track = sorted(eligible, key=lambda item: (-item[0], item[1]["id"]))[0][
                    1
                ]
                track["last_seen"] = tick
                track["accounts"] = accounts
            else:
                track = {
                    "id": len(tracks) + 1,
                    "accounts": accounts,
                    "anchor_accounts": accounts.copy(),
                    "last_seen": tick,
                    "emitted": False,
                }
                tracks.append(track)
            used_tracks.add(track["id"])
            if track["emitted"]:
                continue
            day = tick.date().isoformat()
            if daily[day] >= policy.alerts_per_utc_day:
                suppressed.add(track["id"])
                suppressed_ticks += 1
                continue
            daily[day] += 1
            track["emitted"] = True
            emitted.append(
                {
                    "id": f"A{len(emitted) + 1:04}",
                    "track_id": track["id"],
                    "emitted_at": tick.isoformat(),
                    "candidate": candidate,
                }
            )

    episodes = {e.id: e for e in manifest.episodes}
    detected = {}
    outcomes = Counter()
    intent_workload = Counter()
    for alert in emitted:
        candidate = alert["candidate"]
        support = {}
        for identity in candidate["post_ids"]:
            if identity in labels:
                support.setdefault(labels[identity], set()).add(
                    indexed[identity].author_identity
                )
        matches = [
            (len(accounts) / candidate["account_count"], len(accounts), identity)
            for identity, accounts in support.items()
            if len(accounts) >= policy.minimum_matching_accounts
            and len(accounts) / candidate["account_count"]
            >= policy.matching_account_purity
        ]
        if not matches:
            outcome = (
                "false_alert"
                if manifest.annotation_coverage == "exhaustive"
                else "unreviewed"
            )
            alert["match"] = None
            intent_workload["unmatched"] += 1
        else:
            purity, count, identity = sorted(
                matches, key=lambda m: (-m[0], -m[1], m[2])
            )[0]
            episode = episodes[identity]
            alert["match"] = {
                "episode_id": identity,
                "account_purity": purity,
                "matching_accounts": count,
                "intent": episode.intent,
                "kind": episode.kind,
            }
            intent_workload[episode.intent] += 1
            if episode.kind == "organic":
                outcome = "false_alert"
            elif identity in detected:
                outcome = "duplicate_alert"
            else:
                outcome = "true_positive"
                detected[identity] = alert
        alert["outcome"] = outcome
        outcomes[outcome] += 1

    results = []
    lead_times = []
    early = Counter()
    positives = [e for e in manifest.episodes if e.kind == "coordinated"]
    milestone_count = sum(e.milestone is not None for e in positives)
    for episode in positives:
        alert = detected.get(episode.id)
        at = datetime.fromisoformat(alert["emitted_at"]) if alert else None
        episode_first_available = min(available[i] for i in episode.member_posts)
        lead = (
            (episode.milestone.at - at).total_seconds()
            if at and episode.milestone
            else None
        )
        if lead is not None:
            lead_times.append(lead)
            for horizon in (0, 60, 300):
                early[horizon] += int(lead >= horizon)
        results.append(
            {
                "episode_id": episode.id,
                "intent": episode.intent,
                "detected": alert is not None,
                "first_alert_at": alert["emitted_at"] if alert else None,
                "alert_id": alert["id"] if alert else None,
                "delay_from_first_available_seconds": (
                    at - episode_first_available
                ).total_seconds()
                if at
                else None,
                "lead_seconds": lead,
                "milestone": episode.milestone.model_dump(mode="json")
                if episode.milestone
                else None,
            }
        )

    total = len(emitted)
    tp = outcomes["true_positive"]
    hours = (end - start).total_seconds() / 3600
    missing_times = sum(p.observed_at is None for p in posts)
    availability_policy = (
        "publication_time_proxy"
        if missing_times == len(posts)
        else "mixed_observed_and_publication_time_proxy"
        if missing_times
        else "observed_availability"
    )
    report = {
        "schema_version": 1,
        "evaluation_version": VERSION,
        "application_version": __version__,
        "generated_at": utc_now().isoformat(),
        "evidence_status": "synthetic_mechanics_only"
        if manifest.synthetic
        else "evaluation_on_supplied_annotations_not_independently_verified",
        "task": "Detect independently labeled coordination; benign organized sharing is a coordination positive. Intent is a separate workload diagnostic.",
        "recall_scope": "All labeled coordinated episodes in the manifest; not population recall or harmfulness recall",
        "warning_time_semantics": "Retrospective replay lead time under publication-time assumptions"
        if missing_times
        else "Observed-availability replay lead time; not measured notification latency",
        "manifest": manifest.model_dump(mode="json"),
        "policy": policy.model_dump(),
        "configuration": config,
        "provenance": {
            "observations_hash": digest(
                [
                    p.model_dump(mode="json")
                    for p in sorted(posts, key=lambda p: p.identity)
                ]
            ),
            "manifest_hash": digest(manifest.model_dump(mode="json")),
            "policy_hash": digest(policy.model_dump()),
            "code_hashes": {
                name: digest((Path(__file__).parent / name).read_text())
                for name in (
                    "evaluation.py",
                    "coordination.py",
                    "scoring.py",
                    "contracts.py",
                    "investigation.py",
                )
            },
        },
        "capture": {
            "observations": len(posts),
            "labeled_observations": len(labels),
            "missing_observation_times": missing_times,
            "availability_policy": availability_policy,
            "horizon_policy": "explicit_monitoring_horizon"
            if manifest.evaluation_start
            else "inferred_observation_span_only",
            "warmup_policy": "Pre-start observations may support the first poll only while eligible under the normal cutoff/window rule",
            "matching_deadline": end.isoformat(),
            "start": start.isoformat(),
            "first_observation_available_at": first_available.isoformat(),
            "last_observation_available_at": last_available.isoformat(),
            "end": end.isoformat(),
            "last_scheduled_poll": ticks[-1].isoformat(),
            "ticks": len(ticks),
            "truncated_ticks": truncated_ticks,
            "budget_suppressed_tracks": len(suppressed),
            "budget_suppressed_candidate_ticks": suppressed_ticks,
            "daily_emitted": dict(daily),
        },
        "metrics": {
            "positive_coordination_episodes": len(positives),
            "detected_episodes": tp,
            "missed_episodes": len(positives) - tp,
            "emitted_alerts": total,
            "false_alerts": outcomes["false_alert"],
            "duplicate_alerts": outcomes["duplicate_alert"],
            "unreviewed_alerts": outcomes["unreviewed"],
            "coordination_recall": tp / len(positives) if positives else None,
            "actionable_coordination_precision": tp / total
            if total and manifest.annotation_coverage == "exhaustive"
            else None,
            "false_alerts_per_capture_hour": outcomes["false_alert"] / hours
            if hours and manifest.annotation_coverage == "exhaustive"
            else None,
            "intent_workload_alerts": {
                k: intent_workload[k]
                for k in ("benign", "harmful", "unknown", "unmatched")
            },
            "positive_episodes_with_milestones": milestone_count,
            "detected_episodes_with_milestones": len(lead_times),
            "median_lead_seconds_detected_only": statistics.median(lead_times)
            if lead_times
            else None,
            "early_recall": {
                str(h): early[h] / milestone_count if milestone_count else None
                for h in (0, 60, 300)
            },
        },
        "episodes": results,
        "alerts": emitted,
        "limitations": [
            "Annotation quality and label evidence require independent human review; this runner does not verify them.",
            "No maliciousness classifier is evaluated. High coordination scores can describe legitimate activity.",
            "Missing observation timestamps imply publication-time retrospective replay, not measured live warning performance.",
            "Alert lineage uses greedy account-Jaccard overlap with a one-window expiry; merges, splits, and recurrent groups need further validation.",
            "Lineage must retain the configured fraction of its initial account anchor, preventing unlimited drift; large changes can produce duplicate alerts.",
            "First emitted component is frozen for matching; future membership cannot improve its attribution or warning time.",
            "An initially unmatched emitted component remains unmatched even if the linked track later strengthens. Such updates are not new emitted alerts under this policy.",
            "All labeled coordination episodes remain in recall, including those with insufficient observable support.",
            "Precision counts duplicates in its denominator. Partial annotation suppresses precision and false-alert rates.",
            "Milestones must be declared independently; detected-only median lead time must be read alongside misses and early recall.",
            "Policies must be selected on development data and frozen before test evaluation. Repeated test tuning invalidates held-out claims.",
            "Score, matching-purity and lineage thresholds are unvalidated policy settings, not probabilities.",
            "Without an explicit horizon, exposure covers only the rounded observation span and excludes unknown quiet periods.",
            "All manifest coordination episodes are scored against the common horizon deadline; milestones are reference times, not separate matching deadlines.",
            "Exhaustive annotation concerns the observed corpus and does not imply complete platform collection.",
            "The evaluated emission/budget policy is experimental; dashboard candidate persistence is not a deployed notification service.",
        ],
    }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--posts",
        type=Path,
        required=True,
        help="Raw PostEvent JSONL, at most 5,000 observations/10 MB",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        required=True,
        help="Independent episode labels and milestone definitions",
    )
    parser.add_argument(
        "--policy",
        type=Path,
        required=True,
        help="Frozen policy JSON, selected on development cases",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="New report JSON; existing files are never overwritten",
    )
    args = parser.parse_args()
    try:
        if args.posts.stat().st_size > 10_000_000:
            raise ValueError("Observation file exceeds 10 MB")
        lines = [
            line
            for line in args.posts.read_text(encoding="utf-8-sig").splitlines()
            if line.strip()
        ]
        if len(lines) > 5000:
            raise ValueError("Observation file exceeds 5,000 records")
        posts = [PostEvent.model_validate_json(line) for line in lines]
        report = replay(
            posts,
            json.loads(args.manifest.read_text()),
            json.loads(args.policy.read_text()),
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2, allow_nan=False)
        print(
            json.dumps(
                {
                    "output": str(args.output),
                    "evidence_status": report["evidence_status"],
                    "metrics": report["metrics"],
                },
                indent=2,
            )
        )
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Evaluation failed: {exc}\n")


if __name__ == "__main__":
    main()
