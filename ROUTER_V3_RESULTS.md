# Transfer to new SQL schemas

24 December 2026. [Frozen study plan](ROUTER_V3.md) · [Decision rule](router3_rule.py) · [Results](results/router_v3/report.json) · [Expanded grading](results/router_v3/sensitivity.json)

**The batch rule cleared the two source targets on the new panel. It failed on BIRD questions whose masked reference patterns were new. Keep it experimental.** At equal agreement counts, TabPFN reproduced all 386 releases exactly. In the smaller eligible pool it trailed logistic regression on both sources. Paying for an additional classifier is difficult to justify with this evidence.

## What changed

The [prior replay](docs/studies/ROUTER_V2_RESULTS.md) found that removing agreements made up of empty, NULL, zero or blank values eliminated many observed errors. The next question was whether the remaining risk on BIRD could be reduced while still answering at least 15% of requests. We fixed [the panel](results/router_v3/panel.json) before generating any candidates, then [sealed decisions](results/router_v3/seal.json) before joining them to grades. The method was recorded locally without external preregistration.

We used 461 remaining BIRD dev tasks from three schemas and 412 Spider training questions from 12 schemas. The names and normalized questions did not overlap the previous recorded panels. Two Formula 1 records shared normalized question text with each other, had distinct prompts and were both withheld by the priority rule. Prior BIRD reference preflight and domain neighbors, public training data and unknown model exposure limit independence. This is a local reference comparison on original database contents. It is neither official test accuracy nor a claim of SQL equivalence.

Qwen2 7B drafted and Qwen3 8B provided the second opinion. The same first draft could be released or withheld by every policy. Across 1,746 attempts, five produced no usable SQL and 669 first drafts executed. The two models used 355,319 input and 70,541 output tokens in total. Recorded generation time summed to 1,827.90 seconds including loads. Empty responses consumed their attempts. The single-instance reference check preserved duplicates, column order and reference-requested row order. We counted every release with an unavailable grade as a failure. All coverage and yield denominators include every source question.

Both classifiers used the same 62 inputs and the same 110 earlier labeled examples after dropping California schools to reduce overlap with student club. The genuine TabPFN v2 checkpoint, four estimators and seed 42 are unchanged. Neither classifier fitted a cutoff on the transfer set.

## Two comparisons at the same budget

The primary priority rule ranks only agreements with at least one cell other than NULL, numeric zero, empty text or empty bytes. It awards four points for one column, two for up to ten rows, one for one row, one for no explicit join marker and one for a question containing a positive integer of at least three digits. It removes one point each for a shape conflict and a grouping marker. The priority is a hand-designed score. Ties use a stable digest of the task key. For a question asking for a 2024 count, two matching scalar results of 7 with no join, grouping or shape conflict score 9. Two results of zero are ineligible even when zero is correct.

The rule and the two learned selectors take up to the source quota from informative agreements. The compact alternative is usable per request. It accepts only single-column informative agreements of at most ten rows. Equal-count rankings instead select among all executable drafts at agreement's release count.

| Source and policy | Released | Matched | Wrong | Ungraded | Coverage | Yield | Risk |
|---|---:|---:|---:|---:|---:|---:|---:|
| BIRD agreement | 140 | 106 | 33 | 1 | 30.37% | 22.99% | 24.29% |
| BIRD equal-count logistic | 140 | 98 | 40 | 2 | 30.37% | 21.26% | 30.00% |
| BIRD equal-count TabPFN | 140 | 106 | 33 | 1 | 30.37% | 22.99% | 24.29% |
| BIRD cell check | 126 | 106 | 20 | 0 | 27.33% | 22.99% | 15.87% |
| BIRD compact | 88 | 79 | 9 | 0 | 19.09% | 17.14% | 10.23% |
| **BIRD priority** | **70** | **63** | **7** | **0** | **15.18%** | **13.67%** | **10.00%** |
| BIRD logistic | 70 | 65 | 5 | 0 | 15.18% | 14.10% | 7.14% |
| BIRD TabPFN | 70 | 62 | 8 | 0 | 15.18% | 13.45% | 11.43% |
| Spider agreement | 246 | 184 | 62 | 0 | 59.71% | 44.66% | 25.20% |
| Spider equal-count logistic | 246 | 174 | 72 | 0 | 59.71% | 42.23% | 29.27% |
| Spider equal-count TabPFN | 246 | 184 | 62 | 0 | 59.71% | 44.66% | 25.20% |
| Spider cell check | 227 | 180 | 47 | 0 | 55.10% | 43.69% | 20.70% |
| Spider compact | 104 | 92 | 12 | 0 | 25.24% | 22.33% | 11.54% |
| **Spider priority** | **62** | **57** | **5** | **0** | **15.05%** | **13.83%** | **8.06%** |
| Spider logistic | 62 | 54 | 8 | 0 | 15.05% | 13.11% | 12.90% |
| Spider TabPFN | 62 | 51 | 11 | 0 | 15.05% | 12.38% | 17.74% |

BIRD requires at least 70 releases. At that count seven failures meet the ceiling exactly. Removing 26 observed mismatches and one unavailable release cost 43 BIRD matches versus agreement. On Spider the rule discarded 57 mismatches and 127 matches. The priority rule achieved its observed risk by abstaining more often. The cell check by itself retained every BIRD agreement match and removed 13 known mismatches and one unavailable grade.

At agreement coverage, TabPFN gained 32 matches and lost 14 against logistic regression. With the smaller quota it gained 41 and lost 47. Risk differences for TabPFN minus logistic at the smaller quota spanned −1.83 to +16.19 points on BIRD and −7.35 to +14.20 points on Spider in descriptive 95% paired bootstrap intervals. All 10,000 draws resampled databases within source with fixed decisions. These intervals exclude retraining and quota adjustment. Three BIRD clusters cannot establish a stable underlying risk.

## Failure analysis

- **Concentration.** Priority matched 17/22 on Formula 1, 21/23 on student club and 25/25 on superhero. Five of seven BIRD failures came from Formula 1. Coverage was 12.64%, 14.56% and 19.38%, respectively. Reapplying quotas per database gave 64/71 on BIRD and 59/67 on Spider, taking Spider risk above 10%.
- **Template overlap.** The mask retains SQL keywords and operators while replacing most identifiers and literals. Status was checked only after sealing. Among 203 BIRD questions with patterns absent from earlier fit, calibration and evaluation data, the fixed decisions matched 11 of 15 releases, for 7.39% coverage and 26.67% risk. The other 258 had 52/55 matches. On 169 unseen-pattern Spider questions, 18/19 matched, for 11.24% coverage. The rule missed the coverage target in both subsets. These are conditional results with the original quotas. No ranking was refitted.
- **Reference limits.** Thirteen references were initially unavailable. The secondary pass resolved the four with executable drafts and found one additional match. This changed neither source's priority outcomes. Risk at agreement coverage also stayed unchanged for TabPFN. Unavailable grades remain failures in the original report.

## Separate test on locally authored schemas

The [supplementary plan](SCHEMA_PROBE.md) and [32 questions](probe_cases.py) were frozen during public collection and before reviewing the transfer grades. The four schemas cover ceramic firings, pond observations, tug journeys and fabric inventory. We used 64 additional generations. Each question had a visible instance and two extra instances with changed rows used only after [sealing decisions](results/schema_probe/seal.json). [The results](results/schema_probe/report.json) keep the 32-question denominator and count one failure on any instance as a failed question.

| Policy | Released | Matched on first | Matched on all three |
|---|---:|---:|---:|
| Executable | 32 | 26 | 18 |
| Agreement | 26 | 25 | 17 |
| Cell check | 22 | 21 | 15 |
| Compact | 15 | 15 | 11 |
| Priority | 5 | 5 | 4 |
| Logistic | 5 | 5 | 5 |
| TabPFN | 5 | 5 | 4 |

A request for tug K's total miles specified zero if absent. Both models returned 12 for two six-mile trips. Only the second explicitly handled an empty sum. The first draft returned NULL when the tug was absent and the priority rule had accepted it. In a firing-batch task, a missing identifier also exposed the difference between a negated membership test and an outer join. These examples show why single-instance agreement can mislead. Four investigator-authored schemas and five quota releases are too few to establish independent generalization or a classifier ranking.

## Research decision


For a confirmatory study, hold out both schema families and query patterns before collection. Use independently authored tasks with multiple valid instances and enough domains for uncertainty estimates. Test per-request thresholds calibrated on separate domains. Record the cost of abstention, especially on intentionally empty results. Keep all panels reported here out of further claims about unseen evaluation.

## Reproduce locally

The project interpreter uses Python 3.14.8, SQLite 3.50.4 and NumPy 2.5.4. The isolated Python 3.12.13 classifier environment uses [requirements-router2.txt](requirements-router2.txt), the v2 classifier checkpoint at `$HOME\Downloads\tabpfn-v2-classifier.ckpt` and no network access. Use the [original run](docs/studies/RELEASE_RUN.md) and [v2 feature data](docs/studies/ROUTER_V2_RESULTS.md), pinned Ollama model digests and the verified `$HOME\Downloads\spider_data.zip`. The original BIRD dev files must be present. The two isolated local servers use ports 21863 and 21865.

To check this completed run in PowerShell from the project root, use the preserved private inputs. The public checks alone work without weights or private predictions.

```powershell
$p = ".\.venv-w4\Scripts\python.exe"
& $p -m unittest tests.research.test_router3 tests.research.test_schema_probe
& $p router3_eval.py check
& $p schema_probe.py check
```

For a new collection use an isolated copy with empty output locations for these studies and the earlier prerequisites. Preserve the completed run. A new collection can produce different timings and hashes. Stop on a nonzero exit. Do not retry a pending attempt without resolving its status.

```powershell
$p = ".\.venv-w4\Scripts\python.exe"
$t = ".\.venv-pfn312\Scripts\python.exe"
& $p router3_panel.py freeze
& $p router3_panel.py collect
& $p router3_eval.py observe
& $t router3_pfn.py
& $p router3_eval.py decide
& $p router3_eval.py grade
& $p router3_eval.py check

& $p schema_probe.py freeze
& $p schema_probe.py collect
& $p schema_probe.py observe
& $t -c "import router3_pfn as p; p.RUN=p.ROOT/'runtime/schema_probe'; p.OUT=p.ROOT/'results/schema_probe'; p.score()"
& $p schema_probe.py decide
& $p schema_probe.py grade
& $p schema_probe.py check
```

The public-panel check reconstructs choices from saved observations and probabilities and recomputes both reports from saved grades. The supplementary check re-executes the SQL as well. Neither check invokes the generators. Keep the private SQLite, raw distributions, per-task outputs, local journal and checkpoint outside release archives.
