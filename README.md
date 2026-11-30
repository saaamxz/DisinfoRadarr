# DisinfoRadar

DisinfoRadar is a local research application for investigating coordinated public sharing. Collect public Mastodon posts or import observations, inspect account relationships, create cited evidence reports, and record an analyst review. Optional Gemini or OpenAI analysis supports English and Arabic.

Coordination can be legitimate. The application does not establish whether a claim is false, an account is automated, or a campaign has malicious intent. Its detection rules and scores remain experimental.

## Run

Requires **Python 3.11 or later**. From the project folder:

```bash
python3 run.py
```

On Windows PowerShell:

```powershell
py -3 run.py
```

Open **http://127.0.0.1:8765/**. Keep the terminal running while using the application. First launch creates `.venv` and installs the pinned runtime dependencies; later launches reuse it. Installation needs internet access. The guided example and rule-based reports work offline afterward.

## First investigation

1. Click **Try guided example** to open the clearly labeled synthetic case.
2. Open **Evidence** and inspect the account connections and timing.
3. Click **Create evidence report** to read its findings and citations in **Reports**.
4. Use **Review this report** to record your judgment, or **Open printable report** to print/save a PDF.
5. For your own observations, choose **New investigation**, then import a file or follow a public Mastodon hashtag. The app opens **Data** for collection.

| View | Purpose |
| --- | --- |
| Overview | Investigation summary and suggested next action |
| Evidence | Coordination candidates, account connections, and timing |
| Reports | Cited reports, optional AI analysis, reviews, and exports |
| Data | Import/capture, monitoring, post search, and historical inspection |
| Settings | AI provider/language, optional local models, and workspace backup |

## Optional AI analysis

If `.env` does not exist, create it using `.env.example` as a template. For Gemini, set:

```env
GEMINI_API_KEY=your-key
DISINFORADAR_AI_PROVIDER=gemini
DISINFORADAR_AI_MODEL=gemini-3-flash-preview
```

Restart the server after editing `.env`. In **Settings**, confirm the provider/model and choose English or Arabic. Open an evidence report, click **Analyze evidence with AI**, then **Background activity → Open AI report** when it finishes. The selected model must be available to your provider account; preview availability can change.

Only the requested analysis sends a bounded evidence excerpt to the provider. The resulting report has citations and uncertainty; human review is required. Keys stay in local configuration or server memory and are excluded from evidence exports. Never commit `.env`.

## Documentation

- [User guide](docs/USAGE.md): setup, live collection, imports, reports, models, and backup/recovery.
- [Methodology](docs/METHODOLOGY.md): detection rules, signal semantics, provenance, and evaluation protocol.
- [Research status](docs/RESEARCH_STATUS.md): implemented capabilities, evidence limits, and remaining research.
- [Demonstration guide](docs/DEMO.md): walkthrough and presentation notes.
- [Current proposal](docs/PROPOSAL.md) and [pitch deck](docs/pitch.html).
- [Original research materials](research/README.md): paper draft, original proposal, historical notebook, and scenario dataset.
- [Component pilot notebook](notebooks/01_reproducible_component_pilots.ipynb).

## Repository layout

```text
src/disinforadar/   Application, collectors, analysis, storage, and research runners
web/               Investigation interface and simulator logic
examples/          Import templates, guided example, and synthetic benchmark
notebooks/         Reproducible component-pilot walkthrough
research/          Preserved historical research materials
docs/              User, method, research, and presentation documentation
run.py             Local launcher
index.html         Scoring simulator, served at /demo
```

API documentation is available at **http://127.0.0.1:8765/docs**. The simulator uses precomputed scenarios and is separate from the observation workspace.

Runtime observations and reviews are stored locally under `data/`. Use **Settings → Backup & recovery** for a restorable database snapshot. The app binds to localhost and has no authentication; a public deployment requires additional operational work. Real campaign accuracy, warning time, target-platform account modeling, and independent AI/Arabic-quality evaluation remain open research tasks.
