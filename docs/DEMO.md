# Demonstration and pitch

A short presentation guide for the 0.7.0 local workspace. The guided example is synthetic and deliberately benign; it demonstrates the workflow, not measured campaign performance.

## Two-minute walkthrough

1. **Introduce the problem.** “Similar posts and synchronized sharing deserve inspection, but coordination alone does not prove deception. DisinfoRadar connects a pattern to the captured evidence and an analyst's judgment.”
2. **Open the example.** Start the app with `python3 run.py`, open [the local workspace](http://127.0.0.1:8765/) and click **Try guided example**. Overview shows eight synthetic posts from five accounts. Existing examples are reused.
3. **Inspect the evidence.** Open **Evidence**. Show the three-account, six-post candidate and expand **Inspect account and timing evidence**. Explain the shared links, similar text and timing. Map positions are illustrative; the coordination index is uncalibrated.
4. **Create a report.** Click **Create evidence report**. In **Reports**, follow a citation and read the alternative explanations. Use **Review this report** to save a rationale such as “Benign scheduled preparedness exercise.” The review stays separate from the frozen report.
5. **Show the handoff.** Use **Open printable report** or **Download report JSON**. Open **Data** to show stored observations and the import/collection workflow. A live public capture is optional and may contain no candidate.

If time allows, use **Data → Inspect a specific moment** to choose a cutoff before the third linked account appears, then return to Evidence. Explain that only evidence available by that moment contributes. **Latest window** clears the cutoff. The input uses the computer's local timezone; stored times retain timezone information.

## Optional AI demonstration

Configure the provider, accessible model and report language in **Settings**, using an environment key or a session key. Never show a key during a presentation. Saving settings does not request analysis.

Return to a baseline report and click **Analyze evidence with AI**. Follow **Background activity**, then **Open AI report** when it completes. Show its citations, uncertainty and recommended checks. Arabic reports have right-to-left printable output. The original baseline remains available.

The AI receives only a bounded captured subset and does not browse links or establish truth, automation or intent. Citation-reference validation does not establish semantic support. Authenticated Gemini English/Arabic workflows have completed on synthetic evidence; OpenAI has controlled-fixture coverage only. Independent AI usefulness and Arabic-quality evaluation remain open. Provider access and availability can change, so retain the offline baseline walkthrough.

## Live-data path

Select **New investigation → Follow a public Mastodon hashtag → Continue**. Enter a name and hashtag, then create the investigation. In **Data**, click **Fetch public posts**. To demonstrate periodic collection, choose an interval and **Start monitoring**. **Pause monitoring** or archiving stops automatic collection.

This is a partial public view from one Mastodon server. Feed contents and network availability change. Collection continues without an open browser while the Python server runs; a historical inspection cutoff changes the view without stopping monitoring. Do not depend on a particular live candidate appearing during the presentation.

## Preparation

- Follow the [usage guide](USAGE.md) and open the example before presenting. The example and deterministic reports work offline after dependencies are installed.
- Save a review and download an evidence bundle from **Manage investigation**. Use **Settings → Backup & recovery → Download workspace backup** to preserve the whole workspace. Database backups exclude API keys.
- Keep optional local models disabled unless their dependencies and checkpoints are ready. They are not needed for coordination evidence or the synthetic walkthrough.
- Save review text before reloading or restarting. Copied local URLs preserve the investigation, view, selected report and analytical cutoff within the same workspace.
- Use the current [proposal](PROPOSAL.md) and editable [pitch deck](pitch.html). Open the deck in a browser; use its controls or arrow keys, and **Print / PDF** for landscape slides.

## Suggested pitch

“DisinfoRadar helps analysts investigate coordinated public sharing. It connects imported or publicly captured posts to time-bounded relationships between accounts and a cited evidence report. Analysts can inspect an earlier moment, consider alternatives and preserve a reasoned review.

“Our example shows legitimate organized sharing because similar text and timing can describe a public announcement as easily as a manipulation campaign. We use coordination to prioritize inspection and leave unsupported signals unavailable.

“The next research milestone is an independently labeled campaign benchmark with legitimate controls. That will let us measure missed cases, false alerts, review workload and warning time before claiming real-world performance.”

## Questions and grounded answers

| Question | Answer |
| --- | --- |
| Does it automatically detect fake news? | The default highlights coordination evidence. Optional English content/emotion adapters are disabled by default and unvalidated on the live source. Human review is central. |
| Does a connected group mean bots or disinformation? | No. Legitimate announcements and organized activity can produce the same pattern. |
| Is the feed real time? | It polls a public hashtag on demand or at a server-side interval. Coverage is partial and the local server must stay running. |
| Are these autonomous agents? | Baseline reports are deterministic. Optional Gemini/OpenAI analysis creates a separate cited report from captured evidence, without browsing or an autonomous agent team. |
| What is its accuracy or warning lead time? | These remain unmeasured on real campaigns. Synthetic evaluator checks verify mechanics, not research performance. |
| Does it support Arabic? | AI report prose and right-to-left print output are supported. Arabic quality needs independent assessment; local content/emotion models remain English-only. |
| What happens when a signal is missing? | It stays unavailable. A full composite requires every component; weights are not silently changed. |
| Is it ready for a public pilot? | It is a local prototype. Authentication, retention/deletion handling, hosted recovery and operational validation are still required. |

For detailed evidence boundaries, see [methodology](METHODOLOGY.md) and [research status](RESEARCH_STATUS.md).
