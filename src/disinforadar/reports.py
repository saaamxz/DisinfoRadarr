"""Self-contained, printable evidence reports with escaped captured content."""

import hashlib
import json
import re
from html import escape
from urllib.parse import urlsplit

_LABELS = {
    "en": {
        "report": "Investigation report",
        "print": "Print / Save PDF",
        "synthetic": "Synthetic demonstration",
        "captured": "Captured evidence",
        "review": "Analyst review",
        "cutoff": "Evidence cutoff",
        "generated": "Generated",
        "workflow": "Workflow",
        "run": "Run",
        "candidate": "Candidate snapshot",
        "brief": "Brief ID",
        "findings": "Findings",
        "facts": "Captured facts from the deterministic audit",
        "alternatives": "Alternative explanations",
        "checks": "Recommended checks",
        "coverage": "Model signal coverage",
        "evidence": "Evidence ledger",
        "relationships": "Recorded relationships",
        "provenance": "Provenance and reproducibility",
        "limits": "Limitations",
        "history": "Analyst review history",
        "no_reviews": "No analyst reviews have been recorded.",
        "review_note": "Reviews are separate annotations. They do not change the frozen evidence or establish ground truth.",
        "created": "Published",
        "observed": "Observed",
        "assumed": "Historical availability assumed from publication time",
        "source": "Open original source",
        "no_source": "No supported source link was retained.",
        "excerpt": "Captured excerpt — untrusted source content",
        "truncated": "Excerpt truncated at capture limit",
        "uncertainty": "Uncertainty",
        "check": "Follow-up check",
        "none": "Not available",
    },
    "ar": {
        "report": "تقرير التحقيق",
        "print": "طباعة / حفظ PDF",
        "synthetic": "عرض توضيحي ببيانات اصطناعية",
        "captured": "الأدلة الملتقطة",
        "review": "مراجعة المحلل",
        "cutoff": "الحد الزمني للأدلة",
        "generated": "وقت الإنشاء",
        "workflow": "مسار العمل",
        "run": "جلسة الرصد",
        "candidate": "لقطة المجموعة المرشحة",
        "brief": "معرّف الملخص",
        "findings": "النتائج",
        "facts": "حقائق ملتقطة من التدقيق القائم على القواعد",
        "alternatives": "تفسيرات بديلة",
        "checks": "خطوات التحقق المقترحة",
        "coverage": "تغطية إشارات النماذج",
        "evidence": "سجل الأدلة",
        "relationships": "العلاقات المسجلة",
        "provenance": "المصدر وإمكانية إعادة الإنتاج",
        "limits": "القيود",
        "history": "سجل مراجعات المحلل",
        "no_reviews": "لم تُسجّل مراجعات من المحلل بعد.",
        "review_note": "المراجعات تعليقات منفصلة. لا تغيّر الأدلة المجمدة ولا تمثل حقيقة مرجعية.",
        "created": "وقت النشر",
        "observed": "وقت الرصد",
        "assumed": "افتُرض توافر البيانات تاريخيًا اعتمادًا على وقت النشر",
        "source": "فتح المصدر الأصلي",
        "no_source": "لم يُحفظ رابط مصدر مدعوم.",
        "excerpt": "مقتطف ملتقط — محتوى مصدر غير موثوق",
        "truncated": "اقتُطع المقتطف عند حد الالتقاط",
        "uncertainty": "عدم اليقين",
        "check": "خطوة تحقق لاحقة",
        "none": "غير متاح",
    },
}

_STYLE = """
:root{color-scheme:light;--ink:#142d36;--muted:#536873;--teal:#087c77;--line:#dbe5e7;--paper:#fff;--wash:#f0f5f6}
*{box-sizing:border-box}body{margin:0;background:var(--wash);color:var(--ink);font:16px/1.6 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
a{color:var(--teal);text-underline-offset:3px;overflow-wrap:anywhere}button{font:inherit;border:1px solid #aac2c6;background:white;color:var(--ink);padding:8px 16px;border-radius:8px;cursor:pointer}
.toolbar{max-width:1100px;margin:20px auto;display:flex;justify-content:space-between;gap:16px;align-items:center;padding:0 24px;font-size:14px;color:var(--muted)}
main{max-width:1100px;margin:0 auto 40px;background:var(--paper);border:1px solid var(--line);border-radius:16px;padding:48px;box-shadow:0 10px 35px #142d3609}
header{border-bottom:3px solid var(--teal);padding-bottom:24px}.eyebrow{text-transform:uppercase;letter-spacing:.1em;color:var(--teal);font-size:14px;font-weight:700}h1{font-size:32px;line-height:1.2;letter-spacing:-.025em;margin:14px 0 20px;overflow-wrap:anywhere}h2{font-size:23px;line-height:1.35;margin:38px 0 18px}h3{font-size:17px;margin:0 0 10px}p{margin:8px 0 14px;overflow-wrap:anywhere}
.badges{display:flex;flex-wrap:wrap;gap:8px}.badge{border:1px solid #c1d6d5;background:#edf8f6;border-radius:20px;padding:3px 10px;font-size:14px}.badge.synthetic{background:#fff2d6;border-color:#e3c47f}.metadata{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px 24px;margin-top:24px}.metadata dt{font-size:14px;color:var(--muted)}.metadata dd{margin:3px 0 0;overflow-wrap:anywhere;font-size:14px}.conclusion{border-inline-start:4px solid var(--teal);background:#edf7f6;padding:16px 20px;margin-top:24px;font-size:18px}
.card{border:1px solid var(--line);border-radius:10px;padding:18px 20px;margin:12px 0;break-inside:avoid}.card>p:last-child{margin-bottom:0}.ref{display:inline-block;padding:1px 7px;border:1px solid #c8dddc;border-radius:5px;font:13px/1.8 ui-monospace,monospace;text-decoration:none;margin:2px 4px 2px 0;direction:ltr;unicode-bidi:isolate}.unresolved{color:#8d4b17;border-color:#dec4ad}.muted{color:var(--muted);font-size:14px}.annotation{background:#f5f8f9;border-radius:6px;padding:8px 12px;font-size:14px}.note,.excerpt{white-space:pre-wrap;overflow-wrap:anywhere}.excerpt{margin:12px 0;padding:14px 18px;border-inline-start:3px solid #c8d7db;background:#f7f9fa;font-size:15px}.evidence-title{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}.evidence-title code{color:var(--teal);font-weight:700}.identity{font:13px/1.6 ui-monospace,monospace;overflow-wrap:anywhere;direction:ltr;unicode-bidi:isolate}.times{display:flex;flex-wrap:wrap;gap:8px 24px;font-size:14px;color:var(--muted)}.hashes{font-size:12px;color:var(--muted);overflow-wrap:anywhere;margin-top:12px}.hashes code{direction:ltr;unicode-bidi:isolate}.data-table{width:100%;border-collapse:collapse;margin:10px 0;font-size:14px;table-layout:fixed}.data-table th{text-align:start;background:#f2f6f7}.data-table th,.data-table td{border:1px solid var(--line);padding:10px;vertical-align:top;overflow-wrap:anywhere}.data-table tr{break-inside:avoid}pre{font:12px/1.6 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere;background:#f5f8f9;border:1px solid var(--line);padding:14px;border-radius:8px;direction:ltr;text-align:left}.provenance-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.provenance-grid .wide{grid-column:1/-1}.limits li{margin:6px 0}.review{border-inline-start:3px solid #9bb4bc}.footer{margin-top:36px;border-top:1px solid var(--line);padding-top:16px;font-size:12px;color:var(--muted)}[dir=rtl] .eyebrow{letter-spacing:0}[dir=rtl] .ref{margin:2px 0 2px 4px}
@media(max-width:650px){.toolbar{padding:0 16px;align-items:start}.toolbar span{max-width:55%}main{border-radius:0;margin-bottom:0;padding:26px 18px;border-inline:0}h1{font-size:26px}.metadata,.provenance-grid{grid-template-columns:1fr}.provenance-grid .wide{grid-column:auto}.card{padding:14px}.data-table th,.data-table td{padding:7px;font-size:12px}}
@page{size:A4;margin:16mm 15mm 18mm}@media print{body{background:#fff;font-size:10pt;line-height:1.45}.toolbar{display:none}main{max-width:none;margin:0;padding:0;border:0;border-radius:0;box-shadow:none}h1{font-size:23pt}h2{font-size:15pt;margin-top:20pt;break-after:avoid}h3{font-size:11pt;break-after:avoid}.eyebrow,.muted,.metadata dt,.metadata dd,.times{font-size:9pt}.conclusion{font-size:11pt}.card{padding:10pt;margin:8pt 0}.excerpt{font-size:10pt}.data-table{font-size:8pt}.data-table th,.data-table td{padding:6pt}pre,.hashes,.identity,.footer{font-size:7pt}.ref{font-size:8pt}a{color:inherit}.badge{font-size:8pt}.metadata{gap:10pt 16pt}.provenance-grid{display:block}.provenance-grid>div{break-inside:avoid}header{break-inside:avoid}.footer{break-inside:avoid}}
"""


def _text(value):
    if value is None:
        return "—"
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)
    return escape(str(value), quote=True)


def _safe_url(value):
    if not isinstance(value, str) or any(ord(c) < 32 or ord(c) == 127 for c in value):
        return None
    value = value.strip()
    try:
        parts = urlsplit(value)
        if (
            parts.scheme.lower() not in {"http", "https"}
            or not parts.hostname
            or parts.username is not None
            or parts.password is not None
        ):
            return None
        _ = parts.port
    except ValueError:
        return None
    return value


def render_brief_report(result):
    """Render a stored immutable brief and its separately recorded review history."""
    brief = result["brief"]
    ai = brief.get("ai_analysis") or {}
    language = "ar" if ai.get("language") == "ar" else "en"
    labels = _LABELS[language]
    evidence = brief.get("evidence", [])
    relationships = brief.get("relationships", [])
    anchors = {}
    for entry in evidence + relationships:
        reference = str(entry.get("id", ""))
        safe_ref = (
            reference
            if re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,99}", reference)
            else hashlib.sha256(reference.encode()).hexdigest()[:20]
        )
        anchors[reference] = f"ref-{safe_ref}"

    def citations(refs):
        output = []
        for value in refs or []:
            reference = str(value)
            if reference in anchors:
                output.append(
                    f'<a class="ref" href="#{_text(anchors[reference])}">{_text(reference)}</a>'
                )
            else:
                output.append(f'<span class="ref unresolved">{_text(reference)}</span>')
        return '<div class="citations">' + "".join(output) + "</div>"

    def section(title, content, section_id=None):
        identity = f' id="{_text(section_id)}"' if section_id else ""
        return f"<section{identity}><h2>{_text(title)}</h2>{content}</section>"

    def facts(items):
        cards = []
        for item in items:
            uncertainty = (
                f'<p class="annotation"><strong>{_text(labels["uncertainty"])}:</strong> {_text(item["uncertainty"])}</p>'
                if item.get("uncertainty")
                else ""
            )
            kind = item.get("interpretation") or item.get("kind")
            cards.append(
                '<article class="card">'
                + (f'<p class="muted">{_text(kind)}</p>' if kind else "")
                + f"<p>{_text(item.get('text'))}</p>{citations(item.get('citations'))}{uncertainty}</article>"
            )
        return "".join(cards)

    metadata = [
        (labels["cutoff"], brief.get("cutoff")),
        (labels["generated"], brief.get("generated_at")),
        (labels["workflow"], brief.get("workflow_version")),
        (labels["run"], brief.get("run_id")),
        (labels["candidate"], brief.get("campaign_id")),
        (labels["brief"], brief.get("id")),
    ]
    header = (
        '<header><div class="eyebrow">DisinfoRadar · '
        + _text(labels["report"])
        + f'</div><h1>{_text(brief.get("title"))}</h1><div class="badges">'
        + f'<span class="badge{" synthetic" if brief.get("synthetic") else ""}">{_text(labels["synthetic"] if brief.get("synthetic") else labels["captured"])}</span>'
        + f'<span class="badge">{_text(labels["review"])}: {_text(result.get("review_status", "new"))}</span>'
        + f'<span class="badge">{_text(brief.get("workflow_mode"))}</span></div>'
        + '<dl class="metadata">'
        + "".join(
            f"<div><dt>{_text(k)}</dt><dd>{_text(v)}</dd></div>" for k, v in metadata
        )
        + f'</dl><div class="conclusion">{_text(brief.get("conclusion"))}</div></header>'
    )
    sections = [section(labels["findings"], facts(brief.get("findings", [])))]
    if ai and brief.get("deterministic_findings"):
        sections.append(
            section(labels["facts"], facts(brief["deterministic_findings"]))
        )
    alternatives = []
    for item in brief.get("alternatives", []):
        alternatives.append(
            f'<article class="card"><p>{_text(item.get("explanation"))}</p>'
            + citations(item.get("citations"))
            + f'<p class="annotation"><strong>{_text(labels["check"])}:</strong> {_text(item.get("check"))}</p></article>'
        )
    sections.append(section(labels["alternatives"], "".join(alternatives)))
    if ai.get("recommended_checks"):
        checks = "".join(
            f'<article class="card"><p>{_text(item.get("action"))}</p>{citations(item.get("citations"))}</article>'
            for item in ai["recommended_checks"]
        )
        checks += f'<p class="annotation"><strong>{_text(labels["uncertainty"])}:</strong> {_text(ai.get("uncertainty"))}</p>'
        sections.append(section(labels["checks"], checks))

    coverage = []
    for name, signal in brief.get("signal_coverage", {}).items():
        coverage.append(
            f'<tr><th scope="row">{_text(name)}</th><td>{_text(signal.get("campaign_score"))}</td>'
            f"<td>{_text(signal.get('available_posts'))} / {_text(signal.get('total_posts'))}</td>"
            f"<td>{_text('; '.join(signal.get('reasons', [])) or '; '.join(signal.get('model_references', [])))}</td></tr>"
        )
    coverage_headers = (
        ("الإشارة", "القيمة", "المنشورات المتاحة", "النموذج / سبب الغياب")
        if language == "ar"
        else (
            "Signal",
            "Candidate value",
            "Available posts",
            "Model / missingness reason",
        )
    )
    coverage_table = (
        '<table class="data-table"><thead><tr>'
        + "".join(f'<th scope="col">{_text(v)}</th>' for v in coverage_headers)
        + "</tr></thead><tbody>"
        + "".join(coverage)
        + "</tbody></table>"
        + f'<p class="muted">Assessment: {_text(brief.get("assessment", {}))}</p>'
    )
    sections.append(section(labels["coverage"], coverage_table))

    ledger = []
    for entry in evidence:
        url = _safe_url(entry.get("source_url"))
        source = (
            f'<a href="{_text(url)}" target="_blank" rel="noopener noreferrer">{_text(labels["source"])}</a>'
            if url
            else _text(labels["no_source"])
        )
        timing = (
            _text(labels["assumed"])
            if entry.get("availability_assumed")
            else f"{_text(labels['observed'])}: {_text(entry.get('observed_at'))}"
        )
        ledger.append(
            f'<article class="card" id="{_text(anchors[str(entry.get("id", ""))])}">'
            f'<div class="evidence-title"><code>{_text(entry.get("id"))}</code><span class="identity">{_text(entry.get("post_id"))}</span></div>'
            f'<p class="identity">{_text(entry.get("account_id"))}</p>'
            f'<div class="times"><span>{_text(labels["created"])}: {_text(entry.get("created_at"))}</span><span>{timing}</span></div>'
            f'<p class="muted">{_text(labels["excerpt"])}</p><blockquote class="excerpt">{_text(entry.get("text_excerpt"))}</blockquote>'
            + (
                f'<p class="muted">{_text(labels["truncated"])}</p>'
                if entry.get("excerpt_truncated")
                else ""
            )
            + f'<p class="muted">{source}</p><div class="hashes">Input SHA-256: <code>{_text(entry.get("input_hash"))}</code><br>Record SHA-256: <code>{_text(entry.get("record_hash"))}</code></div></article>'
        )
    sections.append(section(labels["evidence"], "".join(ledger), "evidence"))

    edges = []
    for edge in relationships:
        shared = []
        for value in edge.get("shared_urls", []):
            url = _safe_url(value)
            shared.append(
                f'<a href="{_text(url)}" target="_blank" rel="noopener noreferrer">{_text(value)}</a>'
                if url
                else _text(value)
            )
        edges.append(
            f'<article class="card" id="{_text(anchors[str(edge.get("id", ""))])}"><h3>{_text(edge.get("id"))} · {_text(edge.get("kind"))}</h3>'
            + citations(edge.get("citations"))
            + f'<p class="identity">{_text(edge.get("source_account"))} / {_text(edge.get("target_account"))}</p>'
            + f'<p class="muted">Δt: {_text(edge.get("delta_seconds"))} s · Text similarity: {_text(edge.get("text_similarity"))} · Observed by: {_text(edge.get("observed_by"))}</p>'
            + (f'<p class="muted">{"<br>".join(shared)}</p>' if shared else "")
            + "</article>"
        )
    sections.append(section(labels["relationships"], "".join(edges)))
    provenance = brief.get("provenance", {})
    details = [
        ("Configuration SHA-256", provenance.get("configuration_hash")),
        ("Snapshot SHA-256", provenance.get("snapshot_hash")),
        ("Cutoff audit", provenance.get("cutoff_audit")),
        ("Availability policy", provenance.get("availability_policy")),
        ("Source state", provenance.get("source_state", {})),
        ("Frozen configuration", provenance.get("configuration", {})),
        ("Evidence manifest", provenance.get("knowledge_manifest", {})),
        ("Workflow trace", brief.get("trace", [])),
    ]
    if ai:
        details.append(
            ("Cloud analysis provenance", provenance.get("cloud_analysis", {}))
        )
    provenance_blocks = []
    for label, value in details:
        width = ' class="wide"' if isinstance(value, (list, dict)) else ""
        provenance_blocks.append(
            f"<div{width}><h3>{_text(label)}</h3><pre>{_text(value)}</pre></div>"
        )
    provenance_html = (
        '<div class="provenance-grid">' + "".join(provenance_blocks) + "</div>"
    )
    sections.append(section(labels["provenance"], provenance_html))
    sections.append(
        section(
            labels["limits"],
            '<ul class="limits">'
            + "".join(f"<li>{_text(limit)}</li>" for limit in brief.get("limits", []))
            + "</ul>",
        )
    )
    reviews = []
    for review in result.get("reviews", []):
        reviews.append(
            f'<article class="card review"><h3>{_text(review.get("status"))}</h3><p class="muted">{_text(review.get("at"))}</p><p class="note">{_text(review.get("note"))}</p></article>'
        )
    sections.append(
        section(
            labels["history"],
            f'<p class="muted">{_text(labels["review_note"])}</p>'
            + ("".join(reviews) or f"<p>{_text(labels['no_reviews'])}</p>"),
        )
    )
    return (
        f'<!doctype html><html lang="{language}" dir="{"rtl" if language == "ar" else "ltr"}"><head>'
        '<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="referrer" content="no-referrer">'
        f"<title>{_text(brief.get('title'))} · DisinfoRadar</title><style>{_STYLE}</style></head><body>"
        f'<div class="toolbar"><span>DisinfoRadar · {_text(labels["report"])}</span><button type="button" onclick="window.print()">{_text(labels["print"])}</button></div>'
        f'<main>{header}{"".join(sections)}<footer class="footer">DisinfoRadar · {_text(brief.get("id"))} · {_text(brief.get("workflow_version"))}</footer></main></body></html>'
    )
