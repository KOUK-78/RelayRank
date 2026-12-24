# RelayRank with labeled examples

## What to run

Use PowerShell in the RelayRank repository or the extracted RelayRank directory. Python 3.11+ with SQLite 3.37+ is sufficient for this study. The reference environment was Windows, Python 3.14.8 and SQLite 3.50.4. No model, credential, GPU or external database is needed for the demo or replay.

```powershell
python -c "import sys,sqlite3; print(sys.version,sqlite3.sqlite_version)"
python solve_examples.py --list
python solve_examples.py shops.balance
python solve_examples.py farms.combined
python solve_examples.py campuses.exclusive
```

The first query compares two separately computed totals. The second must return `pair_withheld` and a null answer. The last selects campuses that satisfy exactly one of two conditions. This CLI runs the deterministic 24-example search, the public checks and the appropriate gates. It consumes no model output. It supports only the reviewed question catalog. No changes were made to the Studio or API release policies.

## Which method passed?

The target was verified yield **strictly above 70%** with no observed wrong release. Wrong releases are counted against the policy even when all gate checks passed. Coverage counts every released query, including a wrong one. Selective risk is wrong divided by released, undefined at zero releases.

| Setting | Verified | Wrong | Withheld | Coverage | Risk | Charged calls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Older development set, prior guarded comparison | 15 | 0 | 25 | 37.5% | 0/15 | 61 |
| Development, registered with 24 public examples | 18 | 0 | 22 | 45.0% | 0/18 | 68 |
| Development, hybrid | 35 | 0 | 5 | 87.5% | 0/35 | 47 |
| New primary, registered | 33 | 1 | 94 | 26.6% | 1/34 | 229 |
| New primary, search with 12 examples | 96 | 0 | 32 | 75.0% | 0/96 | 0 |
| New primary, search with 24 examples | 100 | 2 | 26 | 79.7% | 2/102 | 0 |
| New primary, hybrid | 110 | 2 | 16 | 87.5% | 2/112 | 143 |
| Follow-up, registered | 32 | 1 | 95 | 25.8% | 1/33 | 229 |
| Follow-up, search with 24 examples | 100 | 0 | 28 | 78.1% | 0/100 | 0 |
| Follow-up, hybrid | 109 | 1 | 18 | 85.9% | 1/110 | 143 |

Each of the 64 new questions has two model starts. The table repeats each deterministic model-free answer for alignment. **On unique questions the follow-up search result is 50 verified, zero wrong and 14 withheld.** This includes 26/32 parallel and 24/32 chain questions. The primary 12-example search clears the aggregate target but verifies only 22/32 chain questions. Candidate selection used 12 labels in that arm and release checking still used all 24 public examples.

The new hybrid's verified yield was 110/128 = 85.94% on the primary study. It failed the error criterion. On the follow-up it turned one model-free success into a wrong release. A campus query failed to return valid output in one bounded execution. The verifier did not record the exact failure cause. The choice to recommend guarded model-free search is specific to the zero-observed-error preference. With only 50 distinct releases and shared task types, no population error bound is established.

## Data included

All study files are under `results/relations/`. All rows and entity names are synthetic. No external benchmark scores are claimed.

- `parallel_public.jsonl` contains 32 questions with two independent sets of facts about a parent. `chain_public.jsonl` contains 32 with an extra join through an intermediate record. Each line has `task`, `schema`, `instruction` and 24 `examples`. Each example contains table rows in DDL order under `data` and the ascending expected IDs under `ids`. Across both files there are 1,536 labeled task–database examples. Different tasks can share a database.
- `inputs.json` pins generators, prompts, model digests, settings and earlier inputs. `calls.jsonl` and `seal.json` preserve 128 live drafts and 108 live revisions. One completion produced no usable SQL. It remains in the denominator. `method.json` pins the search and evaluation implementation. The design was frozen before collection, the implementation before fresh scoring. Local checksums alone cannot provide third-party attestation.
- `development.json` records the earlier 40 starts separately. Four prior public examples were extended with 20 additional signed-ID examples. One expanded registered-baseline case lacked an archived revision. It was withheld and charged one draft. The two sets of 96 development audit seeds give the same totals.
- `comparison.json` and `metrics.csv` contain primary policy outcomes and summaries. `clusters.json` records paired differences grouped separately by schema and by recurring question type. The script convolves a histogram of cluster differences to get exact percentile bootstrap distributions under equal cluster sizes. Shared structures limit interpretation.
- `pair_plan.json` and `paired.json` cover the exploratory follow-up. This gate was motivated by primary failures. It varies cell values and multiplicity, giving 120 checks per schema before a new 128-database audit per schema. It never chooses replacement SQL. The new generator uses the same schema shapes and task labels. This is a stress test, not an independent replication.

## Reproduce the results

```powershell
python -m unittest tests.research.test_relations -v
python rel_collect.py --check
python rel_evaluate.py --development --check
python rel_evaluate.py --check
python rel_assets.py
python pair_gate.py --check
```

Both replay commands should end with `Every recorded result matches`. The follow-up should end with `Every guarded outcome matches`. If a check fails, compare the stored lock and Python/SQLite versions. Query planner differences can affect ordering or bounded execution. Keep sealed evidence intact.

To compare decisions, add a policy name. The primary runner accepts `raw`, `registered`, `search4`, `search8`, `search12`, `search24`, `random24` and `hybrid`. The follow-up retains five representative policies.

```powershell
python rel_evaluate.py --task farms.combined --policy search24
python pair_gate.py --task farms.combined --policy search24
python rel_evaluate.py --task parcel.late --development --budget 2
```

A pair of totals (2, 2) is the simplest counterexample to the first query. Their sum is greater than three even though neither total alone is. The gate catches this class of error. Every successful example-based run still requires trusted relationships, labeled fixtures and a reference checker. Zero model calls does not mean zero computation.

## Optional replication with local models

Install the exact local Qwen2 7B and Qwen3 8B digests in `inputs.json` before using this path. Generation uses an isolated loopback Ollama listener. No automatic downloads occur. Use a new number for each independent run. These commands write under `runtime/` and preserve the original logs.

```powershell
python rel_collect.py --replicate 1 --collect --port 21649
python rel_evaluate.py --replicate 1 --write
python rel_evaluate.py --replicate 1 --check
```

New collection results can differ. The follow-up is tied to the initial primary outputs. For confirmation, reserve externally authored tasks with genuinely different relationship structures, freeze the method before acquisition, and measure labeling time, verification overhead and total latency. No manuscript has been submitted.
