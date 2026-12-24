# RelayRank engineering review

**Ready for a local portfolio demo.** The key remaining product risk is low coverage on unfamiliar schemas. The [Week 4 release](docs/guides/WEEK4.md) includes a combined launcher, measured ranker optimization, authenticated API metrics, restart tests and an interactive comparison. Shared production deployment remains unverified.

RelayRank helps a developer decide whether to use a second model call after a SQL draft fails. The system can repair the query, switch models, supply one failed public example, or withhold the answer. It operates on registered synthetic tasks with known answers. An arbitrary production question rarely comes with those answers. That gap defines the product boundary.

## What I would challenge in an interview

### 1 · Most requests still end without a usable answer

**High priority.** On 24 earlier starts the guided policy with the extra gate verified four answers, released zero known wrong answers and withheld 20. Both policies withheld all four starts on the new library family. A statement like “zero error rate” hides how few answers reached the user. With zero releases, selective risk is undefined.

**Evidence.** Inspect `results/week3.json` under `feedback.comparison`, `library.summary` and `post_hoc_only`. In `holdout.py`, the exact ordered ID list is part of the contract. Both overdue drafts omitted ORDER BY. The first failing gate expected [13, 79] and received [79, 13]. Sorting the output matched all 60 fixtures for each overdue draft in a separate analysis. Even deduplicating and sorting the best completed-borrowing result matched 26 of 60.

**Next change.** Define whether a client consumes a query or a list of IDs. For a query, require ascending SQL and test with shuffled insertion orders. For a set-valued endpoint, explicitly declare canonicalization, validate type and completeness first, and log raw and normalized outcomes. Preserve order for tasks where rank carries meaning. Freeze the revised rule before collecting new tasks.

### 2 · The ranking signal is extremely sparse

**High priority.** `tabular.pair_data` leaves one to four decisive observations per fold and action pair. In the course fold, repair versus switch has 16 ties and two decisive examples. Two of 18 comparisons have a single class. Learned preferences are fragile under these conditions. The six family folds share training cases.

**Decision.** Use guided Qwen3 with strict checks for the demonstration if verified coverage is the priority. Choose a single draft when the call limit is one. Keep the learned router experimental. TabPFN needs a genuine checkpoint run on identical inputs. The integration tests alone cannot support a model-quality claim.

| Earlier replay, strict verification | Verified / 24 | Wrong | Withheld | Calls | Coverage | Risk among releases |
|---|---:|---:|---:|---:|---:|---:|
| Draft only | 2 | 0 | 22 | 24 | 8.3% | 0/2 |
| Ridge | 3 | 0 | 21 | 39 | 12.5% | 0/3 |
| Binary logistic ranking | 3 | 0 | 21 | 45 | 12.5% | 0/3 |
| Guided Qwen3 | 4 | 0 | 20 | 45 | 16.7% | 0/4 |

A cost-sensitive customer may prefer the draft. Guided correction used 21 extra calls for two additional verified answers. With a reward of one per verification and equal wrong-release counts, the break-even incremental cost is 2/21, about 0.095 reward units per call. This threshold applies only to the table above. It is a choice of utility, independent of the model provider's actual prices.

**Acceptance test.** Register fresh families before evaluation, collect each eligible branch with a common starting draft and count missing branches separately. Compare against fixed guidance at a matched call budget. Publish per-family utility differences, uncertainty across families, coverage, risk and calls. Do not tune on the final audit. Require a gain on untouched families before claiming an improvement.

### 3 · Deployment needs a source of verification

**High priority.** `verify_sql.public` and `stress.py` use domain-specific expectations. A general text-to-SQL agent has no such oracle by default. Keep the initial customer scope narrow.

**Practical product.** Target analytics teams maintaining recurring reports. They supply a read-only schema, representative synthetic tables and assertions about expected IDs. A reviewer confirms those assertions before the system accepts a report. An unknown schema or a task without tests should return a clear unsupported status. Keep private audit rows out of prompts and training on that family.

**Pass criterion.** A test should prove that adding a new report without assertions cannot release SQL, and that private fixture values never enter a revision prompt. The pilot already tests the second property for its feedback path.

### 4 · Cost and latency need separate measurements

**Measured in Week 4.** The ranker previously ran 300 gradient steps per fit on each request. A bounded cache now retains the fitted weights and training scales. Across 528 matched local HTTP replays, p95 changed from 35.20 to 4.29 ms. All selected actions, call counts and audited results matched. The learned subset still showed a 32.37 ms p95 because the first fit has a cost. Inspect the [raw before](results/release/before_http.csv) and [after](results/release/week4_http.csv) samples.

**Remaining work.** Real cold and warm timings are separate. Eight archived model generations and two live smoke requests cannot characterize sustained throughput or tail latency. Run a longer workload with fixed residency, concurrency, and latency objectives before committing to a service target.

### 5 · Failure handling needs explicit operational boundaries

**Fixed in this release.** The offline grader could treat a missing list of checks as a pass. `study.grade` now requires the four named checks. A failed Studio history insert could leave a completed request unreachable. `studio.History` now retains a bounded in-memory failure record and withholds the result. The regression test makes SQLite read-only, polls the failed request, restores writes and verifies a subsequent run.

**Week 4 fixes.** The serving path now requires all four named public fixtures. The API defaults to strict checks after an inventory draft passed the public examples and failed fixture 2006. Four concurrent v2 evaluations are allowed and a fifth gets a retryable 429. The test suite covers recovery after saturation, malformed numeric input, runtime ownership, token rotation and shutdown.

**Residual risk.** Those failure records disappear after restart. Studio runs one episode at a time. A model request in progress may hold the worker until the call returns. For shared use, add a durable job lifecycle, cancellation that reaches the model call, per-user isolation and a sustained concurrent load test. Keep the current demo on loopback.

## What to show in a five-minute interview

Run from the extracted RelayRank directory with Python 3.11+ and SQLite 3.37+. These commands use saved outputs.

```powershell
python relay.py --task support.latest --first qwen3:8b --policy diagnostic --calls 1 --strict
python relay.py --task support.latest --first qwen3:8b --policy diagnostic --calls 2 --strict
python week3.py --check
python holdout.py
```

1. Show the first draft returning [3] instead of [1, 3]. Explain why the one-call budget forces a refusal.
2. Show the second query's two aliases. Explain how the inner maximum now uses the current ticket. Point to four public passes and the extra gate.
3. Compare the earlier 4/24 guided result with the 3/24 learned result at the same 45 calls.
4. End with the overdue ordering failure and the change you would freeze before another study.

## Résumé bullets after you can explain and reproduce the work

- Built a local SQL router with a two-call cap and compared guidance, repair and model switching across 24 recorded starts, measuring 4 verified releases with strict guidance versus 2 from drafts alone.
- Added independent checks for SQL that passed public examples, reducing observed wrong releases from 3 to 0 in the same guided replay while retaining all 4 verified answers.
- Evaluated two local models on a frozen library schema, validated reference SQL on 120 task–database combinations and traced both overdue failures to missing output ordering.

**Interview standard.** Explain why the second bullet describes this particular replay, why four starts are only a pilot and how the model choice could change under a tighter budget. Avoid claiming production scale, overall model superiority, or measured TabPFN results.
