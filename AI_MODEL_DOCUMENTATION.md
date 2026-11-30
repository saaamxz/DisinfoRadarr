# DisinfoRadar methodology and evidence status

## Implemented coordination baseline

The detector considers observations available by the cutoff and created in the preceding 900 seconds. Pairs from different accounts qualify when actions are within 120 seconds and share a canonical URL or have text similarity at least 0.85. Text similarity alone requires at least 30 normalized characters. Hashtag overlap alone is insufficient. Groups require at least three distinct accounts.

The experimental index is:

`C = 0.5 * min((accounts - 1)/4, 1) + 0.3 * account_edge_density + 0.2 * min(active_minute_buckets/3, 1)`

It is independent of F/B/S. Edges retain post/account identifiers, time deltas, similarity and URLs. The parameters/index are uncalibrated; benign coordination can score highly, as the synthetic walkthrough illustrates. Snapshot analysis is bounded to the latest 400 visible observations and reports truncation.

Candidate identity scheme `post-component-v1` hashes the account set and member-post set using an unambiguous serialization. Two disconnected components involving the same accounts therefore have different IDs. Membership changes can create new saved candidates; these IDs are not persistent identities for real-world campaigns. Historical saved candidates and immutable briefs are retained. The evaluation runner's declared lineage policy handles evolving groups separately.

## Fusion and model availability

The active `paper-baseline-v1` matches the supplied CSV and paper:

`T = 0.30F + 0.30B + 0.25C + 0.15S`

Inputs are normalized to [0,1]; boundaries are 0.35, 0.55 and 0.75. These are provisional expert settings, not calibrated severity or deception probabilities. The proposal's other settings are historical.

A complete composite requires all four signals. Missing scores stay null; weights are not renormalized. Coordination candidates can exist while the overall assessment is insufficient. Campaign component aggregation averages unique normalized texts within accounts, then across accounts; absent account coverage makes a component unavailable.

Optional adapters:

- News: `hamzab/roberta-fake-news-classification`, using `<title>...<content>...<end>` and explicit P(FAKE) extraction.
- Emotion: `SamLowe/roberta-base-go_emotions`; scalar context is the maximum over anger, fear, disgust, annoyance, disapproval and nervousness. This mapping has not been validated as harm.
- Both are opt-in English pilot models, unvalidated on short Mastodon posts. Inference stores model revisions and label mappings.
- No validated live-platform account model is supplied. Mastodon bot flags remain self-declared metadata. Instagram predictions are not transferred to Mastodon.

The dashboard exposes setup status and an inference enable/disable preference. Status checks do not import model weights or trigger downloads. Resetting failed models permits a deliberate retry; unknown emotion labels fail rather than producing a zero score. Identical text can reuse a bounded 256-entry inference cache, but each stored assessment retains its own observation/account target, input hash and assessment time. Re-scoring stored observations runs as a background job and replaces their current predictions without changing raw records or previously saved briefs. This verifies an execution path, not scientific model validity.

Primary references: [news checkpoint](https://huggingface.co/hamzab/roberta-fake-news-classification), [emotion checkpoint](https://huggingface.co/SamLowe/roberta-base-go_emotions).

Both pinned checkpoints have completed the normal `score_post` F/S path on the same two generated English inputs in one CPU process. The combined operational check took 92.5 seconds and peaked at approximately 1,054 MiB resident memory. The successful combined check supersedes an earlier emotion attempt stopped at a memory safety floor. These unlabeled inputs verify loading, inference, mappings and provenance, not factual correctness, accuracy or deployment-domain transfer. Full component dataset reruns remain pending; see [the smoke-test record](submission/LOCAL_MODEL_SMOKE.json).

## Historical notebook results

The preserved notebook's saved matrix is `[[3708,74],[90,4245]]`, with FAKE=0 and TRUE=1. Arithmetic on those saved outputs gives:

| Measure | Value |
| --- | --- |
| Samples | 8,117 |
| Accuracy | 97.98% |
| TRUE-class F1 | 98.10% |
| FAKE-class precision | 97.63% |
| FAKE-class recall | 98.04% |
| FAKE-class F1 | 97.84% |

These are reported-only results, not a fresh model evaluation. `scripts/audit_pilot.py` extracts the actual matrix, source cell, notebook hash, exceptions, and integration issues without executing notebook code or supplying a missing matrix.

Other saved pilots report emotion micro F1 0.4872/macro F1 0.3922 on 21,123 raw annotation rows, and Instagram accuracy/F1 0.9910 on 1,000 profiles. Raw emotion rows can repeat comment annotations; thresholds were selected on subsets of the eventual test. The replacement runner uses the official simplified validation/test partitions instead. [Official GoEmotions format](https://raw.githubusercontent.com/google-research/google-research/master/goemotions/README.md)

Instagram has 12 columns including its target, hence 11 predictors. Its metrics do not establish Twitter/Mastodon automation detection. The original notebook's combined news/Instagram/Reddit examples are unrelated and use incorrect fake probability extraction; those scores are not valid end-to-end results.

## Claims still requiring evidence

- The notebook does not establish the paper's 50,000-tweet Cresci result.
- Campaign ground truth, genuine controls, held-out ablations, calibrated severity, and warning lead time remain unmeasured.
- The 240-row scenario CSV has 16 distinct texts; supplied lead-time values are not measured warning results.
- Arabic news/emotion checkpoints and their held-out evaluation are not implemented. Optional AI evidence analysis can produce Arabic prose and printable reports; Arabic capability has not been independently evaluated.
- Autonomous multi-agent investigation and external corroboration are not implemented.
- Pretrained training-corpus overlap and domain transfer remain unaudited.

## Evidence briefs and investigation baseline

`bounded-evidence-v1` is deterministic evidence assembly, not an autonomous LLM system. It retrieves a candidate at an explicit cutoff, audits all captured member records and retained relationships, collects signal availability, attaches conditional benign explanations, and validates citation references. It freezes the candidate snapshot and configuration plus hashes for each member record. Later arrivals and human reviews cannot alter the stored brief. Excerpts are bounded to 500 characters and treated as untrusted source text.

Relationship evidence is bounded to 200 edges; the brief discloses when the detector's total exceeds this retained set. The cutoff audit covers all member posts and retained relationships, and does not certify omitted edges or the truth of claims contained in a post. The execution trace records processing stages, not a language model reasoning transcript.

## Optional AI evidence analysis

`gemini-evidence-v1` and `openai-evidence-v1` extend a saved deterministic brief through an explicit user action in release 0.6.0. Each sends at most 40 captured post excerpts of at most 500 characters and 60 relationships whose endpoints are in that subset. Account IDs are replaced with request-local aliases. The request discloses omitted evidence, treats captured text as untrusted content, and includes no retrieval tools. Text excerpts and shared links may still contain identifying information; aliases do not establish anonymity.

The selected provider is either [Gemini generateContent](https://ai.google.dev/api/generate-content), with [JSON-schema output](https://ai.google.dev/gemini-api/docs/structured-output), or the [OpenAI Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create), with `store: false` and [strict JSON-schema output](https://developers.openai.com/api/docs/guides/structured-outputs). Configurable defaults are `gemini-3-flash-preview` and `gpt-5-mini`; the Gemini model is a preview with changeable availability. Gemini's compact transport schema retains structural constraints and citation enums while leaving field-length/count bounds to independent Pydantic validation. Gemini 3 requests use low thinking and a 180-second request timeout; hidden reasoning is not stored. Independent validation enforces every output bound and requires every citation to resolve within the transmitted context. Refusals, incomplete responses, invalid citations, malformed output, access errors and provider failures prevent persistence of a result.

The result separates observations and hypotheses, requires uncertainty, alternatives and recommended checks, and keeps truth, automation and intent assessments explicitly unestablished from captured evidence. Reference validation is not semantic verification: a human must decide whether each source supports the associated claim. No detector score or missing account signal is filled by the language model.

An accepted result becomes a separate immutable brief. It records its original brief ID, model, response ID where available, language, token usage, context bounds and input/output hashes. The original brief and its reviews remain intact. Report prose can be English or Arabic; Arabic printable reports use right-to-left layout. Operational stages and validation outcomes are recorded without requesting or retaining hidden model reasoning.

Dashboard credentials stay in process memory, isolated by provider. **Clear session key** clears only the selected provider's key, falling back to that provider's environment key if configured. The launcher and CLI load project `.env` at startup without overriding existing shell variables. Gemini accepts `GEMINI_API_KEY` or `GOOGLE_API_KEY`; OpenAI accepts `OPENAI_API_KEY`. Credentials are excluded from settings responses, SQLite preferences, evidence exports and job results. Non-secret provider/model/language and local-inference preferences persist. Background job status is session-only; completed briefs and review histories are durable.

Controlled HTTP fixtures exercise both providers, citation/error handling and credential isolation. Authenticated `gemini-3-flash-preview` generation also completed through the normal API/background workflow on six synthetic posts and nine relationships: English in 6.6 seconds and Arabic in 10.1 seconds. Independent schema/citation validation passed for both; separate immutable AI briefs were saved and the original deterministic brief stayed unchanged. [CLOUD_AI_SMOKE.json](submission/CLOUD_AI_SMOKE.json) records these operational checks and preceding availability/timeout attempts. OpenAI remains verified by controlled fixtures only. Neither authenticated generation nor schema validation establishes semantic citation support, independently assessed Arabic quality, unsupported-claim rate or analyst usefulness. Those evaluations and a measured comparison against the deterministic baseline remain pending, as does external corroboration.

## Campaign evaluation protocol

`campaign-replay-v1` evaluates **coordination review candidates**, with intent kept separate. A labeled organized benign episode is a coordination positive; independently acting readers sharing popular news are an organic control. Scripted roles in the bundled synthetic fixture do not establish real harmfulness.

The runner uses UTC-aware publication and observation times. Real benchmarks require explicit monitoring start/end times so quiet periods count toward exposure and budget resets. Only scheduled polls at/before the endpoint are evaluated. Synthetic cases may infer the first-to-last observation span, rounded to the next scheduled poll, with that limitation printed. Warm-up observations can support the first poll only under the ordinary cutoff/window rule. More than 2,000 ticks causes failure, not a partial report.

The same 900-second window, 120-second pair interval and 400-post cap apply as in the application. No labels enter detection, candidate ranking, lineage or budget admission. Causal lineage links a candidate to an active track by account-set Jaccard overlap (default 0.5), requires retention of at least half the initial anchor accounts, chooses the strongest overlap deterministically, and expires tracks after one analysis window without a qualifying candidate. This limits unlimited account drift. Merges, splits and recurrent activity require further empirical validation.

Candidates crossing the frozen coordination threshold consume a per-UTC-day alert budget in score order at each tick. Suppressed tracks may emit later only when budget is available; their emission time is the actual later tick. The first emitted component is immutable. Matching uses labeled posts in that component, at least three distinct labeled accounts, and default account purity 0.6. It does not require coverage of future campaign membership or prefer harmful labels. Episode membership is exclusive; conflicting and missing identities are rejected.

Each positive episode receives at most one true-positive credit by the common monitoring-horizon deadline. A milestone is a reference point, not a separate deadline. Additional qualifying alerts for an already detected episode are duplicates. Organic matches and unmatched alerts in an exhaustively annotated corpus are false alerts; unmatched alerts under partial annotation are unreviewed. Precision and false-alert rates are suppressed for partial annotation; recall concerns labeled episodes rather than the unknown population. Later strengthening of a linked component does not retroactively change its first-emission match.

- Coordination recall = unique detected coordinated episodes / all labeled coordinated episodes, including misses with inadequate captured support.
- Actionable coordination precision = unique detected coordinated episodes / all emitted alerts, including duplicates.
- Intent workload counts benign, harmful, unknown and unmatched alerts separately; it is not harmfulness classification accuracy.
- Lead time = independently declared milestone time − first emitted matching alert time. Negative values are late alerts. Misses have null lead time.
- Early recall at horizon h = positive episodes alerted at least h seconds before their milestone / all positive episodes with declared milestones. Misses stay in the denominator.
- Detected-only median lead time is accompanied by its sample count, total milestone count and misses. Zero denominators yield null.

Reports retain input, manifest, policy and implementation hashes, annotation protocol, synthetic status, capture bounds, missing observation timestamps, budget suppressions, truncated ticks and full emitted components. The fixture report validates arithmetic and causal accounting only. A real corpus with independent annotations, controls, development/test separation, calibrated policy and sensitivity analysis is still required before revising research claims.

## Temporal and source limits

Replay uses supplied observation time, otherwise an explicit creation-time availability assumption. Account snapshots are not reconstructed historically. Cutoff inspection is a pure calculation; saved review history covers all assessed times and is shown separately.

The historical adapter in `disinforadar.datasets` converts local original CSVs from the [FiveThirtyEight/Clemson IRA archive](https://github.com/fivethirtyeight/russian-troll-tweets). The source documents publication and harvest fields but does not establish their timezone. Conversion therefore requires an explicit IANA `--source-timezone`, records it as a caller assumption, and rejects nonexistent local times and, by default, ambiguous DST times. Actual collection time becomes observation availability; it is never replaced with publication time. An explicit earlier/later ambiguity policy is recorded if chosen.

Original tweet IDs remain strings. By default, account identities use the source's documented reconstructed `alt_external_id` because original `external_author_id` fields may be rounded; both original fields and the chosen identity policy remain in provenance. Links used as evidence must actually occur in text; archive redirect fields remain metadata. Only the reviewed English-name mapping becomes `en`; other language names remain raw provenance with an unavailable normalized language. Original-row, full local-input and output hashes support traceability. Invalid/duplicate rows are counted, and output is bounded and atomically created without replacing existing files.

The adapter creates historical observations only. Archive membership and account attribution do not become deception, automation or campaign labels. Matched organic controls, independent episode annotations, confirmed timezone semantics, development/test separation and milestone evidence are still required. Adapter unit tests use synthetic fixtures and yield no research performance claims.

Mastodon polling reads one public hashtag feed, records capture times, limits pagination, and advances checkpoints after storage. Private statuses/native boosts are excluded; no arbitrary fetch URL or automatic link following is allowed. Coverage is partial, and polling does not deliver deletions. Monitoring is owned by the local server, with persisted enable/interval preferences and source cooldowns. Closing the browser does not stop enabled collection; pausing or archiving does. The server must remain running. Public deployment still needs authentication, retention/deletion handling, hosted collector operations/recovery, and evaluated target-platform models.

Local recovery uses a validated SQLite backup, including committed WAL state. The backup contains observations, frozen briefs, append-only reviews and non-secret preferences; it excludes session/environment API keys. Restore creates a separate new database and pauses enabled monitors in that copy while preserving their intervals and checkpoints. This local recovery mechanism does not supply continuously hosted operations or deletion handling.
