# V5 prospective extension · 24 December 2026

Recorded locally before new model calls. A data-only preview found 50 usable additional schemas, 200 tasks, 105 with masked patterns absent from prior panels. This is a replication with a changed sampling frame. No external registration is implied.

## Design

Treat the first 50 Spider training schemas in v4 as development. Use 50 disjoint additional training schemas and no normalized question repeats across waves. Select schemas in the existing seed-42 digest order. Keep the same SQLite checks, 5 MB cap, 31/63 percent public removals and 47/76 percent withheld removals as v4. Keep four questions with different masks within each schema. Prefer masks absent from all prior studies, then fill by hashed task order. Masks may repeat between new schemas. Report unseen-pattern sensitivity with decisions fixed. The pooled 100-schema analysis is secondary. Disjoint schema names cannot exclude related domains or pretraining exposure.

Use the v4 prompts, digests, fixed first draft, independent second opinion, 110 fitting labels, TabPFN v2 and logistic scores. Each policy pays both calls, even on failure. Use original and two reserved checks for grading. All three must match. Preserve unknown grades as conservative failures. Record per-schema coverage, paired changes and the original-only sensitivity. Reuse the archived attempts and sealed classifier probabilities on wave one, including the unresolved opinion charged as unusable there. Keep all old artifacts unchanged.

## Decision

Apply the existing quota controls independently to each 200-question wave. V5 requires v4 stable agreement and an informative original result. Rank by TabPFN probability plus 0.025 per public probe that changes the original answer, minus 0.10 per syntax conflict across the pair. These are heuristic weights. Use stable TabPFN without score adjustment as the ablation. Select up to 30 eligible drafts per wave by descending score and the original seed-42 digest. Never force a release. V5 succeeds on wave two only at 30 releases with at most two conservative failures and fewer failures than TabPFN at that count. Do not tune after grading.

## Inference

Use paired changes in matches divided by all questions. For each comparison sum match differences within database. Under the null of independent symmetric database differences, compute the exact two-sided sign-flip distribution of their sum by integer convolution, including ties. Report raw p and Holm-adjusted p over four wave-two contrasts at familywise 0.05. Compare TabPFN to logistic regression, v3 priority and compact at the 15% quota, and compare V5 to TabPFN at the same quota. Only claim an improvement at equal release counts when the effect is positive and adjusted p below 0.05. Give descriptive 95% percentile intervals from 10,000 paired resamples of databases with fixed decisions, seed 42. For the combined analysis resample within wave. Report both waves separately. The first wave and pooled p-values are exploratory. Report coverage shortfalls, quota concentration, related-schema dependence and lack of statistical power. A nonsignificant result does not establish equivalence.
