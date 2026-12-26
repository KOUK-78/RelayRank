# A prospective test of learned SQL release decisions

26 December 2026 · Local design for review · No new benchmark outcomes or external registration

## Why test a different contrast?

The V5 hybrid exchanged four of its 30 releases with TabPFN in the prospective wave. The other 26 necessarily had the same grade. The [exact enumeration](../overlap_limit.py) gives a minimum possible two-sided p-value of 0.125 across the 256 assignments to the eight exclusive drafts. The measured p-value was 1.00. This post hoc observation applies to one realized comparison. It leaves every reported grade and all four V5 tests intact.

**Primary question.** When a simple priority rule and TabPFN rank the same eligible drafts, does TabPFN increase reference matches per submitted question at equal coverage and equal model-call budgets? Treat the earlier studies as development. The primary outcome measures execution agreement with reference answers. A separate reader study evaluates semantic correctness.

## Design to lock before collection

1. Recruit two independent, authorized sources of SQLite tasks that were excluded from policy design. Prefer one private, newly written source and one public source with traceable provenance. Use 100 independent families per source and 40 questions per family. Do not claim independence from a database name. Curators group renamed schemas, related releases, translated variants, shared organization or business process, and overlapping question templates before drawing the sample. Put each connected group in exactly one split. Exclude previously seen families and normalized question duplicates across fitting, tuning, demonstration and test sets. Record possible pretraining exposure separately.
2. Require a read-only reference, a deterministic grading contract, the original database and two informative, privately reserved instances per task. Choose instances with different valid content using documented constraints and domain-reviewed boundary cases. Keep two further probe instances available only to the exploratory stability policies. Review ordering, duplicates, NULLs, missing rows and date behavior. Retain an intake log by source, size, domain and exclusion reason. Do not change eligibility in response to model outcomes. Sample eligible questions by seeded digest within family. Preserve masks for later subgroup analysis only. If recruitment falls short, label the run exploratory and design a new study before collecting more.
3. Before any calls, timestamp the source manifests, lineage map, exclusions, sample IDs, model and tokenizer digests, V5 prompt and decoding parameters, frozen training IDs, TabPFN v2 checkpoint, logistic coefficients, feature code, grading scripts and environment in an independent registry. Archive resource limits and the hardware profile. Freeze the [V5 policy](../v5/policy.py). Use the same two calls for all methods, with Qwen2 drafting and Qwen3 giving an independent opinion. Charge timeouts and failed attempts. No retries, adaptive search or model substitutions. Keep the original draft fixed. Allocate 8,000 questions and 16,000 physical generation attempts shared between policies. Exclude warm-up calls from this allocation and report them separately.
4. Use each family as a batch. The primary arms require successful, informative execution agreement and select up to six answers. Ties use the existing deterministic seed-42 task digest. Never top up from ineligible drafts. Measure observed coverage and risk even when quotas fall short. This design tests batch ranking, separate from online request latency. Record inference, classifier, verification and probe time separately, including hardware, peak memory, token totals and failed attempts.
5. Freeze decisions using public observations only. A separate coordinator retains the printed digest independently before granting access to grades. Grade every question selected by any method, blind to method identity. Use the original instance and both reserved instances. Any known disagreement is a failure. Count a missing grade without a known mismatch as unknown and conservatively at risk. A missing primary grade blocks the confirmatory claim. Keep draft hashes constant across methods.
6. Test the paired difference in matched releases per question with the exact two-sided family sign-flip test at 0.05. This assumes independent families and symmetric null differences. Resample whole families within source 10,000 times, seed 42, for a descriptive 95% interval with choices fixed. Report overlap, families contributing nonzero differences, the distribution of yield across families and source-specific outcomes. Claim superiority only with positive yield difference, p ≤ 0.05, complete primary grades, all 1,200 releases per arm and observed TabPFN risk ≤ 10%. This risk screen cannot certify future error probability. Report the estimated effect relative to the planning benchmark of 0.75 percentage points. Failure to reject leaves equivalence unresolved.
7. Logistic regression, compact control, agreement, stable TabPFN and V5 are descriptive comparisons. Report per-source changes, costs, coverage on novel masks and the complementary subgroup, plus alternative tie orders with selections recomputed. Keep these separate from the primary test and avoid selecting a winner post hoc. No interim stopping or additional waves chosen using grades.

## Simulated operating characteristics

Run `python -m experiments.v6.power` with NumPy. The [recorded simulation](../../results/router_v6/power.json) uses 2,000 trials per scenario, seed 260126. Each family has six releases per arm. The exclusive count follows a binomial distribution with six opportunities and probability one minus overlap. Shared drafts match with probability 0.94. Each arm draws its own family-specific exclusive match rate from a beta distribution with concentration nine, producing a within-arm correlation of 0.10. The TabPFN scenario mean is 0.95. Equal counts are assumed. These inputs are assumptions for planning.

| Shared fraction | Priority exclusive match rate | Expected yield difference | 100 families | 200 families |
|---|---|---|---|---|
| 50% | 85% | +0.75 pp | 94.8% | 99.95% |
| 80% | 85% | +0.30 pp | 61.3% | 92.05% |
| 50% | 90% | +0.375 pp | 50.55% | 81.7% |
| 50% | 95% | 0 pp | 1.7% | 1.5% |

The final columns estimate the probability of positive rejection and passing the empirical risk screen. Under the null they count only the favorable direction of a two-sided test. Monte Carlo standard error is at most 1.12 percentage points. For example, at 50% overlap each family exchanges three drafts on average. A ten-point match advantage on those drafts is 0.3 more matches per 40 questions, or 0.75 points of yield. Two hundred families is a planning target. Dependence, a smaller effect, underfilled quotas and larger overlap may lower power.

## Reproduction and safeguards

Use Python 3.14 and `requirements-replay.txt`. The [protocol tool](protocol.py) accepts a JSON array of public records. Each line of the following list describes part of one record.

- `source`, `family`, `db`, `task`, `question_hash` and `draft_hash` are nonempty strings. Use canonical identifiers, a hash of the normalized question and a hash of the first generated SQL. Failed attempts retain unique task IDs, the hash of the empty draft and zero eligibility.
- `features` contains 62 finite numbers in V5 order. `witness` and `stable` are booleans. `changes` is 0, 1 or 2. `conflicts` is a nonnegative integer. `tabpfn` and `logistic` are frozen scores in [0,1]. Supply zero for unusable drafts.
- `calls` must be 2. `generation_ms` and `probe_ms` are nonnegative. Retain raw attempt receipts and timing breakdowns privately. The program validates the supplied data structure and cannot independently establish lineage, model provenance or actual billing.
- `excluded.json` maps each of `family`, `db`, `question_hash` and `task` to a nonempty array of historical identifiers. `grades.json` maps each selected task to an object containing `draft_hash` and `checks`, three booleans or nulls in original, reserved-1, reserved-2 order.

```powershell
python -m unittest tests.research.test_v6
python -m experiments.v6.power
python -m experiments.v6.protocol freeze runtime/observations.json runtime/excluded.json runtime/choices.json
# Keep the resulting digest with the independent coordinator before unblinding.
$seal = Read-Host "Enter the independently retained digest"
python -m experiments.v6.protocol score runtime/choices.json $seal runtime/grades.json
```

The source data and signed-off manifest are prerequisites for the last two stages. The decision file is write-once. The test fixtures are artificial inputs for software checks. Never treat them as learned classifier evidence.

## Independent reader review

Preserve the original 208-case V5 packets and coordinator key. Two independent readers privately assess A and B, label uncertain intent and explain each vote. Record yes, no or uncertain in all three judgment columns. Use `python -m experiments.v6.readers runtime/router_v5/private_adjudication` in a checkout containing the private packets. The checker only opens the key once both forms are complete. An independent adjudicator resolves disagreements and ambiguity, with an explicit unresolved category. Report the reader cross-tabulation, disagreement rate and sensitivity with unclear cases included and excluded. Preserve original execution grades.

For the future study, repeat the process on the union of released drafts plus a seeded sample of withheld cases. Blind method, panel, output and model identity. Release an anonymized reproduction package only after checking data rights. Include versions, panel fingerprints, decisions, anonymized per-family counts, cost tables and scripts. Review packet contents and keys stay private.
