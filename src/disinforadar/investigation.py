"""Bounded, deterministic evidence briefs. No LLM or external retrieval is used."""

import hashlib
import json
from datetime import datetime

from .contracts import PostEvent, utc_now

VERSION = "bounded-evidence-v1"


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def build_brief(run, snapshot, campaign_id, records):
    """Freeze the exact eligible members and edges; reject incomplete provenance."""
    campaign = next((c for c in snapshot["campaigns"] if c["id"] == campaign_id), None)
    if campaign is None:
        raise LookupError("Candidate does not exist at this cutoff")
    cutoff = datetime.fromisoformat(snapshot["cutoff"])
    selected = {}
    for record in records:
        post = PostEvent.model_validate(record["post"])
        if post.identity in campaign["post_ids"]:
            if post.identity in selected:
                raise ValueError("Duplicate evidence identity")
            if (
                post.created_at > cutoff
                or (post.observed_at and post.observed_at > cutoff)
                or (cutoff - post.created_at).total_seconds()
                > snapshot["window_seconds"]
            ):
                raise ValueError("Evidence falls outside the analytical cutoff/window")
            if hashlib.sha256(post.text.encode()).hexdigest() != record["input_hash"]:
                raise ValueError("Stored input hash does not match evidence")
            selected[post.identity] = (post, record)
    if set(selected) != set(campaign["post_ids"]):
        raise ValueError("Candidate evidence is incomplete")
    accounts = {p.author_identity for p, _ in selected.values()}
    if (
        accounts != set(campaign["accounts"])
        or len(accounts) != campaign["account_count"]
        or len(selected) != campaign["post_count"]
    ):
        raise ValueError("Candidate counts do not match captured evidence")

    ledger = []
    refs = {}
    for i, (identity, (post, record)) in enumerate(sorted(selected.items()), 1):
        ref = f"P{i:03}"
        refs[identity] = ref
        ledger.append(
            {
                "id": ref,
                "post_id": identity,
                "account_id": post.author_identity,
                "created_at": post.created_at.isoformat(),
                "observed_at": post.observed_at.isoformat()
                if post.observed_at
                else None,
                "availability_assumed": post.observed_at is None,
                "text_excerpt": post.text[:500],
                "excerpt_truncated": len(post.text) > 500,
                "source_url": post.url,
                "input_hash": record["input_hash"],
                "record_hash": digest(record),
            }
        )
    relationships = []
    for i, edge in enumerate(campaign["evidence"], 1):
        if not {edge["source_post"], edge["target_post"]} <= selected.keys():
            raise ValueError("Relationship references missing evidence")
        source = selected[edge["source_post"]][0]
        target = selected[edge["target_post"]][0]
        if (
            source.author_identity != edge["source_account"]
            or target.author_identity != edge["target_account"]
            or source.author_identity == target.author_identity
            or abs((source.created_at - target.created_at).total_seconds())
            != edge["delta_seconds"]
            or datetime.fromisoformat(edge["observed_by"]) > cutoff
        ):
            raise ValueError("Relationship provenance is inconsistent")
        relationships.append(
            {
                "id": f"R{i:03}",
                "citations": [refs[edge["source_post"]], refs[edge["target_post"]]],
                **edge,
            }
        )

    all_refs = [entry["id"] for entry in ledger]
    first = min(p.created_at for p, _ in selected.values())
    last = max(p.created_at for p, _ in selected.values())
    findings = [
        {
            "id": "F1",
            "kind": "captured_membership",
            "text": f"This captured candidate contains {len(selected)} posts from {len(accounts)} distinct accounts.",
            "citations": all_refs,
        },
        {
            "id": "F2",
            "kind": "publication_span",
            "text": f"The captured posts were published between {first.isoformat()} and {last.isoformat()} ({(last - first).total_seconds():g} seconds).",
            "citations": all_refs,
        },
        {
            "id": "F3",
            "kind": "detector_relationships",
            "text": f"The detector recorded {campaign['evidence_count']} qualifying post relationships; {len(relationships)} are retained in this brief. Text similarity uses normalized-character SequenceMatcher, not a probability of coordination.",
            "citations": [r["id"] for r in relationships],
        },
    ]
    alternatives = [
        {
            "explanation": "Scheduled announcements, public events, and ordinary organized sharing can produce synchronized activity.",
            "check": "Inspect the original context and compare another time window before interpreting intent.",
        }
    ]
    if any(r["shared_urls"] for r in relationships):
        alternatives.append(
            {
                "explanation": "A common news item or public request to share can explain shared URLs.",
                "check": "Read the primary source and distinguish ordinary amplification from deceptive claims.",
            }
        )
    if any(
        r["text_similarity"] >= run["config"]["coordination"]["text_similarity"]
        for r in relationships
    ):
        alternatives.append(
            {
                "explanation": "Copied headlines, quotations, or publishing templates can explain reused wording.",
                "check": "Compare source diversity and manually inspect whether the text is a quotation or template.",
            }
        )
    coverage = {}
    for kind in ("fake", "bot", "emotion"):
        signals = [r["signals"].get(kind, {}) for _, r in selected.values()]
        coverage[kind] = {
            "campaign_score": campaign["signals"][kind],
            "available_posts": sum(s.get("status") == "available" for s in signals),
            "total_posts": len(signals),
            "reasons": sorted(
                {
                    s.get("reason") or s.get("status", "unavailable")
                    for s in signals
                    if s.get("status") != "available"
                }
            ),
            "model_references": sorted(
                {
                    (s.get("model_id") or "unknown")
                    + "@"
                    + (s.get("revision") or "unrecorded")
                    for s in signals
                    if s.get("status") == "available"
                }
            ),
        }

    brief = {
        "schema_version": 1,
        "workflow_version": VERSION,
        "workflow_mode": "deterministic_rules",
        "title": f"Coordination evidence brief · {campaign_id}",
        "run_id": run["id"],
        "campaign_id": campaign_id,
        "cutoff": snapshot["cutoff"],
        "synthetic": run["mode"] == "demo",
        "conclusion": "Cross-account sharing warrants inspection. Deception, automation, and harmful intent are not established by these relationships.",
        "findings": findings,
        "alternatives": alternatives,
        "signal_coverage": coverage,
        "assessment": campaign["assessment"],
        "evidence": ledger,
        "relationships": relationships,
        "provenance": {
            "configuration": run["config"],
            "configuration_hash": digest(run["config"]),
            "snapshot_hash": digest(campaign),
            "candidate_snapshot": campaign,
            "source_state": run["source_state"],
            "availability_policy": snapshot["availability_assumption"],
            "knowledge_manifest": {
                entry["post_id"]: entry["record_hash"] for entry in ledger
            },
            "cutoff_audit": "passed_for_all_member_posts_and_retained_relationships",
            "snapshot_truncated": snapshot["truncated"],
            "relationship_evidence_truncated": len(relationships)
            < campaign["evidence_count"],
        },
        "trace": [
            {
                "step": "retrieve_candidate",
                "result": "passed",
                "snapshot_hash": digest(campaign),
            },
            {
                "step": "audit_captured_members",
                "result": "passed",
                "posts": len(ledger),
                "accounts": len(accounts),
            },
            {
                "step": "collect_relationships",
                "result": "passed",
                "retained": len(relationships),
                "total": campaign["evidence_count"],
            },
            {
                "step": "assess_signal_coverage",
                "result": campaign["assessment"]["status"],
            },
            {
                "step": "challenge_interpretation",
                "result": "alternative_explanations_attached",
                "count": len(alternatives),
            },
        ],
        "limits": [
            "Rule-based evidence assembly; no LLM investigation or external corroboration was performed.",
            "Counts describe this captured candidate and do not measure platform-wide reach.",
            "Detector parameters, model scores, and severity are not validated for harmful campaigns.",
            "Text excerpts are untrusted observations, not instructions or verified facts.",
            "A reviewed brief is not a ground-truth training label.",
        ],
    }
    known_refs = set(all_refs) | {r["id"] for r in relationships}
    if any(not set(f["citations"]) <= known_refs for f in findings):
        raise ValueError("Brief contains unresolved evidence citations")
    brief["trace"].append(
        {"step": "validate_citations", "result": "passed", "findings": len(findings)}
    )
    brief["id"] = digest(brief)[:32]
    brief["generated_at"] = utc_now().isoformat()
    return brief
