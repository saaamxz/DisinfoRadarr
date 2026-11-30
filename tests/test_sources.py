from datetime import datetime, timezone

import httpx
import pytest

from disinforadar.sources import (
    SourceError,
    fetch_hashtag,
    normalize_status,
    validate_hashtag,
)

NOW = datetime(2026, 11, 29, tzinfo=timezone.utc)


def status(i="10", content="<p>Hello &amp; public information.</p>"):
    return {
        "id": i,
        "uri": f"https://social.example/users/a/statuses/{i}",
        "created_at": "2026-11-28T23:59:00Z",
        "visibility": "public",
        "reblog": None,
        "content": content,
        "language": "en",
        "tags": [],
        "account": {"id": "1", "url": "https://social.example/@a", "bot": True},
    }


def test_html_and_platform_bot_flag():
    event = normalize_status(
        status(
            content='<p>Hello &amp; <script>bad()</script> information <a href="https://example.org/a">link</a></p>'
        ),
        NOW,
    )
    assert "bad()" not in event.text
    assert "Hello &" in event.text
    assert event.urls == ["https://example.org/a"]
    assert event.account_metadata["bot"] is True
    assert "not a model probability" in event.account_metadata["bot_flag_semantics"]
    private = status()
    private["visibility"] = "private"
    assert normalize_status(private, NOW) is None


def test_live_cursor_and_empty_success():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=[status("11"), status("10")])

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        posts, state = fetch_hashtag("climate", {"cursor": "9"}, NOW, client)
    assert len(posts) == 2
    assert state["cursor"] == "11"
    assert requests[0].url.params["since_id"] == "9"
    assert state["status"] == "connected"
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=[]))
    ) as client:
        posts, state = fetch_hashtag("climate", state, NOW, client)
    assert not posts and state["status"] == "connected_no_matches"
    assert state["cursor"] == "11"


def test_backlog_does_not_advance_cursor_before_draining():
    def handler(request):
        highest = int(request.url.params.get("max_id", "200")) - 1
        return httpx.Response(200, json=[status(str(highest - i)) for i in range(40)])

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        posts, state = fetch_hashtag("climate", {"cursor": "1"}, NOW, client)
    assert len(posts) == 120 and state["cursor"] == "1"
    assert state["backlog_pending"] and state["pending_high_id"] == "199"


def test_errors_and_untrusted_url_rejection():
    with pytest.raises(ValueError):
        validate_hashtag("https://localhost/private")
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(429, headers={"Retry-After": "120"})
        )
    ) as client:
        with pytest.raises(SourceError) as error:
            fetch_hashtag("climate", {}, NOW, client)
    assert error.value.retry_after == 120


def test_malformed_provider_rows_fail_as_source_errors():
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=[None]))
    ) as client:
        with pytest.raises(SourceError, match="schema"):
            fetch_hashtag("climate", {}, NOW, client)
    malformed = status()
    malformed["account"] = ["invalid"]
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=[malformed]))
    ) as client:
        posts, state = fetch_hashtag("climate", {}, NOW, client)
    assert not posts and state["rejected_count"] == 1
