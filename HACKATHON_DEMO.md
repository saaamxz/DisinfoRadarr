# DisinfoRadar: demonstration and pitch

This is a practical presentation script for the 0.7.0 local prototype and its four-view investigation workspace. The figures in the walkthrough are scripted examples, not measured campaign-detection results. Update this document when new results have been independently verified.

## The idea in one sentence

DisinfoRadar helps an analyst spot potentially coordinated public sharing, inspect the underlying observations, and record an evidence-based review.

## A two-minute demonstration

1. **Set the problem (15 seconds).** “When a claim spreads quickly, analysts need to understand which accounts are sharing similar material and when. A pattern deserves inspection, but coordination alone does not prove deception.”
2. **Open the example (20 seconds).** Start the local app, open `http://127.0.0.1:8765/`, and click **Try guided example**. In **Overview**, identify the **synthetic** badge: the scenario is a legitimate preparedness exercise with unrelated posts. The workspace stores eight observations from five accounts. The guided example reuses its existing investigation.
3. **Inspect the pattern (30 seconds).** Open **Evidence** and show the candidate with three accounts and six posts. The relationship map connects accounts where captured posts shared a URL or similar wording within the detector's time rule. Open **Inspect account and timing evidence** for the actual relationships. Node placement is illustrative; a high coordination index is not a probability of harmful intent.
4. **Show human judgment (30 seconds).** Click **Create evidence report** to open **Reports**. Follow a citation, point to the observations and alternative explanations, then use **Review this report** to save a rationale such as “Benign scheduled preparedness exercise.” Open the printable report from its top actions. The report preserves the evidence at its cutoff; the review is stored separately.
5. **Explain the broader workflow (25 seconds).** Open **Data** to show collection/import controls and the stored posts. If the network is available, use **New investigation**, choose **Follow a public Mastodon hashtag**, continue to enter a name and hashtag, and create it. The app opens Data, where **Fetch public posts** captures a partial view from one server; it may contain no candidate. The synthetic example provides a reliable fallback for the same inspection workflow.

If time allows, return to the example and open **Data → Inspect a specific moment**. Set **Analyze up to**, click **Inspect this moment**, then return to Evidence. The field uses the computer's local timezone; the example's first three posts are at 10:00:00, 10:00:25 and 10:00:50 UTC on 28 November 2026. Before the third post is available there is no three-account candidate. In Cairo on that date, 10:00:20 UTC is 12:00:20 local time. A historical cutoff changes the inspection view while enabled server monitoring continues collecting new observations. **Latest window** clears the cutoff.

## Optional AI and operational demonstration

Allow another minute and recheck provider availability before the presentation:

1. Open the separate **Settings** view, select Gemini or OpenAI, English or Arabic, and a usable model/key. Alternatively set `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) or `OPENAI_API_KEY` in project `.env`, loaded at server startup. Dashboard keys stay in separate provider-specific memory slots; clearing a session key affects the selected provider and falls back to its environment key. Never record a key. Saving settings does not call the provider.
2. Return to **Reports**, select the evidence report, and click **Analyze evidence with AI** in its top actions. Show the job in **Background activity**, then click **Open AI report** on completion. Point out the citations, uncertainty and human-review requirement. The model receives a bounded captured subset, does not browse source links, and cannot establish truth or bot status.
3. Open its printable report; an Arabic AI brief uses an Arabic right-to-left report. The original deterministic brief remains available for comparison.
4. For live operations, open **Data**, select an interval and click **Start monitoring**. Closing and reopening the browser leaves the server collecting. **Pause monitoring** or **Manage investigation → Archive investigation** stops automatic collection; restoring leaves it paused. Search posts/account names in Data, search the investigation list, or rename a case under Manage investigation. Synthetic cases are grouped under **Examples**; on narrow screens expand **Investigations** first.

Copying the page URL preserves its investigation, view, selected report and analytical cutoff. Use that link to return to a rehearsed report in the same local workspace. Review text survives switching views while the page stays open; save the review before a reload or restart.

The recorded cloud verification from the preceding implementation completed authenticated `gemini-3-flash-preview` jobs in English (6.6 seconds) and Arabic (10.1 seconds) on six synthetic posts and nine relationships. Both passed independent schema/citation checks, saved separate immutable AI briefs and left the baseline unchanged; see [the cloud smoke record](submission/CLOUD_AI_SMOKE.json). This historical record does not claim another provider call during the UI redesign. OpenAI is covered by controlled fixtures only. Preview availability, account quota and permissions can change; retain the offline rule-based demonstration. Human semantic review and independent Arabic-quality evaluation remain open.

## Preparation and recovery

- Start the server with `python3 run.py` (`py -3 run.py` on Windows) and open the app before presenting. Full instructions are in [README.md](README.md). The dashboard and synthetic walkthrough work without network access after dependencies have been installed.
- Open the guided example and confirm its candidate, evidence map, and report are visible across Evidence and Reports. Export an evidence bundle from **Manage investigation** and use **Settings → Backup & recovery → Download workspace backup** for recovery. A database backup includes all investigations, evidence, reviews and non-secret settings; it excludes API keys.
- Live monitoring needs an internet connection and a public Mastodon endpoint. Provider availability, rate limits, and feed contents can change. Avoid relying on a particular live candidate appearing. The Python server must stay running for monitoring; enabled preferences resume when it restarts.
- Model scoring is optional. Install `.[models]`, enable local text models in settings, and use **Score stored posts** if you want genuine English model outputs. Both pinned F/S checkpoints passed a combined CPU smoke check on the same two generated posts (approximately 1,054 MiB peak RSS); this proves execution, not accuracy. First use can download checkpoints. Resolve failures before presenting; the coordination workflow works with those signals unavailable.
- The historical scoring simulator at `/demo` is separate from the observation workspace. Its precomputed scenarios are illustrative, not live predictions.
- The [56-second silent synthetic fallback recording](submission/DisinfoRadar_Demo.webm) documents the **previous 0.6.0 interface**, including a synthetic label, captured-post citation, saved benign review, evidence export and printable report. Its recorded workflow/media checks are historical; its layout and button labels differ from the 0.7.0 workspace. Use the current app for a UI demonstration. Captured Gemini sample reports are listed in `submission/README.md`.
- If the server says the port is already in use, open `http://127.0.0.1:8765/` first. For a separate rehearsal workspace, start `python3 run.py --port 8766 --db data/rehearsal.sqlite3` and open port 8766. Use a separate database for each running instance so their collectors do not monitor the same workspace concurrently.

To recover into a new workspace, run `python3 run.py --restore workspace-backup.sqlite3 --db data/recovered.sqlite3`, then `python3 run.py --db data/recovered.sqlite3`. Existing files are never overwritten. Restored monitors remain paused until explicitly started; review the recovered evidence and settings first. The original workspace and backup are unchanged. The accepted backup ceiling is 256 MiB.

For a historical archive rehearsal, the implemented IRA CSV adapter is documented in [README.md](README.md#historical-ira-archive-adapter). Its source timezone must be confirmed and supplied explicitly; the archive README does not specify one. Keep this separate from the demonstration's synthetic replay and from a future independently annotated campaign/control evaluation. Account attribution and a successful conversion do not establish detection accuracy.

## Suggested short pitch

“DisinfoRadar is an analyst workspace for investigating coordinated public sharing. It brings together a live public-source sample or imported observations, a time-bounded view of relationships between accounts, and an evidence brief with citations. The analyst can inspect an earlier moment, review alternative explanations, and record a decision with its supporting evidence.

“Our demonstration deliberately includes legitimate organized sharing. That matters because similar text and timing can be a public announcement as easily as a manipulation campaign. We use coordination to prioritize review, and we preserve uncertainty when model signals are unavailable.

“The next research milestone is a labeled benchmark with documented campaigns and legitimate controls. That will let us measure missed cases, false alerts, analyst workload, and warning time before claiming real-world performance.”

## Questions a judge may ask

| Question | Grounded answer |
| --- | --- |
| Does it detect fake news automatically? | Optional English text adapters are implemented but disabled by default and unvalidated for the live source. The current default highlights coordination evidence and supports human review. |
| Does a connected group mean bots or disinformation? | No. Similar timing, URLs, or text can arise in legitimate sharing. The brief includes alternative explanations. |
| Is the feed real time? | It polls a public Mastodon hashtag feed on demand or at a chosen server-side interval. Monitoring continues without a browser while the server runs. Coverage is partial; this is not a continuously hosted stream. |
| Are these autonomous AI agents? | The baseline brief uses deterministic rules. Optional user-requested Gemini or OpenAI analysis creates a separate cited brief from bounded captured evidence. It does not browse links or run an autonomous agent team. |
| What about accuracy and early warning? | The evaluator and synthetic mechanics checks exist. Real campaign accuracy and warning lead time have not yet been measured. |
| Can it run in Arabic? | Optional AI evidence reports support Arabic prose and right-to-left printable output. Local F/S checkpoints remain English-only; Arabic quality and detection-domain validation still need evaluation. |
| What happens when signals are missing? | They are shown as unavailable. The system does not create substitute probabilities or silently adjust the fusion weights. |
| Is it ready for public deployment? | The local prototype includes server monitoring and durable evidence, but still needs authentication, retention/deletion handling, hosted recovery and operational validation before a public pilot. |

## Submission checklist

- [ ] Confirm hackathon rules, judging criteria, deadline, demo length and submission format.
- [ ] Refresh the previous-interface fallback video to show the 0.7.0 views, synthetic label, account map, evidence citations and a saved review.
- [ ] Replace draft-paper claims only with traceable results; distinguish historical saved notebook outputs, synthetic checks, and any new real evaluation.
- [ ] Complete a sourced benchmark with organized benign and organic controls, and freeze development/test settings.
- [x] Prepare slides that show the problem, user workflow, architecture, evidence/limitations, evaluation plan and next steps. See `submission/DisinfoRadar_Pitch.pdf` and editable `submission/pitch.html`.
- [ ] Rehearse the pitch and keep a local evidence export available.
