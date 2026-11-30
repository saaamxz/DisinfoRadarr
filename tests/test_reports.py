import copy
from html.parser import HTMLParser

import pytest

from disinforadar.reports import render_brief_report


class ParsedReport(HTMLParser):
    def __init__(self, document):
        super().__init__()
        self.elements = []
        self.feed(document)

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))


@pytest.fixture
def report_result():
    return {
        "brief": {
            "id": "brief-123",
            "title": "Coordination evidence brief",
            "workflow_version": "bounded-evidence-v1",
            "workflow_mode": "deterministic_rules",
            "run_id": "run-123",
            "campaign_id": "candidate-123",
            "synthetic": True,
            "cutoff": "2026-11-28T10:03:00+00:00",
            "generated_at": "2026-11-28T11:00:00+00:00",
            "conclusion": "Shared activity warrants inspection; intent is not established.",
            "findings": [
                {
                    "kind": "captured_membership",
                    "text": "Two captured posts have a recorded relationship.",
                    "citations": ["P001", "P002", "R001"],
                }
            ],
            "alternatives": [
                {
                    "explanation": "Ordinary organized sharing is possible.",
                    "check": "Inspect the original context.",
                }
            ],
            "signal_coverage": {
                "bot": {
                    "campaign_score": None,
                    "available_posts": 0,
                    "total_posts": 2,
                    "reasons": ["No validated platform model"],
                    "model_references": [],
                }
            },
            "assessment": {"status": "insufficient_evidence", "score": None},
            "evidence": [
                {
                    "id": "P001",
                    "post_id": "provider:1",
                    "account_id": "provider:alice",
                    "created_at": "2026-11-28T10:00:00+00:00",
                    "observed_at": "2026-11-28T10:01:00+00:00",
                    "availability_assumed": False,
                    "text_excerpt": "A captured observation.",
                    "source_url": "https://example.org/post/1",
                    "input_hash": "input-hash-1",
                    "record_hash": "record-hash-1",
                },
                {
                    "id": "P002",
                    "post_id": "provider:2",
                    "account_id": "provider:bob",
                    "created_at": "2026-11-28T10:00:30+00:00",
                    "observed_at": None,
                    "availability_assumed": True,
                    "text_excerpt": "A similar captured observation.",
                    "source_url": None,
                    "input_hash": "input-hash-2",
                    "record_hash": "record-hash-2",
                    "excerpt_truncated": True,
                },
            ],
            "relationships": [
                {
                    "id": "R001",
                    "citations": ["P001", "P002"],
                    "source_account": "provider:alice",
                    "target_account": "provider:bob",
                    "kind": "similar_text",
                    "delta_seconds": 30,
                    "text_similarity": 0.9,
                    "observed_by": "2026-11-28T10:01:00+00:00",
                    "shared_urls": ["https://example.org/article"],
                }
            ],
            "provenance": {
                "configuration_hash": "config-hash-123",
                "snapshot_hash": "snapshot-hash-456",
                "cutoff_audit": "passed_for_all_member_posts",
                "availability_policy": "Known observation times where available",
                "source_state": {"coverage": "Partial captured sample"},
                "configuration": {"version": "paper-baseline-v1"},
                "knowledge_manifest": {"provider:1": "record-hash-1"},
            },
            "trace": [{"step": "validate_citations", "result": "passed"}],
            "limits": ["Captured excerpts are not verified facts."],
        },
        "review_status": "under_review",
        "reviews": [
            {
                "at": "2026-11-28T12:00:00+00:00",
                "status": "under_review",
                "note": "Compare this observation with another time window.",
            }
        ],
    }


def test_report_has_working_citations_timing_and_separate_review_history(report_result):
    before = copy.deepcopy(report_result)
    document = render_brief_report(report_result)
    parsed = ParsedReport(document)
    ids = {attrs["id"] for _, attrs in parsed.elements if "id" in attrs}
    anchors = {attrs["href"] for tag, attrs in parsed.elements if tag == "a"}
    assert {"ref-P001", "ref-P002", "ref-R001"} <= ids
    assert {"#ref-P001", "#ref-P002", "#ref-R001"} <= anchors
    assert "https://example.org/post/1" in anchors
    assert "https://example.org/article" in anchors
    assert "Synthetic demonstration" in document
    assert "2026-11-28T10:03:00+00:00" in document
    assert "Historical availability assumed" in document
    assert "config-hash-123" in document and "snapshot-hash-456" in document
    assert "record-hash-1" in document and "input-hash-1" in document
    assert "Analyst review history" in document
    assert "Compare this observation" in document
    assert "They do not change the frozen evidence" in document
    assert "@page{size:A4" in document
    assert report_result == before


def test_all_untrusted_content_and_reference_attributes_are_escaped(report_result):
    attack = '"><script>alert("injected")</script><img src=x onerror=alert(1)>'
    brief = report_result["brief"]
    brief["title"] = attack
    brief["conclusion"] = attack
    brief["evidence"][0]["text_excerpt"] = attack
    brief["evidence"][0]["id"] = attack
    brief["findings"][0]["text"] = attack
    brief["findings"][0]["citations"] = [attack, "UNKNOWN"]
    brief["alternatives"][0]["check"] = attack
    brief["provenance"]["source_state"] = {"provider": attack}
    report_result["reviews"][0]["note"] = attack
    report_result["review_status"] = attack
    document = render_brief_report(report_result)
    parsed = ParsedReport(document)
    assert "&lt;script&gt;" in document
    assert not any(
        tag in {"script", "img", "iframe", "object"} for tag, _ in parsed.elements
    )
    for tag, attrs in parsed.elements:
        for name, value in attrs.items():
            if name.startswith("on"):
                assert (
                    tag == "button" and name == "onclick" and value == "window.print()"
                )
    ids = {attrs["id"] for _, attrs in parsed.elements if "id" in attrs}
    links = {attrs["href"] for tag, attrs in parsed.elements if tag == "a"}
    assert all(link[1:] in ids for link in links if link.startswith("#"))
    assert "#ref-UNKNOWN" not in links


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "file:///etc/passwd",
        "//example.org/post/1",
        "https://example.org/\npost/1",
        "https://secret:credential@example.org/post/1",
        "https://example.org:invalid/post/1",
    ],
)
def test_report_rejects_unsafe_source_and_shared_links(report_result, url):
    brief = report_result["brief"]
    brief["evidence"][0]["source_url"] = url
    brief["relationships"][0]["shared_urls"] = [url]
    parsed = ParsedReport(render_brief_report(report_result))
    links = [attrs["href"] for tag, attrs in parsed.elements if tag == "a"]
    assert all(link.startswith("#") for link in links)
    assert not any(tag in {"script", "img"} for tag, _ in parsed.elements)


def test_ai_report_supports_arabic_checks_and_cloud_provenance(report_result):
    brief = report_result["brief"]
    brief["synthetic"] = False
    brief["workflow_mode"] = "openai_evidence_analysis"
    brief["workflow_version"] = "openai-evidence-v1"
    brief["deterministic_findings"] = copy.deepcopy(brief["findings"])
    brief["findings"] = [
        {
            "text": "تظهر المنشورات تشابهًا يحتاج إلى مراجعة.",
            "interpretation": "observation",
            "uncertainty": "لا يمكن استنتاج النية من التشابه وحده.",
            "citations": ["P001", "R001"],
        }
    ]
    brief["ai_analysis"] = {
        "language": "ar",
        "uncertainty": "تغطية البيانات محدودة.",
        "recommended_checks": [
            {"action": "راجع السياق الأصلي.", "citations": ["P001"]}
        ],
    }
    brief["provenance"]["cloud_analysis"] = {
        "model": "configured-model",
        "input_hash": "cloud-input-hash",
        "response_hash": "cloud-response-hash",
        "validation": {"semantic_support": "requires_human_review"},
    }
    report_result["reviews"] = []
    document = render_brief_report(report_result)
    assert '<html lang="ar" dir="rtl">' in document
    assert "تظهر المنشورات" in document
    assert "راجع السياق الأصلي" in document
    assert "cloud-input-hash" in document and "cloud-response-hash" in document
    assert "requires_human_review" in document
    assert "captured_membership" in document
    assert "لم تُسجّل مراجعات" in document


def test_report_loads_no_external_assets_and_links_are_isolated(report_result):
    parsed = ParsedReport(render_brief_report(report_result))
    assert not any(
        tag in {"script", "link", "img", "iframe"} for tag, _ in parsed.elements
    )
    for tag, attrs in parsed.elements:
        if tag == "a" and attrs["href"].startswith("http"):
            assert attrs["rel"] == "noopener noreferrer"
            assert attrs["target"] == "_blank"
