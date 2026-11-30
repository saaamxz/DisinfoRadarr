# DisinfoRadar

## An evidence workspace for investigating coordinated public sharing

**Submission framing:** AI Hackathon 2026, Track 2; proposed alignment with SDG 16 through accountable access to information and support for analyst judgment. This framing does not imply organizer endorsement or a measured societal impact.

**Maturity:** working local research prototype. Campaign-detection accuracy, warning lead time, and operational impact remain to be established on real, independently labeled data.

### The problem

When similar claims appear across several public accounts, analysts must decide what deserves attention and reconstruct what was observable at the time. Similar wording, common links, and synchronized posting can signal an organized effort, but they also occur in legitimate announcements, preparedness exercises, and independent discussion of popular news. An unexplained risk score can obscure those differences.

DisinfoRadar helps an analyst move from a pattern to its underlying observations, inspect alternative explanations, and record a reasoned decision. Its central product is a traceable investigation: which accounts and posts formed the candidate, which relationships supported it, when the evidence became available, and what the analyst concluded.

### The working product

The local application accepts raw JSON, JSONL, or CSV observations and can fetch a public Mastodon hashtag feed. The connector samples the view available to `mastodon.social`; it is a best-effort public sample. Users can fetch on demand or enable server monitoring at a chosen interval. Monitoring continues without an open browser while the server runs, and its preferences survive restarts. Provider failures, capture times, and stale contact are visible.

The coordination baseline uses observations available by an explicit analytical cutoff. Within a 15-minute window, posts from different accounts are related when they occur within 120 seconds and share a canonical URL or sufficiently similar text. A candidate needs at least three accounts. Its experimental coordination index prioritizes inspection; it is uncalibrated and does not establish harmful intent.

The workspace presents account relationships, post-level timing evidence, historical cutoff inspection, search, and persistent human review. Investigations can be renamed, archived and restored; archiving pauses monitoring without deleting evidence. A bounded, **rule-based** investigation generates an immutable brief with resolvable citations, alternative explanations, missing-signal disclosures, member-record hashes, and an execution trace. Later observations produce a separate brief. Reviews remain separate, append-only records. Printable reports and JSON exports preserve evidence and provenance.

### The role of AI

Optional English adapters are implemented for news classification and emotion analysis, with explicit label semantics and model-revision provenance. Dashboard controls expose setup status, enable/disable, failure retry, and background re-scoring of stored observations. They are disabled by default and have not been validated for short Mastodon posts. There is no validated account model for the target platform. Missing signals remain unavailable, and the full composite stays null when any required signal is absent.

An explicit **Analyze evidence with AI** action sends a bounded subset of a frozen brief to selected Gemini or OpenAI APIs. Structured output and independent validation require citations to transmitted evidence. The model provides observations, hypotheses, alternatives and checks in English or Arabic; a human judges semantic support. It does not browse links, establish truth or bot status, or change detector scores. Accepted results are separate immutable briefs, with right-to-left Arabic reports when selected. Provider-isolated keys stay in memory or startup `.env`/environment configuration, outside SQLite and evidence exports.

### Demonstration and evidence

The offline walkthrough contains eight synthetic observations from five accounts. Three accounts share a scheduled preparedness notice and reminder; the remaining accounts discuss unrelated topics. The candidate is deliberately benign: the demonstration shows why coordination should trigger review rather than an automatic accusation. The analyst can inspect the cutoff, generate a cited brief, record a benign interpretation, and export the evidence. A live capture is an optional demonstration path; it may contain no candidate.

Automated checks cover validation, cutoff/hash audits, citations, immutable briefs, review persistence, credential isolation, monitoring and background jobs. Authenticated Gemini generated English and Arabic briefs through the normal API/background workflow on six synthetic posts and nine relationships. Both passed independent schema/citation checks and preserved the baseline; [the cloud smoke record](CLOUD_AI_SMOKE.json) retains the outcomes. OpenAI has fixture coverage only. Desktop/mobile checks cover the investigation flow. These establish engineering behavior, not detection quality or independently assessed AI usefulness.

The original notebook is preserved and statically audited. Saved component results are historical outputs, not freshly reproduced results or evidence of an integrated detector. Clean runners support explicit model/data revisions and preserved evaluation artifacts; each attempt requires a fresh output directory. Heavy model evaluations have not been rerun.

### Evaluation and research plan

A chronological campaign evaluator is implemented. It admits observations causally, links evolving groups, enforces an alert budget, and reports unique detections, misses, duplicate alerts, false alerts where annotation coverage permits, and signed warning lead time against independently specified milestones. Current campaign fixtures are synthetic engineering checks only.

The next scientific milestone is a sourced corpus for one platform and one monitoring task. Independent annotations must distinguish organized campaigns, legitimate coordinated activity, organic sharing, and unrelated traffic. Campaign/time-separated development and test sets will prevent near-duplicate leakage. Policy settings will be frozen on development data before test evaluation. URL, text, and timing ablations will test which evidence contributes value. Warning-time reports must retain misses and late alerts, rather than reporting only successful early detections.

### Pilot request and delivery boundary

The proposed next step is a supervised evaluation with analysts or a research partner who can help define the task, supply usable observations and campaign provenance, and independently review labels and briefs. Success criteria include campaign recall, review workload, semantic citation support, unsupported-claim rate, and analyst usefulness. The AI investigator should be compared against the frozen deterministic baseline, including Arabic output quality.

The 0.7.0 hackathon deliverable is the local prototype, repeatable synthetic demonstration, authenticated Gemini workflow, source/evaluation tooling, and research plan. Preview-model availability can change. A public pilot requires authentication, retention/deletion handling, hosted recovery and operational validation. Independent AI usefulness and Arabic quality, target-domain evaluation, a supported account model, and a real campaign benchmark remain gates. Autonomous agent teams and external corroboration are future capabilities.

**Repository evidence:** [run instructions](../README.md), [methods and evidence status](../AI_MODEL_DOCUMENTATION.md), [implementation gates](../IMPLEMENTATION_STATUS.md), and [demonstration script](../HACKATHON_DEMO.md). The supplied PDF and DOCX remain historical drafts; this proposal supersedes their implementation and results framing for the current prototype.
