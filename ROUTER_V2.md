# Exploratory study 2 · Calibrating on informative agreements

24 December 2026. The original test results are known. During design we inspected calibration outcomes for several filters (witness, one column, scalar, joins, grouping and shape checks) and score combinations (separate, minimum, average). We recorded this choice before grading the new policies on the same evaluation questions. This is development evidence. A fresh panel is needed for confirmation.

## Question and inputs

Reuse all 3,130 stored calls, both models and the original split. Only the Qwen2 draft can be returned. All methods charge both calls, including invalid or empty output. The earlier guided repair uses a different prompt with labeled examples. That candidate is unavailable here. We include a rule guided by public shape checks and retain the [original guided-repair comparison](ROUTING_RESULTS.md) separately.

Fit ridge logistic regression and the genuine Prior Labs TabPFN v2 classifier on the same 136 executable, gradable fitting rows and 62 public features. Neither classifier sees a schema identifier, benchmark name, task ID, reference, raw value or audit status. Use all 99 usable calibration rows. Keep the original pooled cutoff rule on the plain classifier arms. Preserve its abstain-all fallback. TabPFN uses the official v2 classifier checkpoint, Python package 2.0.9, CPU, four estimators, seed 42, inference batches of 128 in roster order. It is distinct from the optional 3.5 adapter.

## Proposed rule

1. Require both candidates to execute and produce equal result bags. Additionally require at least one cell other than NULL, numeric zero, empty text or empty bytes. This binary witness is computed in memory. The rule can reject correct zero counts and empty answers. It cannot detect a shared nonempty error.
2. For each classifier independently, calibrate on these witnessed agreements. Select one pooled threshold requiring at least six accepted calibration examples per source and at most 10% observed disagreement per source. Maximize total matches, then minimize errors, then take the higher threshold. Whole ties stay together. Missing thresholds disable the rule.
3. Release the draft only if it passes both calibrated thresholds and the witness check. Verify the intersection on calibration under the same source constraints, otherwise withhold all. Source is used only to check calibration, never to decide a live release.

The primary comparison is this intersection against agreement. Ablations include witness alone, each gated classifier alone and both plain classifier arms. Also report execution-only, a shape-guided rule (agreement with neither count nor order contradictions), the intersection restricted to a scalar result, and two narrower diagnostics for a scalar without an explicit join and for count questions with matching COUNT expressions. These diagnostics are not substitutes for the proposed rule.

## Analysis

Seal decisions before reading evaluation grades. Reuse primary outcomes, count released ungradable references as errors and separately report the expanded audit. Report each source and overall with identical 2,338 evaluation charges per policy. Check at least 15% coverage and at most 10% risk independently on each source. The original superiority margin is 24 additional matches over agreement. Any subset of agreement can only trade coverage for risk. It cannot meet that yield margin.

Compare rankings at agreement's release count within each source, breaking score ties by task ID. Report Brier loss and AUROC on executable drafts under the same conservative labels. Compare shared gains and losses. Estimate descriptive percentile intervals using 10,000 paired database draws within source, seed 42, fixed question weights. Report undefined-risk draws. No evaluation-dependent threshold changes, new SQL calls, inference about TabPFN 3.5 or claims of independent replication.
