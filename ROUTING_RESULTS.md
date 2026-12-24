# When does a second SQL call help?

**Decision, 23 December 2026.** Keep the four-action router experimental. It saved 13 calls but lost six net matches against agreement. The filtered two-call policy reduced observed disagreement to 1/16 by releasing only Spider answers. Neither result establishes a reliable low-risk improvement on both datasets. The effect of TabPFN remains unknown.

## One question, two different experiments

**Strict synthetic replay.** Each fold excluded one of six schema families. The same 12 tasks, each with two starting models, produced 24 starts. Three drafts passed initial checks and the rest used a second generation. A strict release gate and an audit on 48 additional fixture databases were applied consistently. See [paired starts](results/router_v1/strict.json).

| Policy | Verified | Wrong | Withheld | SQL calls |
|---|---:|---:|---:|---:|
| Fixed repair | 2 | 0 | 22 | 45 |
| Fixed switch | 2 | 0 | 22 | 45 |
| Fixed Qwen3 continuation | 2 | 0 | 22 | 45 |
| Pairwise logistic regression | 3 | 0 | 21 | 45 |
| Qwen3 guided by a failed example | 4 | 0 | 20 | 45 |
| TabPFN | Unmeasured | — | — | — |

The guided rule retained all three logistic successes and recovered one. It also receives a different prompt. These results compare complete policies. A classifier comparison must hold candidate generation fixed. Even four independent releases with zero errors have a 52.7% one-sided 95% upper error bound. Shared tasks further limit that interpretation.

**Public development questions.** The [protocol](ROUTER_PROTOCOL.md) fixed the method before grading the additional 96 questions. Each database contributed 12 questions. The training fold contained 168 earlier questions from the seven other databases. Designers had seen all schemas. There were no repeated question IDs between panels, but 17 new records repeated prior reference SQL within the same excluded schema. This tests exclusion during fitting. It does not establish generalization to entirely new domains or unseen model pretraining data.

The original SQLite archives were unavailable. These are reference matches on generated rows using the [external evaluation conventions](EXTERNAL_PROTOCOL.md). The metric is not Spider or BIRD leaderboard accuracy. A match requires agreement on all 24 audit instances. Coverage is releases divided by questions, yield is matches divided by questions, and risk is mismatches divided by releases. Risk is undefined for an empty release set.

## New panel of 96 questions

| Policy | Match | Mismatch | Held | Coverage | Yield | Risk | Calls |
|---|---:|---:|---:|---:|---:|---:|---:|
| Draft | 41 | 32 | 23 | 76.0% | 42.7% | 43.8% | 96 |
| Always revise | 42 | 31 | 23 | 76.0% | 43.8% | 42.5% | 192 |
| Always switch | 50 | 34 | 12 | 87.5% | 52.1% | 40.5% | 192 |
| Execution fallback | 48 | 41 | 7 | 92.7% | 50.0% | 46.1% | 119 |
| Two-model agreement | 19 | 6 | 71 | 26.0% | 19.8% | 24.0% | 192 |
| Logistic choice | 49 | 34 | 13 | 86.5% | 51.0% | 41.0% | 192 |
| Filtered two-call choice | 15 | 1 | 80 | 16.7% | 15.6% | 6.25% | 192 |
| Adaptive four-action policy | 13 | 4 | 79 | 17.7% | 13.5% | 23.5% | 179 |

All methods have a two-call ceiling. Compare only the rows at 192 calls for equal realized spend. The adaptive policy spent less. The logistic choice used the same initial information and options as the planned TabPFN arm. Always switching gave one more match than logistic choice, with the same mismatch count. Do not infer superiority from that one case.

| Source | Policy | Matches | Mismatches | Held | Risk | Calls |
|---|---|---:|---:|---:|---:|---:|
| Spider | Agreement | 18 | 5 | 25 | 21.7% | 96 |
| Spider | Filtered | 15 | 1 | 32 | 6.25% | 96 |
| Spider | Adaptive | 13 | 3 | 32 | 18.75% | 93 |
| BIRD | Agreement | 1 | 1 | 46 | 50% | 96 |
| BIRD | Filtered | 0 | 0 | 48 | Undefined | 96 |
| BIRD | Adaptive | 0 | 1 | 47 | 100% | 86 |

**Target missed.** The adaptive policy needed more than 19 matches and at most 10% observed risk. Against agreement, it retained 11 matches, lost eight to withholding and added two. It withheld four mismatches but introduced two elsewhere. The 10% training criterion provides no test-time guarantee. The BIRD outcomes make deployment particularly hard to justify. All per-schema results and decisions are in [report.json](results/router_v1/report.json).

## What the algorithm learned

[adaptive_router.py](adaptive_router.py) fits three ridge logistic models to estimate the chance of a match for each action from a draft and four public execution probes. It fits a second classifier for release using the observed candidate and its agreement with the draft. These are learned scores. The action thresholds are design choices. The contribution under test is their combination under a call ceiling. A claim of first use would require a separate literature and ablation study.

1. Trust an executable, leading draft at a score of at least 0.80. Stop if all three prospects score below 0.10.
2. Otherwise purchase an independent switch when its predicted value is within 0.08 of revision or higher. In the remaining cases revise the draft. The filtered variant always takes this second step.
3. Withhold failed executions. Calibrate the release cutoff by inner schema holdouts on training records, requiring at least six releases and at most 10% observed mismatch. Withhold all if none qualify. Only the purchased answer can be considered after a follow-up.
4. Seal the choices before reading new reference outputs. The new panel logged four trust attempts, nine early abstentions, nine revisions and 74 switches. The release classifier withheld one of the four trust attempts.

**Worked example.** On `spider:149` in `car_1` the adaptive policy bought a revision. Its release score was 0.7393 against a training-derived cutoff of 0.674. It released and matched. Agreement withheld because the independent answer disagreed. The initial draft also matched, so this case illustrates a recoverable release and a wasted call.

The offline record contains 384 reused and 480 newly generated outputs for 288 questions. The 864 records cover alternative actions. Individual decisions see at most two. The cost table omits estimator training, inference, input length and probe CPU time. Nothing in this experiment changes Studio or API defaults.

## Separate follow-up on column order

After observing disagreements, [projection_study.py](projection_study.py) tried a restricted measure-first convention for two-column grouped MIN, AVG and MAX queries when the question leads with the named measure. The original agreement rule determines eligibility. The change swaps the two projected expressions before the unchanged audit. It leaves sorting, positional references and more complex SQL alone.

| Panel | Matches before → after | Mismatches before → after | Releases | Risk before → after |
|---|---:|---:|---:|---:|
| Earlier 192 | 48 → 51 | 8 → 5 | 56 | 14.29% → 8.93% |
| New 96 | 19 → 20 | 6 → 5 | 25 | 24% → 20% |

All four edits were in `pets_1`. This is post-hoc alignment with a reference convention. The underlying groups and aggregate values were unchanged. Column order can be unspecified in natural language. The [edit log](results/router_v1/projection.json) records every change separately. There is no evidence here of better BIRD accuracy or a general semantic repair. Retain the original primary results.

## Verify or reproduce

From the repository root, run this offline check with Python 3.11+ and SQLite 3.37+ after installing dependencies. The recorded run used Python 3.14.8, SQLite 3.50.4 and NumPy 2.5.4.

```powershell
python -m pip install -r requirements.txt numpy
python route_study.py check
python -m unittest tests.research.test_router_v1 -v
```

Expect 96 verified decision records per policy. This checks fingerprints, call charges, outcomes and summaries. It does not regenerate SQL. The private folder for this run contains model responses, blind inputs, training and test references and the decision seal. Those are deliberately excluded from the source bundle. See [method fingerprints](results/router_v1/method.json) and [panel manifest](results/router_v1/panel.json).

For a local reconstruction use the prior pilot directory, complete normalized source records and the pinned Ollama Qwen2 7B and Qwen3 8B digests. Use a fresh folder. Collection can resume without `--old`. A different generation trace requires a separate study record. The projection comparison requires the original recorded predictions.

```powershell
python route_collect.py ..\work\rr-recollect --old ..\work\rr-external --available ..\work\rr-available.jsonl
python route_study.py split ..\work\rr-recollect
python route_study.py decide ..\work\rr-recollect
python route_study.py grade ..\work\rr-recollect
python route_study.py check ..\work\rr-recollect
python projection_study.py ..\work\rr-route-v1
```

**TabPFN is pending.** The optional package and local classifier weights were missing. Network name resolution prevented fetching them. No proxy score was substituted. For a genuine comparison use the optional environment with `tabpfn==9.0.0`, Torch and a compatible local classifier file in `RELAY_TABPFN_CHECKPOINT`. On the private collection run the following commands.

```powershell
python -m pip install -r requirements-tabpfn.txt
python compare_tabpfn.py --checkpoint $env:RELAY_TABPFN_CHECKPOINT --output runtime/tabpfn-comparison.json
python route_study.py decide ..\work\rr-route-v1 --checkpoint $env:RELAY_TABPFN_CHECKPOINT
python route_study.py grade ..\work\rr-route-v1 --checkpoint $env:RELAY_TABPFN_CHECKPOINT
```

Inspect `pfn_report.json` for a measured status, package version, checkpoint digest and exactly 192 charged SQL calls. Compare paired outcomes with logistic, fixed switch and fixed revise before any filtering. A later run is a retrospective comparison. For confirmatory evidence freeze the thresholds and evaluation plan on new schema families, set a minimum coverage per source, and report paired uncertainty by family.
