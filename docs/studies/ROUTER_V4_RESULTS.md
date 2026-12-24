# New SQL patterns across 50 Spider schemas

24 December 2026 · [Primary report](../../results/router_v4/report.json)

**V4 missed its strict target by one match.** At 15% coverage, 27 of 30 first drafts matched on the original and both audit instances. Observed risk was exactly 10%. TabPFN v2 matched 29 of 30 at the same quota and generation budget. It was the best observed comparator here. At the broader agreement quota it selected the identical 103 questions as the simple rule. Keep the research policies outside production.

| Policy | Releases | Matches | Coverage | Yield | Risk | Schemas served |
|---|---:|---:|---:|---:|---:|---:|
| Executable | 161 | 107 | 80.5% | 53.5% | 33.54% | 50 |
| Agreement | 103 | 82 | 51.5% | 41.0% | 20.39% | 44 |
| Equal-count logistic | 103 | 74 | 51.5% | 37.0% | 28.16% | 47 |
| Equal-count TabPFN | 103 | 82 | 51.5% | 41.0% | 20.39% | 44 |
| Stable agreement | 92 | 78 | 46.0% | 39.0% | 15.22% | 44 |
| Compact at quota | 30 | 25 | 15.0% | 12.5% | 16.67% | 25 |
| Logistic | 30 | 25 | 15.0% | 12.5% | 16.67% | 25 |
| TabPFN v2 | 30 | 29 | 15.0% | 14.5% | 3.33% | 25 |
| V3 priority | 30 | 26 | 15.0% | 13.0% | 13.33% | 27 |
| V4 without probes | 30 | 26 | 15.0% | 13.0% | 13.33% | 27 |
| **V4** | **30** | **27** | **15.0%** | **13.5%** | **10.00%** | **21** |

V4 gained 17 matches and lost 16 relative to v3. The net gain of one came with six fewer schemas served. Relative to TabPFN, v4 gained 19 and lost 21. All three v4 errors came from above the tie boundary. Descriptive paired 95% database bootstrap ranges in percentage points are −14.77 to +7.73 for v4 risk minus v3 and −4.76 to +20.83 for v4 minus TabPFN. Both include zero. The v4 absolute interval spans 0–23.81%. These are fixed decisions with 10,000 database resamples. They do not imply a future service guarantee. One original reference was unavailable on a withheld draft. No released answer was ungradable.

The reference output varied across the three grading instances for 89 of 200 tasks and 28 of 30 v4 releases. Every initial draft match survived the two audit copies. These deletions did not expose additional false matches. Ten initially disagreeing drafts matched at least one alternate instance. The row subsets are a limited stress test.

### Three failures under v4

- A product count compared distinct products with a reference counting joined rows. Multiplicity matters and the question merits adjudication.
- The share-transaction reference joins a lot ID to a transaction ID. The draft follows the declared lot foreign key. In a [post-hoc sensitivity check](../../results/router_v4/join_sensitivity.json), changing that join alone yields matches on all three instances, instead of only the second audit copy. If this one case were adjudicated in favor of the draft with all other decisions unchanged, v4 would have 28/30 and 6.67% risk. **Do not substitute this for the primary score.** Run `python router4_sensitivity.py` to verify the comparison.
- In the voting task both models identified voters who cast votes rather than students who received votes. The two queries can agree repeatedly while following the wrong relationship.

## Design and interpretation

The [pre-outcome plan](../../ROUTER_V4.md) froze the [panel](../../results/router_v4/panel.json) and [rule](../../router4_rule.py) before the run. Study 4 sampled 200 Spider public training tasks, four per schema. Names and normalized questions are new to the prior local panels. All 200 reference templates differ from each other and the development, transfer and authored cases under the previous SQL masker. This controls an observable overlap signal. It does not establish unfamiliarity to a pretrained model. A template may differ in surface details alone.

The selection pass covered 85 schemas before it found 50 eligible ones. It skipped 25 with insufficient available patterns, six for foreign-key checks, three for indistinct subsets and one for a SQLite operational error. Nothing was excluded on the basis of generated predictions, release outcomes or reference grades. The earlier BIRD panel and the four authored schemas remain separate.

For each database we preserved the original and made four distinct subsets by removing rows from tables without incoming declared foreign keys. Two visible subsets target 31% and 63% removal, and two audit subsets target 47% and 76%. This gives 250 instances. We verified schema consistency, database integrity and declared foreign keys. These row subsets are dependent and can miss business rules. They are no substitute for changes in data distributions or independently designed databases.

The v4 gate requires a usable nonempty agreement containing an informative cell on the original rows, and successful agreement between the same two candidates on both visible subsets. It preserves ordering when either candidate orders results or the question requests order. It adds 12 points for each changed public answer, subtracts 16 per flagged syntax conflict and subtracts 12 for a shape conflict on top of the v3 score. No gold SQL or grade is a decision input. Only the Qwen2 first draft can be returned. A ranking quota of 30 answers requires at least 28 matches for strictly less than 10% risk. V4 incurs extra SQLite executions but no extra generator calls. All methods see the same attempts and share the 110-example fitting split where relevant.

We [sealed the choices](../../results/router_v4/seal.json) before grading. A release must match on the original and both reserved variants. A known mismatch on any one fails the question. Otherwise an unavailable reference counts as an unknown and a conservative failure. Duplicate rows, column order and reference-requested row order matter. Abstentions count against yield and coverage. All variants share one question denominator.

**Interruption.** After 298 confirmed attempts, collection stopped with an unresolved second opinion for task train:1676. The isolated server was no longer listening. A private SQLite snapshot was retained and the [interruption](../../results/router_v4/interruption.json) was charged as one missing response without retry. Generation continued with the remaining 101 slots. There are 400 charged attempts, 399 recorded responses and no reconstructed SQL. Missing timing and tokens are excluded from the totals. The zero counters for that entry are bookkeeping only. The interrupted task remains in all denominators.

## Retrospective BIRD check

[Existing BIRD replay](../../results/router_v4/bird_replay.json) reused the prior 461 tasks and SQL without new model calls. It uses the original reference grades, two public subset probes, and previously inspected questions. Formula 1 already had 22 declared foreign-key violations. The copies introduced no new ones. This comparison cannot provide fresh BIRD evidence.

| Evaluation | V3 matches / releases | V4 matches / releases | V4 risk |
|---|---:|---:|---:|
| All 461 | 63/70 | 62/70 | 11.43% |
| New patterns, keep full-batch decisions | 11/15 | 17/23 | 26.09% |
| Same 203 tasks, rerank each method within the subset | 22/31 | 23/31 | 25.81% |

The binding constraint is the candidate pool. Out of 203, agreement has 24 known matches and one unavailable grade. Even counting that grade as a match and ranking perfectly, the best possible risk at 31 releases is 6/31, or 19.35%. The original grading rule requires at least 28 matches at that quota. There were 39 matches among all executable drafts. An agreement-only rule cannot reach the objective here. The next algorithm should test whether a disagreement can be resolved using evidence independent of the generators. Preserve this as development evidence.

## Reproduction

Use Python 3.14.8 with SQLite 3.50.4 and NumPy 2.5.4 for the project, and the existing isolated Python 3.12.13 environment with TabPFN 2.0.9 and the verified v2 classifier weights. See [earlier prerequisites](../../ROUTER_V3_RESULTS.md). Run from the Git root. The first command uses aggregate artifacts. The other checks need local private records. None generates fresh predictions.

```powershell
$p = ".\.venv-w4\Scripts\python.exe"
& $p -m unittest tests.research.test_router4
& $p router4_eval.py check
& $p router4_bird.py --check
```

Only for a separate replication, use an isolated checkout preserving the earlier prerequisites and prior scopes. Supply the original Spider archive in Downloads and the original licensed model files. Use empty destinations for this new run. A clean replication can differ from the interrupted session. Do not recreate the interruption. Stop on any error.

```powershell
$p = ".\.venv-w4\Scripts\python.exe"
$t = ".\.venv-pfn312\Scripts\python.exe"
& $p router4_panel.py freeze
& $p router4_panel.py collect
& $p router4_eval.py observe
& $t -c "import router3_pfn as p; p.RUN=p.ROOT/'runtime/router_v4'; p.OUT=p.ROOT/'results/router_v4'; p.score()"
& $p router4_eval.py decide
& $p router4_eval.py grade
& $p router4_eval.py check
```
