# Implementation and research status

DisinfoRadar 0.7.0 is a working **local analyst workspace**, with live public-source sampling, imported observations, coordination evidence, cited reports and persistent human review. Its software behavior and its research claims have different evidence requirements. Real campaign-detection accuracy, warning lead time and analyst impact remain unmeasured.

## Current capabilities

| Area | Available now | Boundary |
| --- | --- | --- |
| Analyst workflow | Overview, Evidence, Reports and Data views; separate Settings; guided setup; searchable investigations; rename/archive/restore. | Designed for local use, without public-user authentication. |
| Observations | JSON/JSONL/CSV imports; public Mastodon hashtag capture; deduplication; publication/capture timestamps; search and cutoff inspection. | A partial public sample from one server, not network-wide coverage. |
| Monitoring | Server-side intervals, persisted preferences/checkpoints, visible source errors, pause/archive controls. | Collection requires the local server to remain running; deletion events are not captured. |
| Coordination | Independent URL/text/timing baseline, account relationships and retained post-level evidence. | Uncalibrated review candidates, not proof of bots, deception or intent. |
| Evidence reports | Frozen snapshots, resolvable citations, configuration/record hashes, alternatives, printable/JSON exports and separate reviews. | Reports document captured evidence; they do not establish source-claim truth. |
| Optional AI reports | User-requested Gemini/OpenAI analysis of bounded captured evidence; English/Arabic; separate immutable results. | No browsing, external corroboration or autonomous agent team. Human semantic review is required. |
| Optional local models | English news/emotion adapters, explicit label extraction, revision provenance, background re-scoring and unavailable-value handling. | Disabled by default and unvalidated on short Mastodon posts; no validated live-platform account model. |
| Recovery | Consistent workspace backup, validated recovery to a new database and paused restored monitors. | Local recovery, rather than a hosted operations service. |
| Historical data | Archive conversion with explicit timezone assumptions, preserved identities and publication/collection provenance. | Conversion supplies observations, not campaign labels or controls. |
| Evaluation | Chronological replay, online alert lineage/budget, one-credit matching, misses/duplicates and signed warning-time accounting. | Synthetic mechanics checks only; a real independent campaign corpus is still needed. |

Authenticated Gemini English/Arabic workflows have completed on synthetic evidence. OpenAI has controlled-fixture coverage only. Both English local checkpoints have also completed operational inference. These checks establish execution and validation paths, not semantic accuracy, language quality, detection performance or deployment-domain transfer.

## Historical research evidence

The [research directory](../research/README.md) preserves the original proposal, paper draft, notebook and scenario CSV. They document the project's origins and reported component pilots. Saved notebook outputs have not been freshly reproduced; unrelated component examples do not establish an integrated detector. The scenario CSV is illustrative, including its supplied lead-time values.

The [methodology](METHODOLOGY.md) records corrected interpretation of the saved news matrix and the component limitations. In particular, the reported 98.10% F1 corresponds to the TRUE class; FAKE-class F1 from the saved matrix is approximately 97.84%. Neither is campaign-detection accuracy. Claims in historical drafts should be revised only after new traceable evaluations.

## Next research priorities

1. **Establish a real evaluation corpus.** Choose one platform and monitoring question. Document campaign provenance, organized benign activity, organic sharing and unrelated traffic. Obtain independent annotations, resolve disagreements and freeze campaign/time-separated development/test partitions. Avoid random near-duplicate post splits.
2. **Measure coordination performance.** Freeze policy on development cases. Report campaign recall, misses, duplicate alerts, false alerts where coverage permits, review workload and capture limits. Retain a simple baseline and ablate URL, text and timing evidence.
3. **Measure warning time honestly.** Establish independently supported milestones and explicit monitoring horizons, including quiet periods. Retain late alerts and misses alongside detected-only lead-time summaries and early recall.
4. **Re-evaluate component models.** Use fixed model/data revisions, separate validation/test data and preserved predictions. Audit training overlap and domain transfer. Develop a justified target-platform account model before enabling B; evaluate Arabic checkpoints separately from Arabic report generation.
5. **Evaluate AI against the deterministic baseline.** Independently assess semantic citation support, unsupported-claim rate, Arabic quality and analyst usefulness on frozen cases. Citation-ID validity alone is insufficient. External corroboration is a separate future capability.
6. **Prepare a supervised pilot.** Add authentication, retention/deletion handling, reliable hosted collection and recovery, then evaluate the actual operational task with analysts. Revise the paper using evidence that distinguishes historical outputs, synthetic mechanics checks and real results.

## Potential historical data sources

These are research leads, not bundled datasets or validated benchmarks. Access, licensing, timestamp semantics, labels and deployment fit must be checked before use.

| Source | Potential value | Work still required |
| --- | --- | --- |
| [Labeled Datasets for Research on Information Operations](https://zenodo.org/records/14188947) | Campaign observations and topic-matched controls described by the publisher. | Obtain permitted access, review reuse conditions, audit timestamps and adapt shared-resource identifiers without inventing URLs. |
| [FiveThirtyEight/Clemson IRA archive](https://github.com/fivethirtyeight/russian-troll-tweets) | Historical post text, identities and publication/harvest fields; an application adapter exists. | Confirm timezone and reuse conditions; obtain matched controls, episode annotations and independent milestone evidence. Account attribution does not label every post as deceptive. |

A historical Twitter corpus and a current Mastodon demonstration serve different purposes. Performance on one cannot establish performance on the other. Keep platforms, source assumptions and evaluation results explicit.

See the [current proposal](PROPOSAL.md), [demonstration guide](DEMO.md) and [usage guide](USAGE.md) for the product framing and operation.
