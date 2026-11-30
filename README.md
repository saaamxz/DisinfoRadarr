# DisinfoRadar

Local-first coordination monitoring and analyst review prototype for AI Hackathon 2026, Track 2, aligned with SDG 16.

The 0.7.0 research workspace accepts **raw posts**, preserves post/account relationships, computes temporal coordination evidence, and stores analyst reviews and cited evidence reports. Four focused views—**Overview, Evidence, Reports, and Data**—guide an investigation from collection to review. Optional Gemini or OpenAI analysis supports English/Arabic; server monitoring, background scoring, printable reports, and backup/recovery support the local workflow. A chronological evaluator tests campaign detection against supplied labels. The original dashboard remains a separate **scenario simulator**.

## Run locally

From this repository, using Python 3.11 or later:

```bash
python3 run.py
```

The launcher creates `.venv`, installs the pinned core/test dependencies on the first run, and starts the local server. Later launches reuse that environment. Initial installation needs an internet connection; the synthetic walkthrough works offline afterward. On Windows PowerShell, use `py -3 run.py` from the project folder.

Open **http://127.0.0.1:8765/**. For a first look:

1. Click **Try guided example**. **Overview** shows what is stored and suggests a next step. This example uses synthetic data and reopens the existing example rather than creating a duplicate each time.
2. Open **Evidence**, inspect the sharing pattern, then click **Create evidence report**. The app opens the saved report in **Reports**.
3. Follow its citations, save your review, or use **Open printable report**. For Gemini analysis, configure **Settings**, return to the evidence report, and click **Analyze evidence with AI**. When the job finishes, use **Background activity → Open AI report**.

Use **Data** to import posts, collect live Mastodon observations, search records, or inspect an earlier moment. Use **New investigation** to choose a source, then enter its name; the new investigation opens in Data. The investigation list is searchable, with synthetic cases grouped under **Examples**. On a narrow screen, expand **Investigations** to switch cases. The [full walkthrough](#observation-workflow) and [presentation script](HACKATHON_DEMO.md) explain the evidence and its limits.

The [UI/UX plan](submission/UI_UX_PLAN.md) records the redesign approach; [UI verification](submission/UI_UX_VERIFICATION.json) records browser-check scope and results. Historical cloud/model checks retain their own dates and scope.

Set local configuration in `.env` in the project folder (copy `.env.example` if needed). For Gemini:

```env
GEMINI_API_KEY=your-key
DISINFORADAR_AI_PROVIDER=gemini
DISINFORADAR_AI_MODEL=gemini-3-flash-preview
```

`GOOGLE_API_KEY` is an alternative Gemini key name; OpenAI uses `OPENAI_API_KEY` and provider `openai`. Never share or commit `.env`. The launcher and CLI load it at startup; existing shell variables take precedence, blank entries are ignored, and changes require a server restart. Use one `KEY=value` per line; full-line comments and matching quotes are supported. Saved dashboard provider/model choices take precedence over environment defaults: select Gemini in **Settings** if an older preference is saved. Optional database and local-model variables are listed in `.env.example`.

Check local readiness without starting a server:

```bash
python3 run.py --check
```

For manual environment setup on Linux/macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.lock -e .
python -m disinforadar.cli
```

Or on Windows PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock -e .
.\.venv\Scripts\python.exe -m disinforadar.cli
```

The simulator is at `/demo`; API documentation is at `/docs`.

The tested core/test dependencies are pinned in `requirements.lock`. Optional ML dependencies are separate:

```bash
pip install -r requirements.lock
pip install -e .
pytest -q
```

The server binds to loopback with one process. In a source checkout, SQLite data lives in `data/disinforadar.sqlite3` and is excluded from Git. An installed wheel uses a writable user-data directory (`~/.local/share/disinforadar` on Linux, or `%LOCALAPPDATA%/disinforadar` on Windows). Override with `DISINFORADAR_DB` or `--db PATH`. This local application has no authentication; public hosting requires a separate hardening step. The existing Vercel URL is a historical static demo; these changes are not deployed there.

### Workspace backup and recovery

In **Settings**, open **Backup & recovery** and click **Download workspace backup**. This downloads a consistent SQLite snapshot of all investigations, observations, briefs, reviews and non-secret preferences; it includes committed WAL changes. API clients can use `GET /api/backup`. API keys are memory/environment settings and are not part of the backup.

The launcher also supports backup and restore without starting the server:

```bash
python3 run.py --backup workspace-backup.sqlite3
python3 run.py --restore workspace-backup.sqlite3 --db data/recovered.sqlite3
python3 run.py --db data/recovered.sqlite3
```

Use new destination paths: existing files are never overwritten. Recovery accepts recognized workspace databases up to 256 MiB and validates their schema/integrity before creating the new workspace. Restored monitoring is paused, while intervals, source checkpoints and evidence remain available; explicitly start each monitor after reviewing the recovered workspace. The original workspace and backup remain unchanged. An evidence JSON export is useful for review, but database backup is the recovery format.

## Observation workflow

1. Click **Try guided example**. Eight synthetic observations illustrate a benign preparedness campaign and unrelated discussion. Synthetic records are isolated from real/live runs; an existing example is reused.
2. In **Overview**, check the data coverage and suggested next action. Open **Evidence** to inspect the actual account/post relationships and timing evidence. Candidates require at least three distinct accounts.
3. To inspect an earlier moment, open **Data → Inspect a specific moment**, set the local-time cutoff, and click **Inspect this moment**. Return to Evidence to compare the available pattern. **Latest window** returns to the latest analysis.
4. In Evidence, click **Create evidence report**. Reports opens with the saved findings and actions at the top. Inspect the citations and alternative explanations; expand the technical details for hashes, missing signals and execution trace.
5. Use **Review this report**, enter your assessment and rationale, and click **Save review**. Candidate and report reviews survive server restarts. Switching views preserves an unsaved report review while the page stays open.
6. Use **Open printable report** to print or save a PDF, or **Download report JSON** for that report. **Manage investigation → Export evidence bundle** exports the complete observations, hashes, signal availability, configuration, source state, candidates, immutable briefs, and review history.

Search stored posts or account names in **Data → Observed posts**. Rename a case under **Manage investigation**. **Archive investigation** removes it from the active list and pauses monitoring while retaining all evidence and reviews; **Show archived** lets you restore it. Restoring leaves monitoring paused until you explicitly start it again. Local URLs preserve the investigation, view, selected report and analytical cutoff, so a copied link reopens that context in the same workspace. Settings is a separate view; opening it keeps the selected investigation.

Coordination does not establish deception. Parameters and the evidence index are experimental; campaign-detection accuracy and warning lead time remain unmeasured.

For a concise presentation script, fallback plan, and judge Q&A, see [HACKATHON_DEMO.md](HACKATHON_DEMO.md). The candidate relationship map shows account pairs in the retained evidence and labels any display limits; node positions are illustrative.

### Bounded evidence investigation

Brief assembly uses deterministic rules and stored evidence; it does not invoke an LLM or follow external links. Each brief freezes the exact candidate snapshot, member-record hashes, configuration, analytical cutoff, publication/observation times, and up to 200 retained relationships. Every finding cites the member posts or relationships that support it. The audit rejects missing members, inconsistent hashes, and evidence beyond the cutoff.

Existing briefs are immutable, including when later observations arrive. A changed snapshot produces a separate brief. Repeating the same frozen input returns the existing brief. Human reviews are append-only events stored separately; they are not automatically converted into training labels. Runs are bounded to 100 briefs.

The deterministic brief is also the frozen input to the optional AI analysis described below. External corroboration and a measured AI-versus-baseline comparison remain pending.

### Optional AI evidence analysis

1. Open **Settings**. Select **Google Gemini** or **OpenAI**, an accessible model, and English or Arabic report language. Defaults are `gemini-3-flash-preview` and `gpt-5-mini`, respectively. The Gemini default is a preview model; availability and account access can change.
2. Enter the selected provider's API key and save, or configure its key in `.env` before starting the server. Dashboard keys stay in process memory, separately for each provider, and never enter SQLite or evidence exports. Provider/model/language preferences persist. **Clear session key** clears the selected provider's in-memory key and falls back to that provider's environment key if present. Restarting clears all session keys; configured environment keys load again.
3. Open **Evidence → Create evidence report**, then click **Analyze evidence with AI** at the top of that report. Only this explicit action requests cloud analysis. The bounded request sends up to 40 captured post excerpts and 60 retained relationships, with account aliases. Source text can contain identifying information, so inspect the evidence before sending it.
4. Follow **Background activity**, then click **Open AI report** on the completed job. Reports opens the separate saved AI analysis. Inspect cited evidence, uncertainty, alternative explanations, and recommended checks. Arabic output also has an Arabic, right-to-left printable report.

Gemini uses [generateContent](https://ai.google.dev/api/generate-content) with [JSON-schema structured output](https://ai.google.dev/gemini-api/docs/structured-output). Its compact transport schema retains structure and citation enums; independent backend validation enforces every field-length/count bound before saving. Gemini 3 uses low thinking and a 180-second request timeout; hidden reasoning is not stored. OpenAI uses the [Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create) with [strict structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs) and `store: false`. Neither path enables tools. Independent validation checks the response schema and citation IDs before saving. Those checks establish reference integrity; a human must judge whether each claim is supported. AI does not fetch links, establish truth or automation, or modify detector scores. Failed requests leave the original brief intact.

Authenticated `gemini-3-flash-preview` analysis completed through normal API/background jobs in English (6.6 seconds) and Arabic (10.1 seconds) on the same bounded synthetic evidence: six posts and nine relationships. Both outputs passed independent schema/citation validation and were saved as separate immutable AI briefs; the original baseline stayed unchanged. See [the cloud smoke record](submission/CLOUD_AI_SMOKE.json). OpenAI is verified with controlled fixtures only. These operational checks do not measure semantic citation support, independent Arabic quality or analyst usefulness. Account quotas, model permissions and preview availability can change. The local walkthrough and rule-based briefs work without API access.

Background job status is bounded and held in server memory. Stored observations, source checkpoints, generated briefs, and human reviews survive restarts. Restarting clears the job list and the session API key; it does not automatically retry interrupted AI or scoring jobs.

## Connect public live data

Click **New investigation**, choose **Follow a public Mastodon hashtag**, then click **Continue**. Enter a name and one hashtag, and click **Create investigation**. In the resulting **Data** view, click **Fetch public posts**. Choose a collection interval and click **Start monitoring** to collect through the server scheduler. Monitoring continues when you close the browser while the Python server remains running. **Pause monitoring** or archive the investigation to stop automatic collection. Enabled monitoring preferences survive restarts and resume when the server starts again. A historical inspection cutoff changes your view; it does not stop server collection.

- Fixed source: `https://mastodon.social/api/v1/timelines/tag/{hashtag}`. No credentials are needed while this server permits public preview.
- Coverage is a best-effort sample visible to one federated server, not a complete network stream.
- Initial capture retrieves at most 40 recent statuses. Subsequent polls drain up to three pages and retain backlog checkpoints.
- Repeated observations are deduplicated. Checkpoints advance after storage. Source errors, rate limits, contact times, and stale contact are visible.
- Private statuses and native boosts are excluded. Self-declared account bot flags are metadata, not model probabilities.
- Publication, observation, and profile-snapshot times are distinct. Polling does not receive deletion events; snapshots may become stale.

A real HTTP smoke test successfully captured public posts during implementation. Automated tests use transport fixtures. [Provider documentation](https://docs.joinmastodon.org/methods/timelines/#tag)

RSS would be useful as a future news/reference source, but does not replace social-account observations. Bluesky public search returned HTTP 403 here and is not represented as an implemented connector.

## Import raw observations

Click **New investigation → Import a file → Continue**, enter a name, and create the investigation. In **Data → Import raw posts**, upload JSONL, a JSON array, or CSV; limits are 500 observations/two megabytes per import and 5,000 observations per run. **File format and example** shows an accepted record.

Dashboard imports run in the background with visible progress. You can keep inspecting saved evidence while enabled text models load. API clients can opt in with `POST /api/runs/{id}/import?background=true`; the default API import remains synchronous. Import failures are shown in **Background activity** without replacing stored observations.

```json
{"post_id":"actual-source-id","account_id":"actual-author-id","source":"my_source","text":"Observed post text","created_at":"2026-11-28T10:00:00Z","observed_at":"2026-11-28T10:00:05Z","language":"en","urls":["https://example.org/article"]}
```

Timezones are required. When historical observation time is absent, replay explicitly assumes publication-time availability; it does not reconstruct historical account metadata. `examples/raw_posts.csv` is only a schema template.

Use a short source identifier containing letters, digits, underscores, hyphens or dots (for example `mastodon` or `my_source`). Colons are reserved for separating source and observation IDs. CSV rows must match their header's column count; malformed rows are rejected with a validation message.

The original `cognitive_defense_complete_dataset.csv` contains precomputed scenarios and belongs in the simulator. That simulator now consistently uses the paper/CSV baseline: F/B/C/S weights **0.30/0.30/0.25/0.15**, boundaries **35/55/75** on a 0–100 scale. Presets, missing-value handling, CSV round-trip, pagination, and local acknowledgments have been corrected.

### Historical IRA archive adapter

The adapter converts an original local CSV from the [FiveThirtyEight/Clemson archive](https://github.com/fivethirtyeight/russian-troll-tweets) into raw-observation JSONL. It does not download data or create ground-truth labels. The archive documents publication and harvest dates but does not specify a timezone; confirm the source timezone before using it for chronological evaluation.

```bash
python -m disinforadar.datasets ira original-archive.csv new-observations.jsonl \
  --source-timezone YOUR_CONFIRMED_IANA_ZONE --max-rows 500 > conversion-report.json
```

Replace the timezone placeholder with a confirmed IANA zone and record its evidence. The supplied value remains an explicit conversion assumption. Output keeps original tweet IDs and uses the archive's reconstructed `alt_external_id` account key by default, preserving both author-ID fields in provenance; some `external_author_id` values are rounded. There is no silent fallback to a different identity. Publication time becomes `created_at`, and actual harvest time becomes `observed_at`. Ambiguous/nonexistent local times are rejected by default; an explicit `--ambiguous-time earlier` or `later` records that policy. Unknown language names stay unmapped. URL evidence comes only from HTTP(S) links actually present in text; redirect fields remain provenance metadata.

Use a new output filename. Conversion is bounded and atomic, rejects malformed/duplicate records, and prints counts, rejection reasons, full local-file/output hashes, a processed-row aggregate hash and assumptions. Individual original-row hashes are stored in each output observation's provenance. The default 500-row limit fits one dashboard import; output also respects the two-megabyte ceiling. The archive's account attribution supplies neither matched organic controls nor episode/intent labels. Those annotations and timezone verification are still needed before a credible benchmark; a historical Twitter corpus alone does not validate Mastodon deployment.

## Optional real model inference

Default installation provides coordination evidence. F/B/S remain **unavailable**, and the composite remains null if a required signal is missing. No substitute probabilities or silent weight renormalization are used.

```bash
pip install -e '.[models]'
export DISINFORADAR_ENABLE_MODELS=1
# Optionally pin immutable Hugging Face commits:
# export DISINFORADAR_FAKE_REVISION=...
# export DISINFORADAR_EMOTION_REVISION=...
# export DISINFORADAR_MODEL_DEVICE=0  # GPU; default -1 is CPU
python -m disinforadar.cli
```

You can enable or disable local text models from **Settings** after installing the optional dependencies. Expand **Local text models** for missing packages, unloaded/loaded checkpoints, and failures without downloading models. **Reset model failures for retry** clears a failed setup so it can be retried after correction. Models download on the next requested inference, rather than when you save settings.

A saved dashboard choice takes precedence over `DISINFORADAR_ENABLE_MODELS` on later starts. The two pinned checkpoints require about 1 GB of weights plus the ML libraries and runtime memory. For Linux projects on a Windows/NTFS mount, use a Linux-filesystem environment for optional ML if large package extraction fails; this mount rejected part of the PyTorch install during verification despite free disk space. The lightweight core launcher does not require PyTorch.

In **Data**, click **Score stored posts** to run a background job over existing observations; progress and errors appear in **Background activity**. This updates stored signal assessments and the current candidate analysis while preserving raw observations and previously frozen briefs. Identical text reuses a bounded inference cache with separate post provenance. New imports and live captures use the effective model setting.

English-only adapters use `hamzab/roberta-fake-news-classification` and `SamLowe/roberta-base-go_emotions`, record model revisions/mappings, and score the same post. FAKE probability is selected by label. Unknown/non-English inputs, unsupported label outputs, and inference failures are explicit.

These article/Reddit checkpoints are unvalidated on Mastodon crisis posts. There is **no validated live-platform account model**, so B and the full composite remain unavailable. The Instagram pilot is not reused across platforms. Local Arabic news/emotion checkpoints and their held-out evaluation remain pending; optional Arabic AI evidence reports are implemented separately.

Local CPU setup, both pinned weight hashes, and the normal combined F/S inference path were verified on two generated English inputs. Both checkpoints scored the same posts in one process, with a measured peak resident memory of approximately 1,054 MiB over 92.5 seconds. An earlier emotion attempt stopped at the host's memory safety floor; the later successful combined check supersedes that execution limitation. See [the recorded smoke test](submission/LOCAL_MODEL_SMOKE.json). Generated inputs have no ground-truth labels: this verifies execution, not accuracy, domain transfer, or the full dataset pilots.

To repeat that operational check on Linux, activate the optional-ML environment after both pinned checkpoints have been cached, then run:

```bash
python scripts/verify_models.py
```

This runs offline with two CPU threads, a 600-second timeout, a 2,048 MiB child-memory ceiling and a 750 MiB host-memory reserve; it requires at least 2,798 MiB available before starting. It writes a fresh timestamped report under `artifacts/verification/`, preserves earlier reports, and leaves the app's database and model preference unchanged. Missing cached weights or resource limits produce an explicit unsuccessful result.

## Audit and reproduce the pilots

The historical notebook is preserved. Start with `notebooks/01_reproducible_component_pilots.ipynb`.

```bash
python scripts/audit_pilot.py
# The models extra and explicit downloads/inference are required below:
python -m disinforadar.pilots news --limit 50 --output artifacts/news-pilot
python -m disinforadar.pilots emotion --limit 50 --output artifacts/emotion-pilot
python -m disinforadar.pilots instagram --limit 50 --output artifacts/instagram-pilot
```

Use `--limit 0` for full evaluation. Each `--output` must be a new directory; existing or failed-run directories are never reused, so choose a fresh path for every attempt. Model and dataset commits are pinned by default; `--model-revision` / `--dataset-revision` deliberately override them. Runners save manifests, predictions, and metrics. Emotion threshold selection uses official validation data, with separate test comments. Instagram remains an independent fake-profile experiment. Heavy evaluations were **not rerun during this implementation**.

The static audit extracts the historical matrix and corrects the headline interpretation: 98.10% is TRUE-class F1; FAKE-class F1 is approximately 97.84%. This is arithmetic on saved outputs, not a new benchmark. Training overlap remains unaudited.

## Evaluate campaigns chronologically

The bundled benchmark is **synthetic engineering data**, not research evidence. It intentionally contains legitimate organized sharing, a fictional scripted campaign, independent readers sharing one news URL, and a missed campaign with too few captured accounts.

```bash
python -m disinforadar.evaluation \
  --posts examples/benchmark_posts.jsonl \
  --manifest examples/benchmark_manifest.json \
  --policy examples/evaluation_policy.json \
  --output artifacts/campaign-engineering-v1.json
```

Use a new output path on each run; existing reports are never overwritten. This example should emit three review alerts: two coordinated episodes and one organic-sharing false alert. One positive episode is missed. These expected counts verify the evaluator; the resulting ratios must not appear as real-world performance claims.

For a real benchmark:

1. Supply raw JSONL with stable identities and actual observation times where available.
2. Independently annotate episodes with source-qualified member post IDs, coordination labels, intent labels, label evidence, and a documented annotation protocol. Declare exhaustive or partial coverage. Scripted intent labels belong only in synthetic data.
3. Set `split` to `development` or `test` and `synthetic` to `false`. Real benchmarks require timezone-aware `evaluation_start` and `evaluation_end` fields, including quiet monitoring periods. Label episodes for that horizon. All observed posts must match the synthetic flag. Membership must be exclusive; exhaustive annotation must cover every observation.
4. Select policy settings on development cases and freeze the policy JSON before evaluating the test split. Defaults are examples, not calibrated thresholds.
5. Declare reference milestones with independent evidence before interpreting warning times. Retain misses and late alerts in the report.

The runner admits observations causally, polls at a fixed cadence, links evolving account groups online, and enforces a per-UTC-day alert budget. Linked groups must retain part of their initial account set, limiting drift into unrelated campaigns. Matching uses the emitted component only, at least three labeled accounts, and a configured account-purity threshold. Future campaign membership cannot move an alert earlier. Duplicate alerts consume budget and receive no additional true-positive credit. The common matching deadline is the monitoring horizon's end; milestones remain reference points for signed lead time.

The synthetic example infers a rounded observation span; it cannot represent unknown quiet periods. Explicit horizons include only scheduled polls at/before their end. Runs exceeding 2,000 ticks fail instead of silently truncating; split the corpus or increase the declared cadence. The evaluated emission policy is an experimental operating policy; dashboard candidate history is not a deployed notification service.

The task is **coordination detection**: legitimate organized campaigns are positives. Intent is reported separately as review workload; this runner does not evaluate an automated harmfulness decision. Partial annotation suppresses precision and false-alert rates. Signed warning lead time, detected-only median, missed episodes, and early recall are reported together. Publication-time assumptions, 400-post truncation, policy hashes, input hashes, and implementation hashes remain explicit.

See `AI_MODEL_DOCUMENTATION.md` for methods and `IMPLEMENTATION_STATUS.md` for remaining gates. The PDF/DOCX are historical drafts and have not been rewritten to claim new results.

## Hackathon handoff

The current proposal and printable presentation are in `submission/`. Start with [the demo script](HACKATHON_DEMO.md), then review [the current proposal](submission/PROPOSAL.md) and [the pitch deck](submission/pitch.html). The original PDF/DOCX remain historical source drafts.

Build an installer and a source handoff archive locally:

```bash
python -m pip wheel . --no-deps --wheel-dir artifacts/dist
python scripts/prepare_release.py
```

The wheel includes the dashboard, simulator and walkthrough assets and can run outside the source checkout. The ZIP includes the source, tests, examples, original research drafts and submission materials with a SHA-256 file manifest. It excludes runtime databases, live captures, credentials and environments. Generated files are in `artifacts/` and are not published automatically. Existing source archives are never overwritten; pass `--output PATH` to create another.
