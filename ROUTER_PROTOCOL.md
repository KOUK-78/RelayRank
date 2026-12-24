# Four-action SQL routing study, version 1

This is a local exploratory experiment, dated 23 December 2026. The prior 192-question pilot motivated the design. Freeze the policy and thresholds before inspecting any new panel outcomes. No claim of priority, external preregistration or official execution accuracy is made.

## Two separate tests

The original study uses 24 starts from six synthetic schema families. The pairwise classifiers share the existing three revision options, gate, per-start limit of two SQL calls, starting models and prompts. Use the strict 48-database audit. Compare to fixed policies including a Qwen3 revision supplied with a failed example. Retain missing instruments as unavailable. Count each matched task and source once.

The new study uses public development questions with generated SQLite data and hand-built schema cards as described in EXTERNAL_PROTOCOL.md. From the remaining complete records in the same eight schemas, take the first 12 per database ordered by SHA-256 of rr-transfer-panel2| followed by the task ID. Freeze the 96 questions separately from the 192 earlier questions. There are no repeated task IDs. Wording, schemas and abstract intents may recur. The schemas were visible during study design. Only the router's training is schema-disjoint.

## Counterfactual collection

For each task, record a Qwen2 draft, a Qwen2 revision prompted with that draft, and an independent Qwen3 answer. Keep temperature, seed, prompt schema, decoding limits, server, model identities and SQL format fixed. Reuse the first and third outputs on the old panel. Collect 480 new generations in total. These are alternative branches for offline evaluation. The router receives neither second candidate until it buys one. The other stays hidden. A two-call ceiling covers SQL generations only. It excludes training, probes and router inference. Record actual usage separately.

## Decision and grading

- For each of eight folds, exclude the target database from the old panel before deriving labels. Fit on at most 168 old questions. No fresh question is used for fitting, scaling, threshold selection or in-context training. Use the public probes 0 through 3. Compute training labels by matching all 24 audit draws 1001 through 1024. Evaluation uses these same seed numbers on the held-out schema, never for decisions.
- Fixed baselines are draft, always revise, always switch, execution fallback and two-model agreement. Under an exact two-call comparison, logistic regression and optional TabPFN each choose revise or switch from the same pre-call features and release only if the chosen candidate executes. Compare a risk-filtered two-call variant and the adaptive policy separately.
- The adaptive policy estimates the value of trust, revision and switching. It can stop early or abstain. After paying for one alternative it assesses the observed candidate using its execution pattern and agreement with the first draft. Choose a release threshold from nested out-of-schema predictions on training families only. Maximize matching releases at an exploratory 10% empirical mismatch ceiling, with at least six releases. If no threshold qualifies, withhold. The threshold offers no population guarantee.
- Freeze the methods and store all held-out choices before comparing them to fresh references. For each task report match, mismatch or withheld and SQL-call cost. Keep ordering, bag semantics and failure conventions from the earlier pilot. Retain all outcomes including ties and failed generations. Report undefined risk for zero releases. Primary improvement requires more matches than agreement and at most 10% observed disagreement among releases on the pooled new panel. Also report separate benchmark and family results. Do not tune on the new results.
