# V5 results across 100 Spider schemas

24 December 2026 · [Frozen plan](PLAN.md) · [Panel](../../results/router_v5/panel.json) · [Decisions seal](../../results/router_v5/seal.json) · [Results](../../results/router_v5/report.json)

**Keep V5 experimental.** V5 matched 27 of 30 releases on the prospective wave. At least 28 were needed for risk below 10%, and it also had to beat TabPFN. Both policies had three failures. No planned contrast demonstrated a significant gain.

## What changed

The [first wave](../../docs/studies/ROUTER_V4_RESULTS.md) informed design. We retained all four questions per database and both charged attempts, including a missing second opinion in that earlier wave. The extension added 50 different public Spider training databases with four questions each. No question repeats after normalization. Only 30 remaining candidate databases could supply four previously unseen masks before database checks. The [selection code](panel.py) prioritized new patterns and required four distinct masks within each new database. Of 200 extension tasks, 105 had masks absent from earlier panels. The remaining 95 are eligible under this changed sampling frame.

Across both waves there are 400 questions, 800 charged model attempts and 500 SQLite instances. Each question has one Qwen2 draft and one independent Qwen3 opinion. The new run recorded 400 nonempty outputs, 14,914 output tokens and 488.69 seconds of summed generation time. TabPFN scoring, logistic inference, SQLite checks and setup incur additional costs. Neither model-call counts nor measured run time establish a latency guarantee.

The [policy](policy.py) admits informative agreements that survive both visible row deletions. Rank by TabPFN probability plus 0.025 per changed visible result minus 0.10 per warning. For example, a stable pair at 0.94 with two changes and one warning scores 0.89. A stable pair at 0.91 without changes or warnings outranks it. Unstable pairs remain ineligible. A task-ID digest resolves ties. No policy may return the second opinion. The batch quota is 30 per wave. A match requires the original and both reserved variants. No released answer was ungradable.

| Policy | Earlier matches/releases | New matches/releases | New schemas served | New yield | New risk |
|---|---:|---:|---:|---:|---:|
| Execution agreement | 82/103 | 97/117 | 49 | 48.5% | 17.09% |
| Equal-count logistic | 74/103 | 92/117 | 48 | 46.0% | 21.37% |
| Equal-count TabPFN | 82/103 | 97/117 | 49 | 48.5% | 17.09% |
| Stable agreement | 78/92 | 94/111 | 49 | 47.0% | 15.32% |
| Compact control | 25/30 | 27/30 | 21 | 13.5% | 10.00% |
| V3 priority | 26/30 | 28/30 | 23 | 14.0% | 6.67% |
| Logistic | 25/30 | 25/30 | 23 | 12.5% | 16.67% |
| TabPFN | 29/30 | 27/30 | 23 | 13.5% | 10.00% |
| V4 without probes | 26/30 | 28/30 | 22 | 14.0% | 6.67% |
| V4 | 27/30 | 24/30 | 21 | 12.0% | 20.00% |
| Stable TabPFN | 28/30 | 27/30 | 23 | 13.5% | 10.00% |
| V5 | 28/30 | 27/30 | 23 | 13.5% | 10.00% |

Coverage divides releases by all 200 questions per wave. Yield divides matches by all questions. Conservative risk divides mismatches and unavailable grades by releases. At the larger agreement quota TabPFN selected exactly the same 220 tasks as agreement across both waves. Under the smaller quota V5 swapped four releases relative to TabPFN, losing and gaining three matches and one error apiece.

## Paired inference on the additional 50 schemas

Differences and descriptive 95% intervals are percentage points of match yield across all questions. Gains and losses count matches. [Exact sign-flip tests](stats.py) cluster by database. The Holm family contains the following four predeclared tests.

| First minus second | Gains / losses | Nonzero DBs | Difference | 95% interval | Raw p | Adjusted p |
|---|---:|---:|---:|---:|---:|---:|
| TabPFN vs logistic | 11 / 9 | 16 | +1.0 | −3.0 to 5.0 | .804 | 1.00 |
| TabPFN vs priority | 15 / 16 | 20 | −0.5 | −6.5 to 5.5 | 1.000 | 1.00 |
| TabPFN vs compact | 18 / 18 | 23 | 0.0 | −6.5 to 6.5 | 1.000 | 1.00 |
| V5 vs TabPFN | 3 / 3 | 6 | 0.0 | −2.5 to 2.5 | 1.000 | 1.00 |

Only six databases contributed nonzero differences in the hybrid comparison. Nonsignificance does not establish equivalence. Intervals use 10,000 fixed-decision database resamples, seed 42. Symmetric independent database differences are an assumption. Related domains, shared data and the batch quota limit inference. Across both waves TabPFN matched 56/60, V5 55/60, priority 54/60, compact 52/60 and logistic 50/60. The pooled TabPFN advantage over logistic was 1.5 points, interval −1 to +4, raw p .345. This includes development.

## Why the result is fragile

- On the 105 previously unseen masks V5 matched 19/22, TabPFN 16/19, logistic 12/16 and priority 6/6. These are different subsets at different coverage. No thresholds were retuned.
- Of 130 initial executable matches in the extension, two failed on reserved rows. One was a V5 train query. Excluding a train that ever stops in London differs from excluding only its London rows. Original-only V5 would have scored 28/30.
- The other V5 mismatches concern absence of a credit card versus absence of any card, and SQL NULL versus a text literal for a missing rating date. Reference validity and duplicate handling need independent assessment. Preserve primary grades.
- The 100 databases are selected Spider training databases. There are no new BIRD scores here. Treat text familiarity, small databases, row-deletion artifacts and concentration on 23 new databases as limits on transfer.

## Reproduce

From the Git root with NumPy installed, run `python -m experiments.v5.check_report` to recompute counts, rates and tests. Run `python -m unittest tests.research.test_v5 -v` for protocol, decision and inference checks. With the original private data and both sealed runtime directories, `python -m experiments.v5.evaluate check` verifies the historical seal and observations and regrades the extension. Leave the original panels and private packets unchanged.

The run used the project Python 3.14.8 environment with SQLite 3.50.4 and NumPy 2.5.4. The isolated Python 3.12 environment used [TabPFN 2.0.9](../../requirements-router2.txt). The panel records checkpoint and model hashes. Collection order was freeze, collect, observe, offline classifier scoring, decide, grade, check. Future changes need new data and a separate versioned protocol.
