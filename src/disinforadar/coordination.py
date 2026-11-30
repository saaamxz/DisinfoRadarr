"""Independent, causal cross-account coordination evidence; no intent inference."""

import hashlib
import json
import re
from difflib import SequenceMatcher
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .scoring import CONFIG, fuse

URL_RE = re.compile(r"https?://[^\s<>]+")


def canonical_url(value):
    try:
        parts = urlsplit(value)
        if parts.scheme not in ("https", "http") or not parts.hostname:
            return None
        query = [
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid"}
        ]
        return urlunsplit(
            (
                parts.scheme.lower(),
                parts.netloc.lower(),
                parts.path or "/",
                urlencode(query),
                "",
            )
        )
    except ValueError:
        return None


def normalized_text(text):
    return " ".join(URL_RE.sub("", text).casefold().split())


def coordination_snapshot(posts, cutoff, predictions=None, config=None):
    config = config or CONFIG
    params = config["coordination"]
    window = params["window_seconds"]
    visible = [
        p
        for p in posts
        if p.created_at <= cutoff
        and (p.observed_at is None or p.observed_at <= cutoff)
        and 0 <= (cutoff - p.created_at).total_seconds() <= window
    ]
    visible.sort(key=lambda p: (p.created_at, p.identity))
    truncated = len(visible) > 400
    visible = visible[-400:]
    parent = list(range(len(visible)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    texts = [normalized_text(p.text) for p in visible]
    links = [
        {u for v in (*p.urls, *URL_RE.findall(p.text)) if (u := canonical_url(v))}
        for p in visible
    ]
    edges = []
    for i, post in enumerate(visible):
        for j in range(i - 1, -1, -1):
            other = visible[j]
            delta = (post.created_at - other.created_at).total_seconds()
            if delta > params["synchrony_seconds"]:
                break
            if post.author_identity == other.author_identity:
                continue
            shared = sorted(links[i] & links[j])
            similarity = 0.0
            if min(len(texts[i]), len(texts[j])) >= 30:
                similarity = SequenceMatcher(
                    None, texts[i], texts[j], autojunk=False
                ).ratio()
            if not shared and similarity < params["text_similarity"]:
                continue
            parent[root(i)] = root(j)
            edges.append(
                {
                    "source_post": post.identity,
                    "target_post": other.identity,
                    "source_account": post.author_identity,
                    "target_account": other.author_identity,
                    "delta_seconds": delta,
                    "shared_urls": shared,
                    "text_similarity": round(similarity, 4),
                    "observed_by": cutoff.isoformat(),
                    "kind": "shared_url" if shared else "similar_text",
                }
            )
    groups = {}
    for i in range(len(visible)):
        groups.setdefault(root(i), []).append(visible[i])
    campaigns = []
    predictions = predictions or {}
    for group in groups.values():
        accounts = sorted({p.author_identity for p in group})
        if len(accounts) < params["minimum_accounts"]:
            continue
        ids = {p.identity for p in group}
        evidence = [
            e for e in edges if e["source_post"] in ids and e["target_post"] in ids
        ]
        pairs = {
            tuple(sorted((e["source_account"], e["target_account"]))) for e in evidence
        }
        density = len(pairs) / (len(accounts) * (len(accounts) - 1) / 2)
        buckets = len({int(p.created_at.timestamp()) // 60 for p in group})
        # Explicit experimental index, independent of content/account/emotion predictions.
        coordination = min(
            1,
            0.5 * min((len(accounts) - 1) / 4, 1)
            + 0.3 * density
            + 0.2 * min(buckets / 3, 1),
        )
        signals = {"coordination": round(coordination, 6)}
        for kind in ("fake", "bot", "emotion"):
            by_account = {}
            for p in group:
                signal = predictions.get(p.identity, {}).get(kind, {})
                if signal.get("status") == "available":
                    by_account.setdefault(p.author_identity, {})[
                        normalized_text(p.text)
                    ] = signal["score"]
            # Complete coverage required for this baseline. Missingness is not silently renormalized.
            signals[kind] = (
                sum(sum(v.values()) / len(v) for v in by_account.values())
                / len(by_account)
                if len(by_account) == len(accounts)
                else None
            )
        # Identify a captured component, not a persistent campaign. The same
        # accounts can participate in several disconnected sharing patterns.
        campaign_id = hashlib.sha256(
            json.dumps(
                {"accounts": accounts, "posts": sorted(ids)},
                sort_keys=True,
                ensure_ascii=False,
            ).encode()
        ).hexdigest()[:16]
        campaigns.append(
            {
                "id": campaign_id,
                "identity_version": "post-component-v1",
                "accounts": accounts,
                "post_ids": sorted(ids),
                "account_count": len(accounts),
                "post_count": len(group),
                "first_seen": min(p.created_at for p in group).isoformat(),
                "last_seen": max(p.created_at for p in group).isoformat(),
                "cutoff": cutoff.isoformat(),
                "coordination_score": round(coordination, 4),
                "status": "review_candidate",
                "signals": signals,
                "assessment": fuse(signals, config),
                "evidence": evidence[:200],
                "evidence_count": len(evidence),
                "interpretation": "Observed cross-account similarity; benign coordination is possible",
            }
        )
    campaigns.sort(key=lambda c: (-c["coordination_score"], c["id"]))
    return {
        "cutoff": cutoff.isoformat(),
        "window_seconds": window,
        "visible_posts": len(visible),
        "visible_accounts": len({p.author_identity for p in visible}),
        "truncated": truncated,
        "campaigns": campaigns,
        "availability_assumption": "Observed time when supplied; otherwise creation time is an explicit replay assumption",
        "coordination_version": params["version"],
        "candidate_identity_version": "post-component-v1",
    }
