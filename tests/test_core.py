from datetime import datetime, timedelta, timezone

import pytest

from disinforadar.contracts import PostEvent
from disinforadar.coordination import coordination_snapshot
from disinforadar.ingestion import parse_posts
from disinforadar.models import score_post
from disinforadar.scoring import classify, fake_probability, fuse

START = datetime(2026, 11, 28, 10, tzinfo=timezone.utc)


def post(i, account=None, seconds=0, **extra):
    return PostEvent(
        post_id=str(i),
        account_id=account or f"author-{i}",
        source="test",
        text="A long common preparedness message shared by several distinct accounts.",
        created_at=START + timedelta(seconds=seconds),
        language="en",
        **extra,
    )


def test_probability_polarity_and_ambiguity():
    assert fake_probability({"label": "TRUE", "score": 0.99}) == pytest.approx(0.01)
    assert fake_probability({"label": "FAKE", "score": 0.99}) == 0.99
    assert (
        fake_probability(
            [{"label": "TRUE", "score": 0.99}, {"label": "FAKE", "score": 0.01}]
        )
        == 0.01
    )
    with pytest.raises(ValueError):
        fake_probability({"label": "LABEL_0", "score": 0.99})
    with pytest.raises(ValueError):
        fake_probability({"label": "FAKE", "score": float("nan")})


def test_fusion_missingness_and_paper_parity():
    assert fuse({"coordination": 0.9})["score"] is None
    result = fuse(
        {"fake": 0.9348, "bot": 0.8834, "coordination": 0.9517, "emotion": 0.8592}
    )
    assert result["score"] == pytest.approx(
        0.9123, abs=0.00005
    )  # supplied CSV stores four decimals
    assert classify(0.35) == "MEDIUM"
    assert classify(0.55) == "HIGH"
    assert classify(0.75) == "CRITICAL"


def test_cross_account_evidence_and_same_account_control():
    posts = [post(i, seconds=i * 20) for i in range(3)]
    snap = coordination_snapshot(posts, START + timedelta(seconds=60))
    assert len(snap["campaigns"]) == 1
    candidate = snap["campaigns"][0]
    assert candidate["account_count"] == 3
    assert len(candidate["evidence"]) == 3
    assert candidate["assessment"]["status"] == "insufficient_evidence"
    assert not coordination_snapshot(
        [post(i, account="same", seconds=i * 20) for i in range(8)],
        START + timedelta(seconds=160),
    )["campaigns"]


def test_causal_prefix_and_observation_time():
    posts = [post(i, seconds=i * 20) for i in range(3)]
    cutoff = START + timedelta(seconds=60)
    future = post(4, seconds=70)
    delayed = post(5, seconds=10, observed_at=START + timedelta(seconds=100))
    assert coordination_snapshot(posts, cutoff) == coordination_snapshot(
        posts + [future, delayed], cutoff
    )
    assert not coordination_snapshot(posts, START + timedelta(seconds=1000))[
        "campaigns"
    ]


def test_unrelated_text_and_shared_hashtag_not_enough():
    texts = [
        "A mountain trail on a quiet afternoon with several views.",
        "Today our software release fixes a database migration bug.",
        "An entirely separate discussion of cooking soup for dinner.",
    ]
    posts = [
        post(i, seconds=i * 10).model_copy(
            update={"text": text, "hashtags": ["climate"]}
        )
        for i, text in enumerate(texts)
    ]
    assert not coordination_snapshot(posts, START + timedelta(seconds=30))["campaigns"]


def test_models_unavailable_without_fabricated_scores(monkeypatch):
    monkeypatch.delenv("DISINFORADAR_ENABLE_MODELS", raising=False)
    result = score_post(post(1))
    assert all(s["score"] is None for s in result.values())


def test_optional_models_reject_unsupported_language(monkeypatch):
    monkeypatch.setenv("DISINFORADAR_ENABLE_MODELS", "1")
    result = score_post(post(1).model_copy(update={"language": "ar"}))
    assert result["fake"]["status"] == "unsupported_input"
    assert result["emotion"]["score"] is None


def test_optional_adapter_maps_labels_and_preserves_post_identity(monkeypatch):
    from types import SimpleNamespace

    import disinforadar.models as models

    monkeypatch.setenv("DISINFORADAR_ENABLE_MODELS", "1")
    monkeypatch.setattr(models, "PIPELINE_FAILURES", {})
    seen = []

    class FixturePipeline:
        def __init__(self, kind):
            self.kind = kind
            self.model = SimpleNamespace(
                config=SimpleNamespace(
                    _commit_hash="fixture-revision", id2label={0: "FAKE", 1: "TRUE"}
                )
            )

        def __call__(self, text, **kwargs):
            seen.append(text)
            return (
                [{"label": "TRUE", "score": 0.99}, {"label": "FAKE", "score": 0.01}]
                if self.kind == "fake"
                else [{"label": "fear", "score": 0.2}]
            )

    monkeypatch.setattr(models, "load_pipeline", FixturePipeline)
    original = post(1)
    result = score_post(original)
    assert result["fake"]["score"] == 0.01
    assert result["emotion"]["score"] == 0.2
    assert result["fake"]["target_id"] == original.identity
    assert all(original.text in text for text in seen)
    assert result["fake"]["revision"] == "fixture-revision"


def test_import_contract_and_legacy_rejection():
    data = post(1).model_dump_json()
    assert parse_posts(data)[0].identity == "test:1"
    with pytest.raises(ValueError, match="precomputed"):
        parse_posts("post_id,scenario_id,fake_news_score\np1,s1,0.9")
    with pytest.raises(ValueError, match="timezone"):
        parse_posts(data.replace("2026-11-28T10:00:00Z", "2026-11-28T10:00:00"))


def test_namespace_is_unambiguous_and_component_ids_do_not_collide():
    with pytest.raises(ValueError):
        PostEvent.model_validate({**post(1).model_dump(), "source": "test:other"})
    valid = PostEvent.model_validate({**post(1).model_dump(), "post_id": "other:1"})
    assert valid.identity == "test:other:1"
    events = []
    for label in ("alpha", "omega"):
        for i in range(3):
            events.append(
                PostEvent.model_validate(
                    {
                        **post(f"{label}-{i}", account=f"a{i}").model_dump(),
                        "text": label,
                        "urls": [f"https://example.org/{label}"],
                    }
                )
            )
    snapshot = coordination_snapshot(events, START + timedelta(seconds=10))
    assert len(snapshot["campaigns"]) == 2
    assert len({c["id"] for c in snapshot["campaigns"]}) == 2
    assert all(
        c["identity_version"] == "post-component-v1" for c in snapshot["campaigns"]
    )


@pytest.mark.parametrize(
    "row",
    [
        "p,a,test,text,2026-11-28T10:00:00Z",  # omitted final field
        "p,a,test,text,2026-11-28T10:00:00Z,false,extra",
        "p,a,test,text,2026-11-28T10:00:00Z,perhaps",
    ],
)
def test_malformed_csv_is_rejected_with_an_actionable_error(row):
    with pytest.raises(ValueError, match="CSV row"):
        parse_posts("post_id,account_id,source,text,created_at,is_demo\n" + row)
