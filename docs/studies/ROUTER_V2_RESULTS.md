# When does TabPFN improve SQL release decisions?

24 December 2026 · Exploratory replay of 1,169 questions across 14 databases

**Keep the logistic gate as the next research baseline.** At equal release counts TabPFN v2 found 22 more matches than logistic regression and tied exact agreement. Under a calibrated release policy, logistic regression with an agreement filter returned 17 more matches than the corresponding TabPFN gate and had lower risk. None of the policies met both the 15% coverage floor and 10% risk ceiling on each benchmark. Leave production behavior unchanged.

## What changed

In [Release study 1](RELEASE_RESULTS.md), no pooled threshold could release six or more calibration drafts at the specified risk. Plain TabPFN v2 also withheld everything under that rule. We tested a different question. When two SQL drafts execute and agree, can we tell which agreements to trust?

The [new method](../../ROUTER_V2.md) checks whether the agreed answer contains at least one cell other than NULL, numeric zero, empty text or empty bytes. This check rejects empty agreements and all-zero results. It requires no extra model call. From the remaining calibration agreements, the algorithm learns one threshold per classifier, each subject to separate source constraints. It checks their intersection on calibration and abstains if that combination fails. Neither source name nor reference status enters live decisions.

**Worked example.** Suppose both queries return the single row (7), with logistic probability 0.70 and TabPFN probability 0.60. The result passes the cell check. Logistic clears 0.455278, while TabPFN falls short of 0.644221. The logistic gate returns the draft and the combined rule withholds it. If both queries instead returned (0), both gates would withhold, even for a correct zero count. These illustrative probabilities are not benchmark records.

## Measured results

| Policy | Released | Matched | Known wrong | Limited | Withheld | Coverage | Yield | Risk |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| All executable | 791 | 434 | 348 | 9 | 378 | 67.66% | 37.13% | 45.13% |
| Agreement | 464 | 347 | 114 | 3 | 705 | 39.69% | 29.68% | 25.22% |
| Shape-guided agreement | 441 | 327 | 111 | 3 | 728 | 37.72% | 27.97% | 25.85% |
| Agreement with cell check | 411 | 343 | 65 | 3 | 758 | 35.16% | 29.34% | 16.55% |
| **Gated logistic** | **334** | **294** | **37** | **3** | **835** | **28.57%** | **25.15%** | **11.98%** |
| Gated TabPFN | 325 | 277 | 46 | 2 | 844 | 27.80% | 23.70% | 14.77% |
| Both gates | 305 | 266 | 37 | 2 | 864 | 26.09% | 22.75% | 12.79% |
| Both gates, scalar only | 174 | 161 | 11 | 2 | 995 | 14.88% | 13.77% | 7.47% |
| Plain logistic or plain TabPFN, each | 0 | 0 | 0 | 0 | 1,169 | 0% | 0% | Undefined |

Yield divides matches by all questions. Conservative risk divides known wrong plus ungradable releases by releases. All policies pay two calls per question. The scalar-only diagnostic misses the pooled coverage floor by two releases and fails both targets on BIRD. Lower risk through narrower selection does not establish improvement at fixed coverage.

### What explains the improvement?

The cell check alone removed 49 known errors at a cost of four correct answers. Adding the logistic gate removed another 28 known errors while discarding 49 more correct answers. Adding the TabPFN veto to that gate removed just one ungradable answer and discarded 28 matches. The combined rule reduced risk by 12.43 percentage points relative to agreement but lost 81 matches. A filter restricted to agreement cannot add a correct answer absent from agreement.

The two gates together passed calibration with one error in 13 BIRD and one in 11 Spider releases. Their performance diverged on evaluation.

| Policy | Spider released / 500 | Spider risk | BIRD released / 669 | BIRD risk |
|---|---:|---:|---:|---:|
| Agreement | 296 | 18.24% | 168 | 37.50% |
| Gated logistic | 207 | 4.35% | 127 | 24.41% |
| Gated TabPFN | 201 | 7.46% | 124 | 26.61% |
| Both gates | 185 | 4.86% | 120 | 25.00% |

For gated logistic, 11 of 35 releases on card_games disagreed with the reference, plus one ungradable release. Seven of 12 on thrombosis_prediction disagreed. These two databases account for 18 of 28 known BIRD errors. In comparison, the logistic gate released 207 Spider drafts with nine disagreements. For the next experiment, test more independent calibration domains and stability under leaving each calibration database out. Reserve new databases for final grading.

## Classifier comparison at equal coverage

Among executable drafts, select the top 296 Spider and 168 BIRD scores from each classifier. These retrospective quotas measure ranking ability. They do not determine a live threshold.

| Ranking or rule | Spider matches | BIRD matches | Total matches | Risk |
|---|---:|---:|---:|---:|
| Logistic regression | 223 | 102 | 325 | 29.96% |
| TabPFN v2 | 242 | 105 | 347 | 25.22% |
| Exact agreement | 242 | 105 | 347 | 25.22% |

TabPFN gained 42 matches and lost 20 relative to logistic regression. The net 22 is 1.88 percentage points in yield, below the original 24-match margin. Compared with agreement, TabPFN selected the same BIRD releases and differed on only two Spider decisions. The classifiers' pooled AUROC values were 0.738 for TabPFN and 0.727 for logistic. Their Brier losses were 0.214 and 0.219 respectively. On BIRD alone, TabPFN had the higher Brier loss (0.243 versus 0.236).

Paired 10,000-draw database resampling gave a descriptive 95% interval of +0.69 to +3.30 percentage points for the fixed-quota TabPFN yield difference versus logistic. The gated TabPFN difference versus gated logistic ranged from −3.56 to +0.31 points. Draws resample already selected outcomes within source, keeping source weights fixed. There are only four BIRD databases and the design used previously seen results. These intervals cannot certify generalization or a service guarantee.

## Integrity and reproduction

The [decision seal](../../results/router_v2/seal.json) fixes code, features, classifier provenance, thresholds and decisions. The [primary report](../../results/router_v2/report.json) reuses the frozen conservative outcomes. The [expanded-reference sensitivity analysis](../../results/router_v2/sensitivity.json) reduces logistic gate risk to 11.68% and combined risk to 12.46%. No method clears both targets on both sources. These are local development-database comparisons, with no official leaderboard submission. The earlier guided repair required different generated SQL and labeled examples. Its [historical results](../../ROUTING_RESULTS.md) are separate from the shape-guided rule above.

The replay used 792 original development and 2,338 evaluation generations. No new SQL calls were made. Both classifiers used the same 62 public features, 136 fitting examples and 99 calibration labels. The genuine [Prior Labs TabPFN v2 classifier](https://huggingface.co/Prior-Labs/TabPFN-v2-clf/blob/main/tabpfn-v2-classifier.ckpt) ran locally with [tabpfn 2.0.9](https://pypi.org/project/tabpfn/2.0.9/), four CPU ensemble estimators, seed 42, batches of 128. Two runs produced identical probabilities for all 891 executable calibration and evaluation drafts. Fit plus prediction took 41.47 and 38.90 seconds, excluding imports. This is a different model from the optional v3.5 adapter. The checkpoint SHA-256 is `f65a35685aeef42e31b796d9bfa34e68d6fc780bc98e7bff7763802964cf435f`.

### Local commands

Keep the original [private inputs and run](RELEASE_RUN.md) available. The project interpreter is Python 3.14.8. The isolated classifier interpreter uses Python 3.12.13 with [requirements-router2.txt](../../requirements-router2.txt). The default checkpoint is `$HOME\Downloads\tabpfn-v2-classifier.ckpt`. Use `--checkpoint` to specify an alternative location for the same file. No credentials or weights belong in the repository.

```powershell
$project = ".\.venv-w4\Scripts\python.exe"
$pfn = ".\.venv-pfn312\Scripts\python.exe"
& $project router2_data.py
& $pfn router2_pfn.py
& $project router2.py
& $project router2_eval.py --check
& $project router2_policy.py
& $project -m unittest tests.research.test_router2
```

The scripts preserve existing records and reject changed hashes. On this checkout, `router2_eval.py --check` replays the sealed comparison without loading Torch. It checks both aggregate reports against private outcomes. The [inference adapter](../../router2_policy.py) can evaluate both rules on fresh, already observed candidates. It replays all 1,169 decisions per rule without reading evaluation grades. Neither gate is enabled in production.
