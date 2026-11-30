#!/usr/bin/env python3
"""Render the current proposal and eight-slide deck with a locally installed Chrome.

Uses only Python's standard library. The proposal renderer supports this document's
headings, paragraphs, bold text, code spans, and links; it is not a Markdown engine.
No network assets or application credentials are needed.
"""

import argparse
import html
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STYLE = """
@page{size:A4;margin:19mm 19mm 22mm}
*{box-sizing:border-box}
body{font:11pt/1.55 Arial,sans-serif;color:#193142;margin:0}
h1{font-size:33pt;line-height:1.1;margin:0 0 10pt;color:#102b3a}
h2{font-size:17pt;font-weight:500;color:#087d71;margin:0 0 18pt;line-height:1.35}
h3{font-size:13pt;color:#087d71;margin:19pt 0 6pt;break-after:avoid}
p{margin:0 0 9pt;orphans:3;widows:3}
strong{font-weight:700}
code{font:9.5pt monospace;overflow-wrap:anywhere}
a{color:#087d71;overflow-wrap:anywhere}
.ribbon{border-top:4pt solid #087d71;margin-bottom:20pt;padding-top:9pt;font-size:9pt;letter-spacing:.07em;color:#526879}
"""
INLINE = re.compile(r"\*\*(.+?)\*\*|`([^`]+)`|\[([^\]]+)\]\(([^)]+)\)")


def inline(text):
    rendered, start = [], 0
    for match in INLINE.finditer(text):
        rendered.append(html.escape(text[start : match.start()]))
        bold, code, label, target = match.groups()
        if bold is not None:
            rendered.append(f"<strong>{html.escape(bold)}</strong>")
        elif code is not None:
            rendered.append(f"<code>{html.escape(code)}</code>")
        elif target.startswith(("https://", "http://")):
            rendered.append(
                f'<a href="{html.escape(target, quote=True)}">{html.escape(label)}</a>'
            )
        else:
            rendered.append(
                f"{html.escape(label)} (<code>{html.escape(target)}</code>)"
            )
        start = match.end()
    rendered.append(html.escape(text[start:]))
    return "".join(rendered)


def proposal_html(markdown):
    blocks, paragraph = [], []

    def flush():
        if paragraph:
            blocks.append(f"<p>{inline(' '.join(paragraph))}</p>")
            paragraph.clear()

    for line in markdown.splitlines():
        heading = re.fullmatch(r"(#{1,3})\s+(.+)", line)
        if not line.strip():
            flush()
        elif heading:
            flush()
            level = len(heading[1])
            blocks.append(f"<h{level}>{inline(heading[2])}</h{level}>")
        elif line.startswith(("#", "- ", "* ", "```", "|")):
            raise ValueError(
                "Proposal contains unsupported Markdown; extend the renderer"
            )
        else:
            paragraph.append(line.strip())
    flush()
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f"<title>DisinfoRadar proposal</title><style>{STYLE}</style></head><body>"
        '<div class="ribbon">AI HACKATHON 2026 · WORKING RESEARCH PROTOTYPE</div>'
        + "".join(blocks)
        + "</body></html>"
    )


def find_chrome(explicit=None):
    if explicit:
        candidate = Path(explicit).expanduser()
        if not candidate.is_file():
            raise ValueError(f"Chrome executable does not exist: {candidate}")
        return str(candidate.resolve())
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        if candidate := shutil.which(name):
            return candidate
    for variable in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        if base := os.environ.get(variable):
            candidate = Path(base) / "Google/Chrome/Application/chrome.exe"
            if candidate.is_file():
                return str(candidate)
    candidate = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    if candidate.is_file():
        return str(candidate)
    raise ValueError("Install Chrome/Chromium, or pass --chrome PATH")


def print_pdf(chrome, source, output, profile):
    command = [
        chrome,
        "--headless=new",
        "--disable-gpu",
        "--disable-dev-shm-usage",
        "--no-sandbox",
        "--no-pdf-header-footer",
        f"--user-data-dir={profile}",
        f"--print-to-pdf={output}",
        source.resolve().as_uri(),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=60)
    if result.returncode or not output.is_file():
        raise RuntimeError(
            f"Chrome did not render {output.name}; exit {result.returncode}"
        )
    if not output.read_bytes().startswith(b"%PDF-"):
        raise RuntimeError(f"Chrome returned an invalid PDF: {output.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chrome", help="Path to Chrome/Chromium executable")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "submission")
    args = parser.parse_args()
    chrome = find_chrome(args.chrome)
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="disinforadar-print-") as folder:
        temporary = Path(folder)
        proposal = temporary / "proposal.html"
        proposal.write_text(
            proposal_html(
                (ROOT / "submission/PROPOSAL.md").read_text(encoding="utf-8")
            ),
            encoding="utf-8",
        )
        for source, name in (
            (proposal, "DisinfoRadar_Proposal.pdf"),
            (ROOT / "submission/pitch.html", "DisinfoRadar_Pitch.pdf"),
        ):
            output = output_dir / name
            print_pdf(chrome, source, output, temporary / name.removesuffix(".pdf"))
            print(f"Rendered {output}")


if __name__ == "__main__":
    main()
