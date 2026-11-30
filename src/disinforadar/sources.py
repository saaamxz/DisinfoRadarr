"""Bounded, read-only public Mastodon hashtag polling; no arbitrary URL fetching."""

import re
from html.parser import HTMLParser
from urllib.parse import quote

import httpx

from . import __version__
from .contracts import PostEvent, utc_now

MASTODON_HOST = "https://mastodon.social"


class SourceError(Exception):
    def __init__(self, message, retry_after=60):
        super().__init__(message)
        self.retry_after = retry_after


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.links = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"script", "style"}:
            self.hidden += 1
        if tag in {"p", "br", "div"}:
            self.parts.append("\n")
        if tag == "a" and not self.hidden:
            href = attrs.get("href", "")
            classes = attrs.get("class", "").split()
            if (
                href.startswith(("https://", "http://"))
                and not {"mention", "hashtag"} & set(classes)
                and attrs.get("rel") != "tag"
            ):
                self.links.append(href)

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        if tag in {"p", "div"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def normalize_status(status, observed_at):
    if not isinstance(status, dict):
        raise ValueError("Status must be an object")
    # Boosts are native amplification, not independent copied author statements. Exclude for v1.
    if status.get("visibility") != "public" or status.get("reblog") is not None:
        return None
    author = status.get("account") or {}
    if not isinstance(author, dict):
        raise ValueError("Account metadata must be an object")
    if not status.get("uri") or not author.get("id"):
        return None
    text = PlainText()
    text.feed(status.get("content", ""))
    content = " ".join("".join(text.parts).split())
    if not content:
        return None
    # The account URL is stable across the collecting server's local numeric ID mappings.
    account = (
        author.get("uri")
        or author.get("url")
        or f"{MASTODON_HOST}/accounts/{author['id']}"
    )
    metadata = {
        key: author.get(key)
        for key in (
            "bot",
            "created_at",
            "followers_count",
            "following_count",
            "statuses_count",
        )
    }
    metadata["snapshot_observed_at"] = observed_at.isoformat()
    metadata["bot_flag_semantics"] = (
        "Self-declared platform flag; not a model probability"
    )
    return PostEvent(
        post_id=status["uri"],
        account_id=account,
        source="mastodon",
        text=content,
        created_at=status["created_at"],
        observed_at=observed_at,
        language=status.get("language"),
        url=status.get("url"),
        urls=list(dict.fromkeys(text.links))[:50],
        hashtags=[
            t["name"]
            for t in status.get("tags", [])
            if isinstance(t, dict) and isinstance(t.get("name"), str)
        ][:50],
        account_metadata=metadata,
    )


def validate_hashtag(tag):
    tag = (tag or "").strip().lstrip("#")
    if not re.fullmatch(r"\w{1,80}", tag, re.UNICODE):
        raise ValueError("Use one hashtag containing letters, digits, or underscores")
    return tag


def fetch_hashtag(tag, state, observed_at, client=None):
    tag = validate_hashtag(tag)
    endpoint = f"{MASTODON_HOST}/api/v1/timelines/tag/{quote(tag, safe='')}"
    owns_client = client is None
    client = client or httpx.Client(
        timeout=15,
        follow_redirects=False,
        headers={
            "User-Agent": f"DisinfoRadar-Research/{__version__}",
            "Accept": "application/json",
        },
    )
    cursor = state.get("cursor")
    backfill = state.get("backfill_max_id")
    high_id = state.get("pending_high_id")
    rows, page_count, more = [], 0, False
    try:
        for _ in range(3 if cursor else 1):
            params = {"limit": 40}
            if cursor:
                params["since_id"] = cursor
            if backfill:
                params["max_id"] = backfill
            response = client.get(endpoint, params=params)
            if response.status_code != 200:
                retry = response.headers.get("Retry-After", "60")
                raise SourceError(
                    f"Mastodon returned HTTP {response.status_code}; public access may be restricted",
                    min(3600, max(30, int(retry))) if retry.isdigit() else 60,
                )
            if len(response.content) > 4_000_000:
                raise SourceError(
                    "Source response exceeded the four-megabyte capture limit"
                )
            batch = response.json()
            if (
                not isinstance(batch, list)
                or len(batch) > 40
                or any(not isinstance(row, dict) for row in batch)
            ):
                raise SourceError("Unexpected Mastodon response schema")
            page_count += 1
            if not batch:
                more = False
                break
            ids = [str(row.get("id", "")) for row in batch]
            if not all(value.isdigit() for value in ids):
                raise SourceError("Source returned invalid pagination identifiers")
            high_id = str(
                max([int(v) for v in ids] + ([int(high_id)] if high_id else []))
            )
            rows.extend(batch)
            backfill = str(min(int(v) for v in ids))
            more = len(batch) == 40
            if not more or not cursor:
                break
    except (httpx.HTTPError, ValueError) as exc:
        raise SourceError(f"Public feed request failed ({type(exc).__name__})") from exc
    finally:
        if owns_client:
            client.close()
    # Receipt is the earliest reliable availability time. Request-start timestamps
    # can otherwise make evidence appear available before the response arrived.
    observed_at = max(observed_at, utc_now())
    posts, rejected = [], 0
    for row in rows:
        try:
            post = normalize_status(row, observed_at)
            if post:
                posts.append(post)
            else:
                rejected += 1
        except (ValueError, KeyError, TypeError):
            rejected += 1
    new_state = dict(state)
    if cursor and more:
        new_state.update(
            backfill_max_id=backfill, pending_high_id=high_id, backlog_pending=True
        )
    else:
        new_state.update(
            cursor=high_id or cursor,
            backfill_max_id=None,
            pending_high_id=None,
            backlog_pending=False,
        )
    latest_matching = [p.created_at.isoformat() for p in posts]
    if state.get("last_matching_post_at"):
        latest_matching.append(state["last_matching_post_at"])
    new_state.update(
        endpoint=endpoint,
        last_success_at=observed_at.isoformat(),
        last_received_at=observed_at.isoformat()
        if rows
        else state.get("last_received_at"),
        last_matching_post_at=max(latest_matching, default=None),
        status="connected" if posts else "connected_no_matches",
        error=None,
        received_count=len(rows),
        rejected_count=rejected,
        pages=page_count,
        initial_capture_limited=not bool(cursor),
        deletion_coverage="Polling does not receive deletion events; stored snapshots may become stale",
    )
    return posts, new_state
