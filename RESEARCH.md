# Which SQL mistakes are worth a second model call?

## What this pilot says

A syntactically valid query can still be wrong. We recorded both starting models on 12 synthetic tasks spanning six schemas. For each draft, both models received the same revision prompt. The follow-up sent Qwen3 a failing public example for each of the 21 drafts that failed a public check. This gave us 72 initial generations and 21 diagnostic generations. The original six-case college lesson is separate.

**Best observed count in the follow-up.** With counterexample feedback and extra checks, 4 of 24 cases passed the independent tests, 0 incorrect answers were released on this test set, and 20 cases were withheld. The plain Qwen3 revision rule with the same checks and call count verified 2. Both rules would spend 45 model calls across the cases. That number describes replayed policy cost. Actual data collection used more generations.

The four accepted answers provide a small denominator. Zero observed errors does not establish a low real-world risk. The count-based learned router has no demonstrated advantage here. A fixed target with diagnostic feedback is the recommended demo. All experiments are exploratory.

## Why paired information might matter

The supplied ranking study by Goran Oreški uses pairwise comparisons and weighted votes. A pairwise winner does not say how bad either action is. In RelayRank an incorrect accepted query can cost more than withholding an answer. The extension below uses the full outcome pair to decide whether to collect additional training evidence.

**Decision state.** The context x contains the first model and public failure category, either an invalid result or mismatched IDs. The catalog is synthetic and restricted to read-only exercises. Grouped training excludes all questions and both starting models from the evaluated schema family. The independent audit is unavailable to the serving decision.

Let R be same-model repair, S a switch, and A immediate abstention. Record outcomes V for passing the public and independent tests, A for withholding, and W for an incorrect accepted query. Each matched observation z belongs to a 3 × 3 table. If one arm is missing, the joint table skips that observation. No tie is inferred. A complete pair with two abstentions is actual evidence.

Use a Dirichlet posterior with cell mass mᵢⱼ = nᵢⱼ + 1/9. The total prior weight is one observation. Let M be total posterior mass. Give V a reward of 1, A a reward of 0, and W a reward of −h. The prototype defaults to h = 2. The cost of an attempted action is the chosen price λ times its anticipated seconds t. Time cost defaults to zero because the logs group generations by model. For R and S compute

```text
U(a) = Σ_z (m_z / M) × reward(z_a) − λ t_a
U(A) = 0
V(m) = max over feasible actions of U(a)
```

The cautious variant may stop after the first failure. The joint variant must revise when feasible. A one-call cap overrides both. Failed drafts never become accepted answers. The remaining seconds enforce feasibility when estimated durations are supplied. The CLI checks the actual deadline separately.

### What additional evidence is worth buying?

Suppose we can pay to observe one additional matched pair in the same context. Within this count model, enumerate nine possible outcomes exactly. If e_z adds one observation to cell z, the one-step value is

```text
I(m) = Σ_z (m_z / M) × V(m + e_z) − V(m)
priority = expected future uses × I(m) / expected paired-audit seconds
```

The calculation holds costs and the feasible action set fixed. The current optimal action remains available after observation. Following that same action would preserve its expected posterior value by averaging over the predictive distribution. Reoptimizing can only improve that value. Consequently I is nonnegative. It is zero when one current maximizing action remains optimal for every outcome with positive probability.

The immediate action scores depend only on marginal outcome rates. A direct per-action predictor with the same smoothing can match them. The research question arises in how much the choice might change after a paired observation. The dependence between repair and switch can affect that quantity.

### A worked mathematical check

Use a unit penalty for a wrong release, zero time cost and three units of current mass. Consider two illustrative posterior tables, each with unit mass on the three listed cells and zero elsewhere. These are transparent limiting examples for the decision function. The pilot uses the positive prior above.

| Table | Three equally likely paired outcomes | Current utilities for R, S, A | One more pair is worth |
|---|---|---|---|
| Aligned | (V,V), (A,A), (W,W) | 0, 0, 0 | 1/12 |
| Different | (V,A), (A,V), (W,W) | 0, 0, 0 | 1/6 |

Each action has the same marginal outcome probabilities in both tables. On the aligned table, only a new (V,V) creates an action worth 1/4. Its probability is 1/3. On the other table, either (V,A) or (A,V) creates an action worth 1/4. The combined probability is 2/3. This gives a testable reason to record matched outcomes. The example establishes a difference under the model. It does not establish publication novelty or a routing gain.

## How to read the two evaluations

**Original protocol.** Each query must return exactly one integer column and the expected ordered IDs on four public fixtures. A passing query is evaluated on 48 deterministic generated databases with keys 1000 through 1047. A query failing any of those is an incorrect acceptance. Each schema family is held out once. The results of study.py include all 24 starts. Grouped folds share training data. A model call count excludes verifier computation.

**Follow-up protocol.** After investigating original failures, we added an optional final gate with keys 2000 through 2007 and a new audit with keys 3000 through 3047. Graph data now includes dangling edges pointing to unregistered cities. The verification gate can withhold a result and cannot trigger an extra model call. Both prompt variants share the same frozen draft and target. The diagnostic version adds one public counterexample plus alias and ordering instructions, so a separate ablation is needed to isolate the example alone. No independent audit record is sent in a prompt.

Use ablation.py for all follow-up comparisons. The different graph distribution explains why an earlier graph answer can pass one protocol and fail the other. We inspected the original pilot before adding this protocol, which makes the follow-up exploratory. Distinct seeds do not create independent schemas. The reference SQL and Python oracles agree on each checked fixture. Finite tests do not prove equivalence for arbitrary databases.

**Audit acquisition.** The initial study simulates buying up to four matched training pairs per held-out fold using 20 shuffle seeds. Compare uniform, least-observed context and information value. The last strategy uses training-context frequency as a proxy for future use and a common unit price. It never inspects the label of an unpurchased pair. Pilot verification counts were identical across these acquisition strategies. Seeds change selection order, not the number of independent domains.

## Proposed publication study

1. Freeze the code, task generator and hypothesis before the next test collection. Set aside entirely new schema families. Keep the existing six as development data. Choose the number of new families from a power analysis using a meaningful effect size and estimated paired variation. Avoid claiming adequate power from this pilot.
2. Predefine a wrong-release penalty and latency cost with a target use case. Report sensitivity to each. Primary outcome is mean held-out reward including time and amortized acquisition cost per request, macro-averaged over families. Compare risk at matched coverage and report abstentions. When no result is accepted, selective risk is undefined.
3. Compare a fixed Qwen3 target, direct pointwise utility, pairwise success votes, joint counts and a model with matched marginal rates but randomized pairings. Compare the same model under uniform, least-observed and information-based acquisition. Separately cross counterexample present/absent with prompt hints present/absent. Include refusal-only and draft-only controls.
4. Equalize actual audit seconds and serving budgets. Randomize warm and cold runs, record model loading, decoding, verification, queueing and total time. Retain a randomized acquisition subset with logged observation probabilities. Use multiple generation seeds. Separate synthetic counterexamples from audited outcomes.
5. Predefine paired differences, cluster uncertainty intervals by family and disclose every failure. Count each family once for inference. Never count generated fixtures or repeated seeds as independent user problems. Check that any claim survives comparison against the strongest fixed rule and matched coverage.
6. Release task licensing information, seeds, prompts, model digests, code, policy decisions, failures and a reproducible setup. A useful negative result would show when extra paired evidence fails to recover its cost. Confirm novelty against a fuller literature review before any submission.

## Related work

- The user-supplied *Training-Free Label Ranking with Tabular Foundation Models*, sections 3.1 and 3.2, motivates comparison-based baselines. This study uses count models. It has not run a TabPFN checkpoint.
- [A Knowledge-Gradient Policy for Sequential Information Collection](https://epubs.siam.org/doi/10.1137/070693424) supplies the established one-step information collection idea.
- [Resample or Reroute?](https://arxiv.org/abs/2607.08665) addresses the budget trade-off between sampling and model choice.
- [Routing Should Pay for Itself](https://arxiv.org/abs/2609.37402) motivates counting the cost of collecting feedback.
- [Semantic Evaluation for Text-to-SQL with Distilled Test Suites](https://aclanthology.org/2020.emnlp-main.29/) provides context for execution-based evaluation.
