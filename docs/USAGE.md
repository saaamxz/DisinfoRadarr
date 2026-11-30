# DisinfoRadar user guide

[Project overview](../README.md) · [Methodology](METHODOLOGY.md) · [Research status](RESEARCH_STATUS.md)

## Start and configure

Run `python3 run.py` from the project folder, or `py -3 run.py` on Windows. Open **http://127.0.0.1:8765/**. The launcher installs the pinned runtime dependencies on its first run and reuses `.venv` afterward. Stop the server with Ctrl+C.

For a manual installation:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.lock -e .
python -m disinforadar.cli
```

On Windows, use `.venv\Scripts\python.exe` in place of the activated Python interpreter. To check readiness without starting a server, run `python3 run.py --check`.

The default address is local to your computer. For another port or database, use `python3 run.py --port 8766 --db data/another-workspace.sqlite3`. Use a separate database for each running server.

## AI settings and credentials

Use `.env.example` as a template for a new `.env` in the project folder. Set `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) for Gemini, or `OPENAI_API_KEY` for OpenAI. Optional defaults are `DISINFORADAR_AI_PROVIDER`, `DISINFORADAR_AI_MODEL`, and `DISINFORADAR_AI_LANGUAGE` (`en` or `ar`). Keep existing credentials when updating a configuration file.

The launcher and CLI load `.env` at startup. Existing shell variables take precedence, blank entries are ignored, and a configuration-file change requires a server restart. Saved provider/model/language preferences take precedence over environment defaults; confirm them in **Settings**.

Alternatively, enter a session key in Settings and click **Save settings**. Session keys are held in server memory, separately for each provider. **Clear session key** clears the selected provider's memory key and falls back to its environment key if present. Restarting clears session keys and reloads environment configuration. Keys are excluded from SQLite preferences, settings responses, and evidence exports.

AI analysis runs only when explicitly requested from a report. It sends up to 40 captured post excerpts and 60 retained relationships to the selected provider. Account aliases do not remove identifying information embedded in source text or links. Inspect the evidence before requesting cloud analysis.

## Learn with the guided example

1. Click **Try guided example**. An existing example is reused, avoiding duplicate cases. On a narrow screen, expand **Investigations** to find this action.
2. Overview shows eight synthetic observations from five accounts and suggests the next action.
3. Open **Evidence**. Three accounts share a legitimate preparedness notice; inspect the relationship map and **Inspect account and timing evidence**.
4. Click **Create evidence report**. Reports opens the saved findings, alternative explanations, and citations.
5. Follow a citation to the captured record. Use **Review this report**, enter a rationale, and click **Save review**.
6. Open the printable report, download its JSON, or export the complete evidence bundle under **Manage investigation**.

The scenario deliberately illustrates benign coordination. Its counts and outcomes are not measurements of real detection accuracy.

## Collect public live posts

Choose **New investigation → Follow a public Mastodon hashtag → Continue**. Enter a name and one hashtag, then **Create investigation**. The case opens in **Data**.

- **Fetch public posts** captures once.
- **Start monitoring** polls at the selected interval while the Python server runs, including when the browser is closed.
- **Pause monitoring** stops automatic collection. Archiving the case also pauses it.

The source is the public hashtag timeline visible to `mastodon.social`. Coverage is partial and depends on endpoint availability and rate limits. Initial capture fetches at most 40 recent statuses; later polls use bounded pagination and deduplicate repeated observations. Private statuses and native boosts are excluded. Source status, failures, and last contact appear in Data.

Monitoring preferences survive server restarts. Closing the server stops collection until it starts again. A historical inspection cutoff changes the view while enabled monitoring continues. A live sample may contain no candidate.

## Import your own observations

Choose **New investigation → Import a file → Continue**, enter a name, and create the case. In Data, use **Import raw posts** to upload JSONL, a JSON array, or CSV. Each import accepts up to **500 observations and 2 MB**; each investigation holds up to **5,000 observations**. Imports run in the background; follow **Background activity** for results or errors.

Required fields are `post_id`, `account_id`, `source`, `text`, and timezone-aware `created_at`. Include `observed_at` when known. For JSONL, place one object on each line:

```json
{"post_id":"post-1","account_id":"account-1","source":"my_source","text":"Observed post text","created_at":"2026-11-28T10:00:00Z","observed_at":"2026-11-28T10:00:05Z","language":"en","urls":["https://example.org/article"]}
```

Use a short source name with letters, digits, underscores, hyphens, or dots. Colons are reserved for separating identities. CSV rows must match the header. See [the CSV template](../examples/raw_posts.csv) and the in-app **File format and example**.

When observation time is missing, historical replay explicitly assumes publication-time availability. It does not reconstruct historical account profiles. The [historical scenario CSV](../research/cognitive_defense_complete_dataset.csv) contains precomputed simulator inputs rather than raw observations.

## Inspect evidence and time

In Evidence, inspect groups of at least three accounts linked by shared URLs or similar text close in time. Open the account/timing details and underlying records. The coordination index is experimental and does not establish deception or automation.

In **Data → Inspect a specific moment**, choose a local date/time and click **Inspect this moment**. Return to Evidence to examine what was available then. **Latest window** returns to the latest analysis. The default analytical window is 15 minutes, with at most 400 visible observations analyzed per snapshot; truncation is disclosed.

Search text or account names under **Data → Observed posts**. The results respect the selected cutoff; use Previous/Next for pagination. Investigation search is separate in the sidebar, where synthetic cases are grouped under Examples.

## Reports, AI, and reviews

Create an evidence report from a candidate. It freezes the candidate, cutoff, captured records, configuration, hashes, and retained relationships. Later observations do not rewrite it. Repeating the same frozen input returns the existing report.

At the top of a report:

- **Analyze evidence with AI** requests a separate Gemini/OpenAI analysis. Follow Background activity and choose **Open AI report** after completion. The original report stays intact if a request succeeds or fails.
- **Review this report** moves to the review form. Choose a status, record your reasoning, and **Save review**.
- **Open printable report** opens a standalone page for browser printing or saving as PDF. Arabic AI reports have right-to-left output.
- **Download report JSON** exports that report.

Citations expand the captured evidence. Technical details include signal availability and provenance. AI analysis uses captured evidence without following source links; a valid citation ID does not prove that its associated claim is supported. Human review remains necessary.

Saved reviews are separate from frozen evidence and persist across restarts. Unsaved drafts survive view changes while the page remains open; save before reloading or closing it. Background job status is held in memory and clears on restart; completed observations, reports, and reviews remain stored. Interrupted jobs are not automatically retried.

## Manage an investigation

Use **Manage investigation** to rename a case, export its complete evidence bundle, or archive it. Archiving pauses monitoring and retains the records. Enable **Show archived** in the picker to restore it; restoration leaves monitoring paused until explicitly started.

Copied page URLs preserve the selected investigation, view, report, and analytical cutoff within the same workspace. Visiting Settings keeps the selected investigation.

## Optional English text models

Core coordination and rule-based reports work without local ML packages. To add the optional content/emotion adapters:

```bash
.venv/bin/python -m pip install -e '.[models]'
```

Windows:

```powershell
.venv\Scripts\python.exe -m pip install -e ".[models]"
```

In Settings, enable local English text models and save. Then use **Data → Score stored posts**. Model weights download on the next requested inference; installation and first inference require internet access and sufficient disk/memory. **Local text models** shows setup/loading/failure status. After correcting a failure, use **Reset model failures for retry**, then request scoring again.

The English news and emotion checkpoints are unvalidated for short Mastodon crisis posts. Arabic AI report generation is separate from these English signal models. There is no validated target-platform account model, so the full composite remains unavailable. Missing values are never replaced with invented probabilities. See [Methodology](METHODOLOGY.md).

## Backup and recovery

Use **Settings → Backup & recovery → Download workspace backup**. This downloads a consistent SQLite snapshot of investigations, observations, reports, reviews, and non-secret preferences. API keys are excluded. Evidence JSON exports support review; database backups support restoration.

The launcher also supports:

```bash
python3 run.py --backup workspace-backup.sqlite3
python3 run.py --restore workspace-backup.sqlite3 --db data/recovered.sqlite3
python3 run.py --db data/recovered.sqlite3
```

Choose new destination paths: existing files are never overwritten. Recovery validates recognized workspace databases up to 256 MiB. Restored monitors are paused; inspect the recovered workspace before restarting collection.

In a source checkout, the default database is `data/disinforadar.sqlite3`. Installed packages use a writable user-data directory. Override with `--db PATH` or `DISINFORADAR_DB`. Local data, credentials, and generated outputs are excluded from Git.

## Research runners

The package includes separate component-pilot and chronological-evaluation commands. Install the optional models dependencies for component experiments; they may download datasets and checkpoints.

```bash
python -m disinforadar.pilots news --limit 50 --output artifacts/news-pilot
python -m disinforadar.pilots emotion --limit 50 --output artifacts/emotion-pilot
python -m disinforadar.pilots instagram --limit 50 --output artifacts/instagram-pilot
```

Use a fresh output directory for every attempt, including retries after failure. `--limit 0` requests full evaluation. Model/data revisions are pinned by default; deliberate overrides use `--model-revision` and `--dataset-revision`. Full dataset and deployment-domain validation remain pending.

The bundled campaign example is synthetic engineering data:

```bash
python -m disinforadar.evaluation \
  --posts examples/benchmark_posts.jsonl \
  --manifest examples/benchmark_manifest.json \
  --policy examples/evaluation_policy.json \
  --output artifacts/campaign-example.json
```

Choose a new output file. These scripted outcomes verify the machinery and must not be presented as real-world performance. The annotation and evaluation requirements are documented in [Methodology](METHODOLOGY.md).

For a local original IRA archive CSV, the adapter is available with `python -m disinforadar.datasets ira --help`. It requires an explicit caller-confirmed source timezone and writes bounded raw-observation JSONL without inventing labels or source links. Follow the source/time/annotation requirements in [Research status](RESEARCH_STATUS.md).
