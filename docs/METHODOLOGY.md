# Methodology and evidence boundaries

DisinfoRadar is a local research prototype for investigating coordinated public sharing. It preserves observations, highlights review candidates and creates cited reports. A candidate or high score does not establish deception, automation or harmful intent.

See the [usage guide](USAGE.md) for operation, [research status](RESEARCH_STATUS.md) for remaining work and [historical research assets](../research/README.md) for the supplied notebook, data and drafts.

## Coordination baseline

The detector considers observations available by the selected cutoff and created in the preceding **900 seconds**. Posts from different accounts qualify as a related pair when they occur within **120 seconds** and either share a canonical URL or have normalized-text similarity of at least **0.85**. Text similarity alone requires at least 30 normalized characters. Hashtag overlap alone is insufficient. Connected groups require at least **three distinct accounts**.

The experimental coordination index is:

```text
C = 0.5 × min((accounts − 1) / 4, 1)
  + 0.3 × account_edge_density
  + 0.2 × min(active_minute_buckets / 3, 1)
```

The index is independent of the optional content, account and emotion signals. Relationships retain post/account identifiers, time deltas, similarity and shared URLs. Snapshot analysis uses at most the latest 400 visible observations and discloses truncation. Parameters and the index are uncalibrated; legitimate coordination can score highly.

Candidate IDs hash both the account set and member-post set (`post-component-v1`). Disconnected components involving the same accounts receive different IDs. Membership changes can produce new candidates; these IDs are not persistent real-world campaign identities. Saved candidates and immutable reports remain available.

## Signal fusion and optional models

The `paper-baseline-v1` scenario configuration uses:

```text
T = 0.30F + 0.30B + 0.25C + 0.15S
```

Inputs are normalized to [0,1], with boundaries at 0.35, 0.55 and 0.75. These are provisional settings from the supplied paper/scenario data, not calibrated severity or deception probabilities. A complete composite requires all four signals. Missing values remain null; weights are not renormalized. A coordination candidate can therefore exist while the composite is unavailable.

For campaign-level content/emotion aggregation, unique normalized texts are averaged within each account and then across accounts. Missing account coverage makes the component unavailable.

| Signal | Implementation and limit |
| --- | --- |
| F — news classification | Optional English [RoBERTa checkpoint](https://huggingface.co/hamzab/roberta-fake-news-classification), with the checkpoint's input format and explicit FAKE-label probability extraction. |
| B — account assessment | No validated live-platform account model is supplied. Self-declared Mastodon bot flags remain metadata. The historical Instagram pilot is not transferred to Mastodon. |
| C — coordination | The temporal, URL and text baseline described above. |
| S — emotion context | Optional English [GoEmotions checkpoint](https://huggingface.co/SamLowe/roberta-base-go_emotions). The scalar is the maximum over anger, fear, disgust, annoyance, disapproval and nervousness; this mapping is not validated as harm. |

The English adapters are opt-in and disabled by default. They are unvalidated on short Mastodon posts. Each assessment records model revisions, label mappings, input hash and assessment time. Re-scoring updates current predictions without rewriting raw observations or saved reports. Operational checks have exercised both checkpoints; a full labeled component rerun and training-overlap audit remain pending. Successful inference establishes execution, not model validity or domain transfer.

## Historical component results

The [preserved notebook](../research/DisinfoRadar_Pilot_Experiment_01.ipynb) contains saved outputs. Its news confusion matrix is `[[3708,74],[90,4245]]`, with FAKE=0 and TRUE=1. Arithmetic on those outputs gives:

| Measure | Value |
| --- | --- |
| Samples | 8,117 |
| Accuracy | 97.98% |
| TRUE-class F1 | 98.10% |
| FAKE-class precision | 97.63% |
| FAKE-class recall | 98.04% |
| FAKE-class F1 | 97.84% |

These are historical reported outputs, not a fresh evaluation. In particular, 98.10% is the TRUE-class F1, rather than the FAKE-class F1.

Other saved pilots report emotion micro F1 0.4872 and macro F1 0.3922 on 21,123 raw annotation rows, and Instagram accuracy/F1 0.9910 on 1,000 profiles. Raw emotion rows can repeat comment annotations, and thresholds were selected using subsets of the eventual test data. The [official GoEmotions format](https://github.com/google-research/google-research/tree/master/goemotions) distinguishes these raw annotations from its simplified splits. A clean evaluation must separate validation and test comments.

The Instagram data has 11 predictors and one target. Those metrics do not establish Mastodon or Twitter automation detection. The notebook's combined news/Instagram/Reddit examples use unrelated inputs and incorrect fake-probability extraction; their combined scores are not valid end-to-end results.

The [scenario CSV](../research/cognitive_defense_complete_dataset.csv) has 240 rows but only 16 distinct texts. Its scores and lead-time values are illustrative inputs, not measured warning results. The notebook also does not establish the paper draft's claimed 50,000-tweet Cresci result.

## Frozen evidence reports

`bounded-evidence-v1` assembles evidence deterministically. It retrieves a candidate at an explicit cutoff, audits captured member records and retained relationships, collects signal availability, attaches conditional benign explanations and validates citation references. It freezes the candidate snapshot, configuration and member-record hashes.

Saved reports are immutable. Later arrivals can produce a different snapshot and report; human reviews are separate append-only records. Source excerpts are bounded to 500 characters and treated as untrusted text. Relationship evidence is bounded to 200 edges, with omissions disclosed. The audit covers captured member posts and retained relationships; it does not certify omitted evidence or the truth of source claims. Its execution trace records processing stages, not hidden model reasoning.

## Optional AI analysis

An explicit user action can create a separate `gemini-evidence-v1` or `openai-evidence-v1` report from a frozen baseline. Requests contain at most 40 captured post excerpts of 500 characters each and 60 relationships whose endpoints are in that subset. Account IDs use request-local aliases. Omitted evidence is disclosed. Excerpts and links may still contain identifying information; aliases do not establish anonymity.

The integrations use [Gemini generateContent](https://ai.google.dev/api/generate-content) or the [OpenAI Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create), structured output and independent validation. No retrieval tools are enabled. Output must satisfy field bounds and cite only transmitted evidence. Refusals, incomplete responses, invalid citations, malformed output and provider errors prevent result persistence.

The report separates observations from hypotheses and requires uncertainty, alternatives and recommended checks. Truth, automation and intent remain unestablished from captured evidence. Citation validation checks that a reference exists, not that it semantically supports a claim. A human must make that judgment. AI does not fill missing detector signals or modify scores.

Accepted output records its baseline report ID, provider/model, language, context bounds, token usage where available and input/output hashes. The baseline and its reviews remain intact. English and Arabic prose are supported; Arabic printable reports use right-to-left layout. Authenticated Gemini English/Arabic workflows have completed on synthetic evidence; OpenAI has controlled-fixture coverage only. These operational checks do not establish semantic accuracy, independently assessed Arabic quality or analyst usefulness. Provider/model access can change.

Dashboard API keys remain in provider-specific process memory, or are loaded from startup environment configuration. They are excluded from SQLite preferences, settings responses, evidence exports and job results. Provider/model/language preferences persist. Restarting clears session keys and background-job status; completed reports and reviews are durable.

## Campaign evaluation protocol

The chronological evaluator measures **coordination review candidates**, with intent kept separate. Organized benign episodes count as coordination positives; independent readers sharing popular news are organic controls. Synthetic roles establish no real-world harmfulness.

Real evaluation requires timezone-aware monitoring start/end times, including quiet periods. Only scheduled polls at or before the endpoint are evaluated. Publication and observation times remain distinct. The normal window, pair interval and observation cap apply; labels do not enter detection, ranking, lineage or alert admission.

Online lineage links candidates by account-set Jaccard overlap (default 0.5), retains at least half the initial anchor accounts and expires inactive tracks after one analysis window. Candidates crossing the frozen threshold consume a per-UTC-day alert budget. Deferred alerts retain their actual later emission time. Matching uses the first emitted component, at least three labeled accounts and a default account-purity threshold of 0.6. Future campaign membership cannot retroactively improve that match. These lineage and policy settings require empirical validation.

| Measure | Definition |
| --- | --- |
| Coordination recall | Unique detected coordinated episodes / all labeled coordinated episodes, including misses with inadequate captured support. |
| Actionable precision | Unique detected coordinated episodes / all emitted alerts, including duplicates. |
| Intent workload | Benign, harmful, unknown and unmatched alerts counted separately; not harmfulness-classification accuracy. |
| Lead time | Independently declared milestone time minus first matching alert time. Negative means late; misses remain null. |
| Early recall at horizon h | Episodes alerted at least h seconds before their milestone / all positive episodes with declared milestones, including misses. |

Each episode receives at most one true-positive credit by the monitoring horizon's end. Additional alerts for that episode are duplicates. Under exhaustive annotation, organic matches and unmatched alerts are false alerts. Under partial annotation, unmatched alerts remain unreviewed and precision/false-alert rates are suppressed. Detected-only median lead time must be accompanied by its sample count, total milestone count and misses.

Synthetic cases check causal accounting and arithmetic only. A real independently annotated corpus, legitimate controls, campaign/time-separated partitions, policy calibration and ablations are required before claiming campaign performance.

## Temporal and source limits

Replay uses observation time where supplied; otherwise it discloses a publication-time availability assumption. Historical account snapshots are not reconstructed. Inspecting an earlier cutoff changes the analytical view, not ongoing collection.

The historical [FiveThirtyEight/Clemson archive](https://github.com/fivethirtyeight/russian-troll-tweets) adapter preserves original tweet IDs, publication and harvest times, original-row hashes and source identity provenance. Conversion requires an explicit source-timezone assumption because the archive documentation does not establish one. Nonexistent local times are rejected; ambiguous times require a recorded policy. Reconstructed `alt_external_id` is the default account identity because original author-ID fields may be rounded. Only URLs actually in text become link evidence. Archive membership is not a deception, automation or episode label; matched controls and independent annotations remain necessary.

Mastodon polling samples one public hashtag feed, records capture times, bounds pagination and advances checkpoints after storage. Private statuses and native boosts are excluded. Coverage is partial; polling does not deliver deletion events. Enabled monitoring runs while the local server is running and can resume after restart. Pausing or archiving stops automatic capture.

Workspace backup preserves observations, frozen reports, reviews and non-secret preferences. Recovery creates a new database and pauses restored monitors. Public deployment still requires authentication, retention/deletion handling and reliable hosted collection/recovery. Autonomous investigation teams, external corroboration, Arabic local signal models and measured real-world warning performance remain future work.
