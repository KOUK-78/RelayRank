# Does SQL routing benefit from a second ranking signal?

26 December 2026 · Exploratory replay · [Public counts](../../results/router_v7/report.json) · [V6 design](../v6/PLAN.md)

**There is no consistent TabPFN advantage.** TabPFN led on the first Spider wave, priority led on the second and logistic regression led among those three on BIRD. Use V7 to study the trade-off between matching references and reaching more databases. The planned V6 comparison is still unregistered.

## Observed results

Each entry gives reference matches divided by releases. Each question incurs two shared historical generation attempts, even when withheld. There were no new generation calls. The three distinct panels contain 861 questions and 1,722 charged attempts. The last row reuses BIRD questions.

| Archive | Questions | Charged attempts | Priority | Logistic | TabPFN | V5 | Mean rank | Worst deletion | V7 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Spider train, development | 200 | 400 | 26/30 | 25/30 | 29/30 | 28/30 | 27/30 | 28/30 | 27/30 |
| Spider train, extension | 200 | 400 | 28/30 | 25/30 | 27/30 | 27/30 | 28/30 | 27/30 | 27/30 |
| BIRD dev, pooled | 461 | 922 | 63/70 | 65/70 | 62/70 | 63/70 | 66/70 | 66/70 | 65/70 |
| BIRD dev, ten batches | 400 | 800 | 50/58 | 52/58 | 50/58 | 50/58 | 51/58 | 51/58 | 51/58 |

Spider grades use three instances. BIRD uses the original instance and has only three databases. These are selected development subsets with prior exposure. Reference matches can mask semantic errors. Unknowns count against releases and none occurred among the reported selections. The [original V5 statistical analysis](../v5/RESULTS.md) remains unchanged. No significance claim is warranted for this exploratory design.

### Rehearsing V6 on real questions

The [inventory](../v6/intake.py) found 7,000 Spider train, 1,034 Spider dev and 1,534 BIRD dev records. Among locally staged originals, 74, 13 and 11 database IDs respectively have at least 40 distinct questions after lowercasing with case folding and collapsing whitespace within each database. The counts precede exclusions. They do not establish independent families, provenance or coverage of reserved instances. No new families have been approved for the planned two-source, 200-family study. Independent registration and validation of two probes and two private instances per task remain outstanding.

To exercise the V6 quota, sort archived BIRD tasks by the seed-42 digest of `batch/` plus task ID within each database. Divide the 174, 158 and 129 records into four, three and three complete batches of 40. Exclude 61 tail records from this view only. Do not interpret the batches as independent families. Each policy selected 58 of 60 available slots. Never fill a shortfall from ineligible drafts.

Priority and TabPFN shared 43 releases. Each matched 14 of its 15 exclusive releases. Their common yield was 50/400 (12.5%) and observed selective risk was 8/58 (13.8%). Logistic regression matched 52/400 with 6/58 risk (10.3%). V7 matched 51/400 with 7/58 risk (12.1%). None met the planned 10% screen here. The primary study cannot be claimed from this rehearsal.

## How the proposed router works

[Policy](policy.py) takes public observations of two freely generated SQL candidates. The actions at this stage are release the original draft or abstain. The router cannot repair a draft or save either call. The experiment makes no claim that this combination is a first in the literature. Execution consistency has precedents including [SQLPrompt](https://arxiv.org/abs/2311.02883).

1. Require informative execution agreement and stability across two visible row perturbations. Withhold ineligible drafts even if the batch underfills.
2. Rank eligible drafts within the batch by four signals. Use the existing priority, logistic score, archived TabPFN probability and a lexicographic preference for fewer syntax conflicts followed by more probe changes. Assign tied observations their average rank.
3. Remove each signal in turn and use the worst remaining sum of ranks. Minimize this value, then the full rank sum, then the seeded digest. This limits dependence on a single favorable signal. It does not make correlated signals independent.
4. Take one draft from each represented database in this order before considering second drafts, and repeat up to the ceiling of 15% of the batch. Within a single database this leaves the worst-deletion ordering unchanged.

For example, ranks (1, 2, 2, 9) and (4, 4, 4, 4) sum to 14 and 16. Removing the strongest endorsement leaves 13 and 12. The second draft moves ahead. The implementation doubles ranks to represent half ties exactly.

The mean-rank control removes steps 3 and 4. Worst deletion removes only step 4. On pooled BIRD each control matched 66/70 and V7 matched 65/70. On the Spider extension, adding breadth to worst deletion raised databases served from 27 to 30 at 27/30 matches. Priority served 23 with 28/30 matches. Equal breadth costs accuracy in some settings. Report both outcomes and choose the objective before evaluating another panel.

## Reproduce

Use Python 3.14 and [the pinned environment](../../requirements-replay.txt). Public checks verify arithmetic and agreement with the archived baselines. Only the private replay can recompute the selections.

```powershell
python -m experiments.v5.check_report
python -m experiments.v6.check
python -m experiments.v7.check
python -m unittest tests.research.test_v7
python export_dashboard.py runtime-dashboard.html
```

The following commands assume a private project root with the original V3–V5 runtime, scores, observations, training records, grades and BIRD databases and probes. They write only a new private decision file. Preserve the printed digest before opening archived grades. The digest checks file continuity. It cannot restore prospective blindness to previous results.

```powershell
$archive = Read-Host 'Private project root'
New-Item -ItemType Directory -Path runtime -Force | Out-Null
python -m experiments.v6.intake $archive
python -m experiments.v7.replay freeze $archive runtime/v7-choices.json
$seal = Read-Host 'Retained decision digest'
python -m experiments.v7.replay score $archive runtime/v7-choices.json --seal $seal
```

Compare the panels with the public JSON. Local inventory counts can vary with the files staged. Never publish the private choices or individual model predictions.
