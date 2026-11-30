import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from disinforadar.contracts import PostEvent
from disinforadar.evaluation import replay


def fixture():
    posts = [
        PostEvent.model_validate_json(line)
        for line in Path("examples/benchmark_posts.jsonl").read_text().splitlines()
    ]
    manifest = json.loads(Path("examples/benchmark_manifest.json").read_text())
    return posts, manifest


def test_hand_derived_coordination_metrics_and_signed_warning_times():
    posts, manifest = fixture()
    report = replay(posts, manifest)
    metrics = report["metrics"]
    assert report["evidence_status"] == "synthetic_mechanics_only"
    assert (
        report["capture"]["first_observation_available_at"]
        == "2026-11-28T10:00:00+00:00"
    )
    assert metrics["positive_coordination_episodes"] == 3
    assert metrics["detected_episodes"] == 2
    assert metrics["missed_episodes"] == 1
    assert metrics["emitted_alerts"] == 3
    assert metrics["false_alerts"] == 1
    assert metrics["duplicate_alerts"] == 0
    assert metrics["actionable_coordination_precision"] == pytest.approx(2 / 3)
    assert metrics["coordination_recall"] == pytest.approx(2 / 3)
    assert metrics["intent_workload_alerts"] == {
        "benign": 2,
        "harmful": 1,
        "unknown": 0,
        "unmatched": 0,
    }
    episodes = {e["episode_id"]: e for e in report["episodes"]}
    assert episodes["organized-benign-exercise"]["lead_seconds"] == 60
    assert episodes["fictional-scripted-campaign"]["lead_seconds"] == -30
    assert episodes["insufficient-observable-support"]["lead_seconds"] is None
    assert metrics["median_lead_seconds_detected_only"] == 15
    assert metrics["early_recall"]["0"] == pytest.approx(1 / 3)
    assert metrics["early_recall"]["60"] == pytest.approx(1 / 3)
    assert metrics["early_recall"]["300"] == 0


def test_online_budget_does_not_retroactively_choose_later_candidates():
    posts, manifest = fixture()
    report = replay(posts, manifest, {"alerts_per_utc_day": 1})
    assert report["metrics"]["emitted_alerts"] == 1
    assert report["alerts"][0]["match"]["episode_id"] == "organized-benign-exercise"
    assert report["capture"]["budget_suppressed_tracks"] == 2
    assert report["metrics"]["coordination_recall"] == pytest.approx(1 / 3)
    assert report["metrics"]["intent_workload_alerts"]["harmful"] == 0


def test_observation_delay_changes_emitted_warning_time():
    posts, manifest = fixture()
    posts = [
        p.model_copy(
            update={
                "observed_at": datetime(2026, 11, 28, 10, 6, 15, tzinfo=timezone.utc)
            }
        )
        if p.post_id == "case-c"
        else p
        for p in posts
    ]
    report = replay(posts, manifest)
    episode = next(
        e
        for e in report["episodes"]
        if e["episode_id"] == "fictional-scripted-campaign"
    )
    assert episode["first_alert_at"] == "2026-11-28T10:06:30+00:00"
    assert episode["lead_seconds"] == -120


def test_partial_annotations_do_not_turn_unmatched_alerts_into_false_positives():
    posts, manifest = fixture()
    manifest["annotation_coverage"] = "partial"
    manifest["episodes"] = [
        e for e in manifest["episodes"] if e["id"] != "independent-news-readers"
    ]
    metrics = replay(posts, manifest)["metrics"]
    assert metrics["unreviewed_alerts"] == 1
    assert metrics["false_alerts"] == 0
    assert metrics["actionable_coordination_precision"] is None
    assert metrics["false_alerts_per_capture_hour"] is None


def test_evolving_account_membership_is_one_causal_episode():
    posts, manifest = fixture()
    extra = posts[0].model_copy(
        update={
            "post_id": "demo-d1",
            "account_id": "demo-d",
            "created_at": datetime(2026, 11, 28, 10, 1, 10, tzinfo=timezone.utc),
        }
    )
    posts.append(extra)
    manifest["episodes"][0]["member_posts"].append(extra.identity)
    report = replay(posts, manifest)
    benign_alerts = [
        a
        for a in report["alerts"]
        if a["match"] and a["match"]["episode_id"] == "organized-benign-exercise"
    ]
    assert len(benign_alerts) == 1
    assert extra.identity not in benign_alerts[0]["candidate"]["post_ids"]


def test_manifest_integrity_and_zero_denominators():
    posts, manifest = fixture()
    with pytest.raises(ValueError, match="Duplicate"):
        replay(posts + [posts[0]], manifest)
    manifest["episodes"][0]["member_posts"].append("synthetic:missing")
    with pytest.raises(ValueError, match="missing"):
        replay(posts, manifest)
    posts, manifest = fixture()
    manifest["episodes"][1]["member_posts"].append(posts[0].identity)
    with pytest.raises(ValueError, match="exclusive"):
        replay(posts, manifest)
    posts, manifest = fixture()
    metrics = replay(posts, manifest, {"coordination_threshold": 1})["metrics"]
    assert metrics["emitted_alerts"] == 0
    assert metrics["actionable_coordination_precision"] is None
    assert metrics["coordination_recall"] == 0
    assert metrics["median_lead_seconds_detected_only"] is None


def test_recurrent_duplicate_consumes_budget_without_extra_credit():
    posts, manifest = fixture()
    for original in posts[:3]:
        repeat = original.model_copy(
            update={
                "post_id": "repeat-" + original.post_id,
                "created_at": original.created_at.replace(minute=40),
            }
        )
        manifest["episodes"][0]["member_posts"].append(repeat.identity)
        posts.append(repeat)
    report = replay(posts, manifest)
    assert report["metrics"]["emitted_alerts"] == 4
    assert report["metrics"]["duplicate_alerts"] == 1
    assert report["metrics"]["detected_episodes"] == 2
    assert report["metrics"]["actionable_coordination_precision"] == 0.5
    assert report["alerts"][-1]["outcome"] == "duplicate_alert"
    assert report["episodes"][0]["first_alert_at"] == "2026-11-28T10:01:00+00:00"


def test_explicit_quiet_horizon_allows_budget_reset_at_actual_later_tick():
    posts, original = fixture()
    chosen = posts[:3] + posts[8:11]
    start = datetime(2026, 11, 28, 23, 58, tzinfo=timezone.utc)
    chosen = [
        p.model_copy(
            update={
                "created_at": start + timedelta(seconds=(i // 3) * 60 + (i % 3) * 5)
            }
        )
        for i, p in enumerate(chosen)
    ]
    manifest = {
        **original,
        "episodes": [original["episodes"][0], original["episodes"][2]],
        "evaluation_start": start.isoformat(),
        "evaluation_end": (start + timedelta(minutes=3)).isoformat(),
    }
    manifest["episodes"][0]["member_posts"] = [p.identity for p in chosen[:3]]
    for episode in manifest["episodes"]:
        episode["milestone"] = None
    report = replay(chosen, manifest, {"alerts_per_utc_day": 1})
    assert report["capture"]["horizon_policy"] == "explicit_monitoring_horizon"
    assert report["capture"]["budget_suppressed_tracks"] == 1
    assert report["capture"]["daily_emitted"] == {"2026-11-28": 1, "2026-11-29": 1}
    assert report["alerts"][0]["emitted_at"] == "2026-11-28T23:58:30+00:00"
    assert report["alerts"][1]["emitted_at"] == "2026-11-29T00:00:00+00:00"
    assert report["metrics"]["detected_episodes"] == 2
    # A final partial interval does not create an extra, unscheduled poll.
    manifest["evaluation_end"] = "2026-11-28T23:59:45Z"
    shorter = replay(chosen, manifest, {"alerts_per_utc_day": 1})
    assert shorter["capture"]["last_scheduled_poll"] == "2026-11-28T23:59:30+00:00"
    assert shorter["metrics"]["detected_episodes"] == 1


def test_long_horizon_fails_instead_of_silently_truncating_and_times_are_explicit():
    posts, manifest = fixture()
    report = replay(posts, manifest)
    assert report["capture"]["availability_policy"] == "publication_time_proxy"
    assert "publication-time" in report["warning_time_semantics"]
    assert report["capture"]["horizon_policy"] == "inferred_observation_span_only"
    manifest["evaluation_start"] = "2026-11-28T10:00:00Z"
    manifest["evaluation_end"] = "2026-11-29T10:00:00Z"
    with pytest.raises(ValueError, match="2,000 ticks"):
        replay(posts, manifest)
    manifest.pop("evaluation_end")
    with pytest.raises(ValueError, match="both evaluation"):
        replay(posts, manifest)
    posts, manifest = fixture()
    manifest.update(synthetic=False, split="development")
    with pytest.raises(ValueError, match="explicit monitoring horizon"):
        replay(posts, manifest)


def test_warmup_and_manifest_scope_under_explicit_horizon():
    posts, manifest = fixture()
    manifest.update(
        evaluation_start="2026-11-28T10:01:00Z", evaluation_end="2026-11-28T10:01:00Z"
    )
    report = replay(posts, manifest)
    assert report["alerts"][0]["emitted_at"] == "2026-11-28T10:01:00+00:00"
    assert report["alerts"][0]["match"]["episode_id"] == "organized-benign-exercise"
    # All declared positives remain in scope; future/out-of-horizon episodes are not silently excluded.
    assert report["metrics"]["positive_coordination_episodes"] == 3
    assert report["metrics"]["detected_episodes"] == 1
    assert report["metrics"]["missed_episodes"] == 2
    assert report["metrics"]["false_alerts_per_capture_hour"] is None
    assert (
        report["capture"]["first_observation_available_at"]
        == "2026-11-28T10:00:00+00:00"
    )


def test_lineage_cannot_drift_away_from_all_original_accounts(monkeypatch):
    posts, manifest = fixture()
    original = posts[0]
    posts = [
        original.model_copy(
            update={
                "post_id": str(i),
                "account_id": str(i),
                "created_at": original.created_at
                + timedelta(seconds=max(0, i - 2) * 30),
            }
        )
        for i in range(5)
    ]
    manifest["episodes"] = [
        {
            "id": "control",
            "kind": "organic",
            "intent": "benign",
            "member_posts": [p.identity for p in posts],
            "label_evidence": ["Synthetic lineage-drift control."],
        }
    ]

    def controlled_candidates(events, cutoff, config):
        step = int((cutoff - original.created_at).total_seconds()) // 30
        members = events[step : step + 3]
        return {
            "truncated": False,
            "campaigns": [
                {
                    "id": str(step),
                    "accounts": [p.author_identity for p in members],
                    "account_count": 3,
                    "post_ids": [p.identity for p in members],
                    "signals": {"coordination": 0.7},
                }
            ],
        }

    monkeypatch.setattr(
        "disinforadar.evaluation.coordination_snapshot", controlled_candidates
    )
    report = replay(posts, manifest)
    # ABC -> BCD may continue; CDE has lost two of the original three anchors.
    assert len(report["alerts"]) == 2
    assert report["alerts"][1]["emitted_at"] == "2026-11-28T10:01:00+00:00"
