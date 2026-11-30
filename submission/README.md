# DisinfoRadar hackathon handoff

This package presents the 0.7.0 local research prototype. Its four views—**Overview, Evidence, Reports, and Data**—guide coordination inspection, cited evidence reporting, and analyst review. **Settings** is a separate view for AI preferences, optional models and recovery. Optional Gemini/OpenAI analysis, server monitoring, background scoring, investigation management and printable reports extend that workflow. A bounded historical IRA archive adapter preserves source identities and collection times with an explicit timezone assumption. Real campaign accuracy and early-warning performance still require independent evaluation.

## Presentation files

- [Current proposal PDF](DisinfoRadar_Proposal.pdf) and [editable proposal](PROPOSAL.md)
- [Eight-slide pitch PDF](DisinfoRadar_Pitch.pdf) and [interactive HTML deck](pitch.html)
- [Two-minute demonstration, fallback plan and judge Q&A](../HACKATHON_DEMO.md)
- [56-second silent synthetic fallback recording](DisinfoRadar_Demo.webm) — **historical 0.6.0 interface**, with citations, saved review, export and printable report; it does not show the redesigned 0.7.0 navigation
- [UI/UX implementation plan](UI_UX_PLAN.md) — workflow changes, design decisions and acceptance checks for the four-view workspace
- [UI/UX verification record](UI_UX_VERIFICATION.json) — browser-check scope and results for the redesigned workspace
- [Methods and evidence status](../AI_MODEL_DOCUMENTATION.md)
- [Implementation gates and verification](../IMPLEMENTATION_STATUS.md)
- [Recorded combined local CPU model smoke test and resource use](LOCAL_MODEL_SMOKE.json)
- [Genuine model scoring through the API and background workflow](LOCAL_MODEL_WORKFLOW.json)
- [Authenticated cloud AI smoke status](CLOUD_AI_SMOKE.json)
- [Synthetic Gemini English report](Sample_Gemini_English_Report.html) ([PDF](Sample_Gemini_English_Report.pdf)) and [Arabic right-to-left report](Sample_Gemini_Arabic_Report.html) ([PDF](Sample_Gemini_Arabic_Report.pdf)) — standalone captured outputs for review
- [Installed-wheel workflow checks](INSTALLED_WHEEL_CHECK.json) and [release verification record](VERIFICATION.json) — each record identifies the version and scope it verifies

The current proposal supersedes the implementation and results framing in the original PDF and DOCX drafts. Those originals are retained for reference.

## Start the demonstration

From the project root with Python 3.11 or later:

```bash
python3 run.py
```

On Windows, use `py -3 run.py`. Open `http://127.0.0.1:8765/`. First launch installs the pinned dependencies. Once installed, the synthetic example and rule-based reports work offline.

1. Click **Try guided example**. Overview explains the available evidence and next step. The example is synthetic and is reused on subsequent clicks.
2. Open **Evidence**, inspect the account connections and timing, and click **Create evidence report**. The saved report opens in **Reports** with its main actions at the top.
3. Follow its citations, use **Review this report** to record your assessment, and open its printable version. Technical provenance is available in expandable details.
4. To add your own observations, use **New investigation**: choose **Import a file** or **Follow a public Mastodon hashtag**, continue to enter the name and any hashtag, then create it. The new investigation opens **Data** for import or collection. Data also holds post search, pagination, scoring and **Inspect a specific moment**. Live capture needs internet access; enabled monitoring continues while the server runs, even after the browser closes. Pause it explicitly or archive the case when finished.

Investigations are searchable; synthetic cases are grouped under **Examples**. On narrow screens expand **Investigations** to switch cases. Page URLs preserve the investigation, view, selected report and cutoff within the same local workspace. Save a review before reloading; unsaved report review text is retained only while the page remains open.

For optional AI analysis, choose Gemini or OpenAI in **Settings**, a usable model and English or Arabic. Project `.env` loads at startup: Gemini accepts `GEMINI_API_KEY` or `GOOGLE_API_KEY`; OpenAI accepts `OPENAI_API_KEY`. Shell variables take precedence, and saved dashboard provider/model preferences override defaults. Dashboard keys are memory-only and isolated by provider; clearing a session key affects that provider and falls back to its environment key. Credentials never enter SQLite or evidence exports. Return to the evidence report in Reports, click **Analyze evidence with AI**, and follow **Background activity → Open AI report** once it completes. The separate AI report needs human semantic review.

The recorded cloud verification from the preceding implementation completed authenticated `gemini-3-flash-preview` generation through the normal API/background workflow in English (6.6 seconds) and Arabic (10.1 seconds), using six synthetic posts and nine relationships. Independent schema/citation validation passed, separate immutable AI briefs were stored, and the baseline stayed unchanged. Its browser checks covered both languages, citation navigation, PDF export, Arabic right-to-left layout and a 390-pixel viewport. See `CLOUD_AI_SMOKE.json` and the standalone sample reports above. These are historical verification results; they do not certify the redesigned UI. OpenAI remains tested through controlled fixtures only. These checks establish execution; independent semantic support, Arabic quality and usefulness remain unmeasured. Preview availability and account access can change.

Run `python3 run.py --check` for the local readiness check. If the default port is occupied, first open the existing app; for a separate rehearsal workspace use `python3 run.py --port 8766 --db data/rehearsal.sqlite3`. Runtime observations and reviews stay in the local SQLite database and are not included in the source handoff archive.

Use **Settings → Backup & recovery → Download workspace backup**, or `python3 run.py --backup workspace-backup.sqlite3`, to save a consistent database snapshot. Recover with `python3 run.py --restore workspace-backup.sqlite3 --db data/recovered.sqlite3`, then start with `python3 run.py --db data/recovered.sqlite3`. Recovery validates recognized workspace databases up to 256 MiB, never overwrites an existing destination, and pauses restored monitors while keeping evidence, reviews, intervals and checkpoints. API keys are excluded. Restart monitors explicitly after reviewing the recovered workspace.

The normal combined F/S path completed genuine CPU inference with both pinned English checkpoints on the same two generated inputs (92.5 seconds, approximately 1,054 MiB peak RSS). This supersedes an earlier memory-limited attempt, and verifies execution only. Generated inputs have no ground-truth labels; full dataset pilots and deployment-domain validation remain pending.

An additional API/background job scored all eight synthetic walkthrough posts with both genuine checkpoints. Saved outputs include per-post model/input provenance, the original observations and frozen brief remained unchanged, and the browser displayed both models as loaded and their saved scores as available. See `LOCAL_MODEL_WORKFLOW.json`; this is also an operational check without ground-truth performance claims.

For an original local IRA CSV, run `python -m disinforadar.datasets ira original.csv new-observations.jsonl --source-timezone YOUR_CONFIRMED_IANA_ZONE --max-rows 500 > conversion-report.json`. Confirm and replace the timezone placeholder: the [source archive](https://github.com/fivethirtyeight/russian-troll-tweets) does not document its timezone. New JSONL output preserves tweet/account identifiers, original collection time, provenance and hashes without inventing links or labels. The archive does not supply matched organic controls or independently annotated episodes. Full conversion and benchmark requirements are in the root README.

Component pilots require a fresh `--output` directory for every attempt, including retries after failure. Existing directories and their artifacts are never overwritten.

## Completion boundary

The packaged local prototype and presentation materials are ready to rehearse. The remaining scientific work is the real campaign/control benchmark, component reruns and domain evaluation, a supported account model, measured warning time, and comparison of AI briefs against the deterministic baseline. Arabic AI reports are implemented; local Arabic F/S models and independently evaluated Arabic quality remain open. External corroboration and autonomous multi-agent investigation are future capabilities. A hosted public pilot requires the operational work listed in the implementation gates.

Before entering a specific hackathon, confirm its rules, deadline, required media and permitted claims. The materials use the project's existing AI Hackathon 2026 Track 2 framing; no organizer submission or public deployment has been made.
