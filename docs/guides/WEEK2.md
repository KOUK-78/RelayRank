# Week 2 · Deciding when to spend a second call

After a failed SQL draft, the router can ask the original model to repair it, switch to the other model, or give Qwen3 a failing public example. A cost-sensitive router can also stop. The key question is whether a learned choice beats a fixed target on an unseen schema.

## Start here

On the development machine, open [Week 2](http://127.0.0.1:8794/#ranking). For a new installation follow [the setup guide](WEEK1.md). To learn SQL, Python loops and verification first, use [the seven beginner lessons](../../LESSONS.md).

The original experiment and follow-up use different databases. Keep their metrics separate. Everything below uses archived generations. All commands run from the RelayRank directory, with Python 3.11+ and SQLite 3.37+. Only Studio and the full HTTP tests require the packages in requirements.txt.

```powershell
python study.py
python rank.py
python relay.py --task support.latest --first qwen3:8b --policy rpc --strict
python relay.py --task support.latest --first qwen3:8b --policy ridge --strict
python week2.py --check
python -m unittest discover -v
python mastery.py
```

The last three commands should print "Evidence matches." and two passing test summaries. Use `python week2.py --write` only when intentionally regenerating the saved results. The full result includes a [machine-readable report](../../results/week2.json) and [per-start CSV](../../results/week2_runs.csv).

## Day 8. Compute all three metrics

The original draft-only rule has 2 verified, 1 wrong and 21 withheld across 24 starts. It verifies 2/24 = 8.3% of starts. Coverage is (2 + 1)/24 = 12.5%. Selective risk is 1/(2 + 1) = 33.3% of released answers.

Always switching after a failed public check produces 3 verified, 2 wrong and 19 withheld. The corresponding fractions are 3/24 = 12.5%, 5/24 = 20.8% and 2/5 = 40%. A rule that withholds all 24 has 0% coverage and undefined risk because there are no released queries to grade.

## Day 9. Count the requests

Twelve questions times two starting models produce 24 starts. Three drafts pass the public fixtures. There are 21 opportunities to revise. An attempted revision costs a call even when its answer is rejected. The original rules produce the following counts.

| Rule | Verified | Wrong | Withheld | Calls | Model changes |
|---|---:|---:|---:|---:|---:|
| Draft only | 2 | 1 | 21 | 24 | 0 |
| Same-model repair | 2 | 1 | 21 | 45 | 0 |
| Switch | 3 | 2 | 19 | 45 | 21 |
| Always revise with Qwen2 | 2 | 1 | 21 | 45 | 10 |
| Always revise with Qwen3 | 3 | 2 | 19 | 45 | 11 |

For each revision rule, 24 + 21 = 45 calls. Changing a model can also require loading weights. The saved prompts were grouped by model, so they cannot tell us what an interactive switch costs. The collection used 72 initial responses and 21 guided responses to provide alternatives for replay. The separate college pilot adds 18 records.

## Day 10. Rank three actions

The supplied screenshot for *Training-Free Label Ranking with Tabular Foundation Models* describes pairwise comparison and label-wise regression. This implementation uses logistic and regularized linear models trained on the pilot. It is a project adaptation. There is no TabPFN result in this release.

In the synthetic `example.json`, row a prefers repair over switch. Row f lists only verify_more and creates no pair. For verify_more against repair the training rows are a, c, e and g. The two other pairs use three and four observations. Running `python rank.py` gives these approximate votes.

| Action | Calculation | Total |
|---|---|---:|
| Verify more | 0.93091 + 0.89196 | 1.82288 |
| Repair | (1 − 0.93091) + 0.99154 | 1.06063 |
| Switch | (1 − 0.89196) + (1 − 0.99154) | 0.11650 |

The three totals add to three before rounding. The example uses strict orders. The SQL router instead observes outcomes for repair, switch and diagnostic feedback. A verified outcome beats withholding, and withholding beats an incorrect release under the default penalty. A measured tie contributes 0.5. An unobserved comparison contributes no training row. When an entire pair is absent, its display estimate defaults to 0.5 and the support field stays zero. An action with no pair evidence cannot be selected.

In Studio choose Day 10 and press **Run ranked replay**. The event log shows 17 training starts for the support fold. Guided feedback gets 1.1064 votes, same-model repair gets 0.9543, and switching gets 0.9393. Qwen3 receives a failing public example. The revised query passes all four public and eight extra checks. The vote is a relative preference and cannot be read as a probability of correctness.

## Day 11. Follow one training step

Start with feature rows [1, 7] and [3, 7] and binary targets 0 and 1. Compute means [2, 7]. The first population standard deviation is 1. Replace the zero scale for the constant column with 1. After adding an intercept, the rows are [1, −1, 0] and [1, 1, 0].

Weights start at zero. The sigmoid is 1/(1 + exp(−z)). Both predictions start at 0.5. Errors are 0.5 and −0.5. The first slope's mean gradient is (0.5 × −1 + −0.5 × 1)/2 = −0.5. With step size 1/3, weights become [0, 1/6, 0]. The probability for [3, 7] becomes 0.54157048. The constant column cannot cause division by zero.

The solver runs 300 full-batch steps with an L2 penalty of 0.02 on slopes. The regression alternative estimates per-action reward with a squared-error loss. It subtracts the estimated time charge and withholds when no feasible revision has positive net utility. The pairwise ranker enforces time limits and ranks by relative wins, independent of a per-second price.

## Day 12. Exclude an entire family

Hold out support.latest and support.reopened for both starting models. From the remaining 20 starts, three drafts already pass and require no learned revision decision. The 17 training starts are shown under Day 12. Each row contains only a source flag, invalid-result flag, count of failed public checks and number of schema tables, plus training labels in a separate field. For the held-out Qwen3 ticket example the input is [1, 0, 2, 2].

The support labels are excluded before computing any grades or fitting feature scales. A regression test instruments both training paths for all six families. The audit is allowed to see the evaluated candidate only after the serving decision. The held-out families share training rows across folds, so do not treat these as independent replications.

## Day 13. Check the posterior by hand

For inventory.high starting with Qwen2, five outside-family mismatches match the source and failure category. Four pairs withheld both candidates. One pair withheld the repair and verified the switch. Add 1/9 to each cell, giving total mass 6. Divide each adjusted count by 6.

| Repair outcome versus switch outcome | Verified | Withheld | Wrong |
|---|---:|---:|---:|
| Verified | 1/54 | 1/54 | 1/54 |
| Withheld | 10/54 | 37/54 | 1/54 |
| Wrong | 1/54 | 1/54 | 1/54 |

At rewards +1 for verified, zero for withheld and −2 for wrong, repair has expected utility (3 − 2 × 3)/54 = −1/18. Switch has (12 − 2 × 3)/54 = 1/9. Stopping earns zero. The cautious policy switches at zero time cost. The code checks these fractions against the posterior function.

## Day 14. Compare two prices

Use the original audit, no extra gate, the same inventory.high draft and a hypothetical four seconds for repair and eight seconds for switch. The chosen prices are illustrative. They are in reward units per second.

| Price | Policy | Action on this draft | Verified | Wrong | Withheld | Calls across 24 starts |
|---:|---|---|---:|---:|---:|---:|
| 0 | Cautious | Switch, wrong release | 2 | 2 | 20 | 26 |
| 0.02 | Cautious | Stop | 2 | 1 | 21 | 24 |
| 0 | Fixed switch | Switch, wrong release | 3 | 2 | 19 | 45 |
| 0.02 | Fixed switch | Switch, wrong release | 3 | 2 | 19 | 45 |

At 0.02 the switch utility falls to 1/9 − 0.16 = −0.0489, and the repair utility falls to −1/18 − 0.08 = −0.1356. Stopping wins. The fixed policy does not respond to the price. This sensitivity example explains a choice. It cannot establish real latency savings.

```powershell
python relay.py --task inventory.high --first qwen2:7b --policy cautious --repair-s 4 --switch-s 8 --price 0
python relay.py --task inventory.high --first qwen2:7b --policy cautious --repair-s 4 --switch-s 8 --price 0.02
```

## Follow-up experiment and handoff

See [the portfolio brief](PORTFOLIO.md) for the final comparison on a different audit distribution. The fixed guided policy remains the recommended demo. Keep the new rankers as testable alternatives until an independent experiment supports a change.
