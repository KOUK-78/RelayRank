# Week 3 · When does another model call help?

**Decision.** Keep the strict verification gate for the demo. Guided correction produced the most verified releases on the earlier cases. The new library pilot withheld every answer under both policies. The first issue to address is how the SQL produces unique IDs in the required order.

## Run the evidence

Use the RelayRank directory, Python 3.11+ and SQLite 3.37+. Replay uses the standard library and recorded local generations. The full suite also needs `requirements.txt`. Install NumPy to include the classifier interface test. Node 18+ runs the offline browser logic test.

```powershell
python week3.py --check
python holdout.py
python ablation.py
python -m unittest discover -v
python mastery.py
python week2.py --check
python coach.py --html RelayRank_Practice.html
node tests/web/test_practice.cjs RelayRank_Practice.html
```

Look for `Week 3 evidence matches.` in the first command. The report in `results/week3.json` includes the raw comparison table, candidate queries, post-hoc diagnostics, and the normalized SHA-256 of the new log. The existing freeze predates the six new model records. Preserve both if you start a new study.

## Use the course

Open the practice HTML offline. Select a day, reconstruct the function from shuffled statements, answer the question and download the standalone Python exercise. The browser counts a lesson when its reference sequence and quiz have both passed. It never executes arbitrary Python. Browser progress depends on local storage and can disappear if you move the file or clear browser data.

To write code directly in the project, run `python coach.py 1`. Edit `solve` in `runtime/lessons/day01.py`, then run `python coach.py 1 --check`. The command runs your own local file, gives it 15 seconds, and asks a question after the cases pass. A second invocation preserves your changes. Choose any day from 1 through 21. Running `python coach.py` lists the topics.

**Day 1 dry run.** Three checks passed and one failed. With one attempt spent and a two-attempt limit the next action is SWITCH. At the limit the same evidence produces ABSTAIN. Only four successful checks qualify for ACCEPT in this simplified exercise. The full strict service then applies an extra gate.

## Day 15 · Attention

For a single scalar query `q = 1` and keys `[0, ln(2), ln(4)]`, the dot products divided by √1 give the same three numbers. Exponentiating yields `[1, 2, 4]`, so the weights are `[1/7, 2/7, 4/7]`. With values `[0, 1, 1]` the weighted sum is `6/7`. Changing the last value to zero gives `2/7`. The 4/7 decrease comes entirely from the changed value. This is an illustration of attention, independent of the TabPFN experiment.

## Day 16 · Pairwise ranking

Screenshot entry 16, *Training-Free Label Ranking with Tabular Foundation Models*, motivates comparing actions by pairs. Mapping these to repair, switch and guided correction is a RelayRank design choice. The screenshot does not establish a benefit on SQL.

In each of six folds, exclude the target family before constructing labels. Use only the starting model flag, invalid result flag, failed check count and table count. Compare each observed pair by reward, with verified worth 1, a withheld answer 0 and a wrong release −2. A strict win for the first action gives a target of 1, a loss gives 0. Count missing pairs separately. Omit observed ties for both binary backends. Week 2's fractional RPC method gave those ties half a vote.

| Array | Meaning | Shape | Course fold, repair vs switch |
|---|---|---|---|
| X | Training features | n × 4 | 2 × 4 |
| y | Strict preference | n | 2 |
| Q | Unseen failed drafts | m × 4 | 3 × 4 |
| predict_proba(Q) | Class probabilities | m × 2 | 3 × 2 expected |

The adapter calls `fit(X, y)` and finds the probability column corresponding to class 1 explicitly. It validates finite values, column order and row sums. A probability p gives one action p votes and the other 1 − p. Unseen pairs split a vote. One-class pairs use a constant. Tied vote totals follow the fixed action order. Passing drafts bypass the ranker.

The 21 failed starts produced 18 fold/pair combinations, 16 eligible for binary fitting and two constant fallbacks. Only one to four strict preference rows survived per comparison. With strict verification, logistic ranking released 3 verified answers out of 24. There is too little evidence to choose a more complex model confidently.

### Optional TabPFN run

The current run had NumPy, with no TabPFN package, PyTorch or local model checkpoint. Package index access failed in this environment. The adapter tests use a small controlled classifier to check the call contract. No TabPFN accuracy, throughput or ranking win has been measured.

The separate environment below uses the project's optional TabPFN 9.0.0 pin. It requires package access and a compatible, authorized local classification checkpoint. Keep the original checkpoint filename because the package uses it to infer the model version. See [Prior Labs' offline setup](https://github.com/PriorLabs/TabPFN#how-do-i-use-tabpfn-offline) and [the package release](https://pypi.org/project/tabpfn/9.0.0/).

```powershell
python tabular.py --logistic
python -m venv .venv-tabpfn
$py = ".\.venv-tabpfn\Scripts\python.exe"
& $py -m pip install -r requirements-tabpfn.txt
$env:RELAY_TABPFN_CHECKPOINT = (Resolve-Path -LiteralPath (Read-Host "Local classifier checkpoint path")).Path
New-Item -ItemType Directory -Force -Path runtime | Out-Null
& $py tabular.py | Out-File -Encoding utf8 runtime\tabpfn.json
if ($LASTEXITCODE -ne 0) { throw "No TabPFN result. Inspect runtime\tabpfn.json and terminal errors." }
& $py -m pip freeze | Out-File -Encoding utf8 runtime\tabpfn-environment.txt
(Get-Content runtime\tabpfn.json -Raw | ConvertFrom-Json).results.strict_replay.metrics
```

Without the optional prerequisites, `python tabular.py` reports availability, prints `"predictions": null` and exits with code 2. The model run records package version and checkpoint digest. Compare its `strict_replay.metrics` with `binary_logistic.strict_replay.metrics`. Keep test settings unchanged. `rank.py --backend tabpfn` operates on the smaller example file.

## Days 17 and 18 · Inspect the mistakes

The draft on `support.latest` returned `[3]` when the edge example expected `[1, 3]`. Its inner condition `ticket_id = updates.ticket_id` referred twice to the inner table. The revision used separate aliases and `u2.ticket_id = u.ticket_id` to compute a maximum per ticket. Public passes changed from 2/4 to 4/4 and the extra gate passed. The correction prompt included one failed public example. The gate and audit databases stayed private.

The following rows come from replay on 24 earlier starts. Each release was evaluated on 48 separate audit databases. Coverage counts all releases divided by starts. Risk counts wrong releases divided by releases.

| Policy | Verified | Wrong | Withheld | Calls | Coverage | Risk |
|---|---:|---:|---:|---:|---:|---:|
| Draft with strict gate | 2 | 0 | 22 | 24 | 8.3% | 0/2 |
| Guided with public checks | 4 | 3 | 17 | 45 | 29.2% | 3/7 |
| Guided with strict gate | 4 | 0 | 20 | 45 | 16.7% | 0/4 |
| Binary logistic with strict gate | 3 | 0 | 21 | 45 | 12.5% | 0/3 |

Two additional databases expose weaknesses in SQL that passed all four public checks. The inventory query picked the second distinct stock level globally and returned `[2]`. Each category needed its own second level, including ties, giving `[2, 4, 5]`. For routes, the input contained unregistered endpoints 99 and 88. The answer should have been empty. The query returned `[3, 88]`. The new fixtures live in `week3.counterexamples` outside the historic benchmark.

## Day 19 · Why paired observations matter

Use V for verified, A for abstain and W for wrong. For this example alone, their rewards are +1, 0 and −1. Compare three aligned observations `(V,V), (A,A), (W,W)` with `(V,A), (A,V), (W,W)`. Both actions have the same marginal counts and zero expected reward. One extra label can still change the best choice.

This example passes the three unit masses directly to `decision`. It skips the smoothing used in Day 13. After one more observation the total mass becomes four. A verified outcome makes that action worth 1/4, while stopping always earns zero. In the aligned case a verification appears with probability 1/3, giving an expected gain of 1/12. In the second case it appears on either side with probability 2/3, giving 1/6. Over 12 future uses at two seconds per audit, the priorities are 0.5 and 1 reward unit per audit second.

## Days 20 and 21 · Frozen library pilot

The new domain covers overdue books and members with completed borrowing. Each task has four public fixtures, eight extra gate fixtures and 48 audit fixtures. Independent Python logic and reference SQL agreed on all 120 task and database combinations. These are checks on the evaluator. The model sample size is four starts from two questions in one family.

We fixed the protocol, prompt fingerprints, model digests, options, fixtures and reward before collection in commit `0f1d1fb`. Two local models produced four drafts and two eligible corrections. The two policy rows below reuse drafts. The data collection consumed six requests in total.

| Policy | Verified | Wrong | Withheld | Coverage | Risk | Calls | Mean utility |
|---|---:|---:|---:|---:|---|---:|---:|
| Draft only | 0 | 0 | 4 | 0% | Undefined | 4 | 0 |
| Guided correction | 0 | 0 | 4 | 0% | Undefined | 6 | −0.025 |

Two fresh calls cost 0.05 each under the chosen utility. Dividing −0.10 by four starts gives −0.025. This pilot missed the success criterion. Neither policy released any SQL, so neither has an estimable error rate among releases.

### What failed

Both overdue drafts passed the public fixtures. Gate 101 required `[13, 79]` and got `[79, 13]`. Neither query included ORDER BY. Gate failures ended those runs, as planned. The completed-borrowing drafts failed public checks. One referred to a nonexistent loan ID. Another accepted members who also had open loans. One revision returned a duplicated ID. Neither revision passed all four public fixtures.

After scoring, a separate diagnostic compared raw rows, sorted rows and sorted distinct rows. Sorting each overdue answer raised fixture agreement from 42/60 to 60/60. Even with sorting and deduplication, the best completed-borrowing candidate matched only 26/60. The diagnostic rejects truncated outputs and never promotes a response. This is a hypothesis for a new study. The original scores and decision rules remain fixed.

The log digest, with line endings normalized to LF, is `0327994ee39876360b31b7deabf89f040566de49b316ae0a398d0f6032af7098`. A changed protocol needs a new file and an untouched test family. Treat the library family as development data from now on.
