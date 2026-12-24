# Release study 1 · Fixed-budget selective text-to-SQL

Frozen locally on 24 December 2026 before collecting predictions for the new panel. This protocol is for the next evaluation. The [previous study](ROUTING_RESULTS.md) measured different policies on generated rows. Keep its results separate. No external registration, submission or author signature is implied.

## Research claim and comparison

**Working title** — When Does Model Agreement Help Selective Text-to-SQL? A Matched-Budget Study Across Database Families.

**Question.** With one common draft, one independent second opinion and identical evidence, does a calibrated logistic release rule improve the fraction of correctly answered questions over exact execution agreement, while maintaining useful coverage and low disagreement in both benchmarks?

The primary contribution under test is an empirical isolation of release decisions. Hold generation, candidate identity, observations and charges constant. Report which individual matches the selector gains or discards, and whether a method silently abandons an entire source. There is no claim that agreement, logistic prediction, or abstention was invented here.

| Prior work | What it already addresses | Difference to test here |
|---|---|---|
| [CHASE-SQL](https://arxiv.org/abs/2410.01943) | Diverse candidate generation and preference-based selection | Eliminate candidate choice. Only the common draft may be released. |
| [SQLConsensus](https://arxiv.org/abs/2612.05176) | Confidence from execution and structural agreement | Measure a two-generation release decision and separate errors prevented from correct answers lost. |
| [What Predicts Correctness in Text-to-SQL?](https://arxiv.org/abs/2607.06799) | Correctness prediction, self-consistency and generalization of verifiers | Fix two local models and account for abstention, coverage by source and paired yield under equal spend. |
| [Distilled test suites](https://aclanthology.org/2020.emnlp-main.29/) | Stronger semantic tests across database instances | Measure reference agreement on original dev rows. Treat generated-fixture results as a separate stress test. |

This comparison may support a negative result. If the learned policy fails the constraints, preserve that finding. Model-free example search, guided revision and TabPFN belong to separate experiments because they change information, actions or available instrumentation. A missing TabPFN run cannot establish its relative performance.

## Inputs, isolation and units

Use [Spider 1.0](https://yale-lily.github.io/spider) and the [BIRD development distribution](https://bird-bench.github.io/) dated 2024-06-27. The source manifests contain archive and database hashes. Ignore test data. Private dev questions and databases live in the ignored `data/development` directory. No raw SQL, records or prediction traces belong in a public bundle.

| Source | All | Fit | Calibrate | Evaluate | Related domains excluded | Development overlap removed |
|---|---:|---:|---:|---:|---:|---:|
| Spider | 1,034 | 58 | 57 | 500 | 275 | 144 |
| BIRD | 1,534 | 185 | 96 | 669 | 461 | 123 |
| Total | 2,568 | 243 | 153 | 1,169 | 736 | 267 |

The primary unit is one development question, paired across policies. Use the published Spider row position or BIRD question ID. Place six previously seen databases in fitting and reserve car_1 and toxicology for calibration. Exclude nine additional databases as a precaution against repeated domains. The held-out set covers ten Spider databases and four BIRD databases. All eight previously inspected pilot databases remain outside evaluation.

The split builder processes evaluation, calibration and fitting in that priority order. It removes lower-priority cases that repeat a whitespace-normalized, case-folded question or a masked SQL token pattern in a higher-priority set. The pattern screen is deliberately conservative and imperfect. It does not certify absence of semantic paraphrases or model pretraining exposure. The splitting and preflight processes can read references. The generator and release rule have no access to reference text, reference execution, template fingerprints, split flags, or evaluator decisions. Never use response outcomes to change this split.

## Protocol

1. **Inputs.** Enumerate source and database in sorted order, then use original within-database order as recorded in the split. Use only the schema of table and column names, the question and supplied evidence, with the exact `prompt` function. The manifest pins the prompt hash. Excluded and overlap cases receive no calls.
2. **Generation.** Use the two Qwen digests and JSON schema from `models.py`, temperature 0, seed 42, context 2,048 and 160 generated tokens. Draft with Qwen2 7B and independently ask Qwen3 8B with thinking disabled. Neither sees the other candidate. Record the two output hashes, latency, model identity and failures. Log any context truncation. Never regenerate after seeing an audit. Transport interruptions may resume a missing attempt only if no output was consumed. Charge both attempts even when malformed. All arms share the same pair. This costs 3,130 unique generations, of which 2,338 are evaluation generations.
3. **Observation.** Run each read-only candidate on a disposable in-memory copy of its original development database under the authorizer in `reference_check.py` and the bounded `external_eval.execute` function. The candidate and reference share the latter's 4,096-row, 40-column and approximately four-million SQLite instruction caps and eight-decimal normalization. Observe unordered duplicate-preserving signatures with `adaptive_router.observe` on a one-connection pool. This one-instance experiment omits the synthetic variation test. Raw row contents cannot enter a classifier or prompt.
4. **Fit and calibration.** Use the paired feature vector in `release_study.features`, including both observed candidate vectors and equality. Fit the fixed ridge logistic implementation on executable drafts only. The label is draft agreement with its reference. Use only fitting rows for scaling. Freeze coefficients before calibration. Use calibration rows to choose the threshold yielding the most matches subject to at least six releases and at most 10% pooled observed disagreement. Break ties by fewer errors, then larger cutoff. Never split ties. If none qualifies, withhold all. Save the model, cutoff, hashes and version information before evaluating.
5. **Release.** Agreement releases the draft only when both answers execute and have equal result bags. Learned release requires an executable draft and score at or above the frozen cutoff. The execution-only control releases every executable draft while retaining the same two-call charge. Missing first output means withholding. A missing second output cannot make the agreement test pass. Seal all decisions and their hashes before opening held-out reference results.
6. **Grade.** For reference queries with an outer ORDER BY, require the same row order. Otherwise compare bags. Preserve duplicates, NULLs and column positions. Do not repair column order. Audit every release against the same reference. If a reference fails the scoring limits, retain the item and classify it as ungradable. Report lower and upper yield bounds with all ungradable releases counted as failures or successes, respectively. For the risk decision use the conservative failure assignment. Keep official evaluator scores and any blinded adjudication separate. This local metric is not a leaderboard score.
7. **Diagnostics.** Record coverage, wrong releases, matches per question, withheld count, conditional disagreement and calls per method, benchmark and schema. Include paired transitions, actual CPU and wall time, prompt and output token counts when available and memory. At each method's release count, compare to random withholding of executable drafts using 10,000 permutations with seed 42, stratified by source. Compare learned scores at agreement's release count by ranking executable drafts within source, breaking score ties by task ID. Label that matched-coverage analysis secondary.

## Resource limits and missing labels

The broad reference check completed on 1,034 Spider and 1,529 BIRD cases. Two BIRD queries exceeded 100,000 rows and three exceeded the instruction budget. The tighter scoring preflight identified 10 Spider and 33 BIRD evaluation references outside its bounds. These are scoring limitations. Preserve all 1,169 question IDs. For each limited release include a separate ungradable flag, show both bounds and use the lower bound for the decision rule. The difference between bounds can exceed the target margin. No method receives a label-availability feature. Call a result inconclusive if relaxing the ungradable assignment could change the decision.

The fitting and calibration rosters also contain 20 and three BIRD references respectively that fail under scoring limits. Keep the same nominal calls. Omit their labels before fitting and thresholding, retaining at most 223 fitting and 150 calibration labels. See [broad preflight](results/release_study/references.json) and [scoring preflight](results/release_study/scoring.json). These checks used public reference queries only before freezing. They measure no candidate performance.

## Decision rule and precision

The primary contrast is the pooled paired difference in yield, learned minus agreement. Require an improvement of at least two percentage points and at least 15% coverage with at most 10% observed disagreement on **each** source for learned release. These are research targets, not validated service requirements. The margin asks for at least two additional correct answers per 100 requests. The coverage floor protects against the prior 0/48 BIRD release result. The risk ceiling permits at most one disagreement per ten answers. A zero-release group has undefined risk and fails. If both methods fail, report neither as feasible. If only one meets risk and coverage, report feasibility separately from the yield contrast.

For 1,169 evaluation questions, passing the yield margin takes at least 24 net matches. Minimum coverage requires at least 75 Spider and 101 BIRD releases. For illustration, a paired discordance fraction of 0.20 would give an independent-question standard error near 1.31 points at a small effect. A nominal two-sided 95% half-width is then about 2.56 points even before cluster dependence. This sample cannot reliably detect every two-point improvement.

Resample whole databases within each source in 10,000 paired bootstrap replicates with seed 42, keeping the original source weights. Report 2.5th and 97.5th percentiles, a one-sided 5th percentile for yield gain and one-sided 95th percentiles for risk. Treat zero-release bootstrap draws as undefined and report their frequency. Report leave-one-database-out extrema and repeat aggregation by masked query pattern. With only four BIRD databases these intervals are descriptive. No population-wide reliability certification or broad superiority claim follows from this study.

## Verification

Use the project environment with Python 3.11+, SQLite 3.37+ and NumPy. The local lock records versions. `python release_study.py check` verifies published fingerprints, split membership and counts without private files. `python release_study.py verify-data` additionally checks local database hashes and independently rebuilds the partition. The private archives can be imported with `python benchmark_intake.py spider --archive "$HOME\Downloads\spider_data.zip" --private` and `python benchmark_intake.py bird --archive "$HOME\Downloads\dev.zip" --private`.

The separate `reference_check.py` preflight permits 100,000 rows and approximately 200 million SQLite instructions to diagnose source issues. Passing it does not imply passing the tighter scoring limits. No model SQL is run in preflight. A later change in policy, data or scorer requires a new lock and a separately identified experiment.
