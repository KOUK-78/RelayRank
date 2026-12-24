# RelayRank technical interview workbook

**Start with the failure.** A SQL query can run cleanly and still answer the wrong question. Explain the first wrong result, the decision to spend another call, and exactly what a passing result means.

Answer each question aloud before checking the example. Score 0 for a miss, 1 for a partial answer and 2 for a complete answer with evidence. Aim for 20 out of 24 with no zero on questions 3, 4 or 5.

## 1. Project pitch · 60 s

**What does RelayRank do, and why spend a second model call at all?**

“RelayRank helps decide whether generated SQL is safe to return on a controlled benchmark. Each request gets at most two model calls. I noticed that a query can find the right rows but include duplicate or unregistered IDs. A small SQL rewrite can correct that when the task explicitly asks for a set of registered IDs. In a 40-start pilot it verified 18 answers, but checking negative and zero IDs exposed three failures. I added a test that renames IDs while preserving relationships. With the same extra checks, the rewrite verified 15 starts versus seven for raw SQL, using 61 calls versus 75. That result is specific to synthetic tasks, so the next test is on independently authored schemas.”

Use first person only for work you performed or can demonstrate. Be clear about what was implemented with assistance, which decisions you made, and which results you reproduced.

*Scoring cue* — A concrete failure, the call limit, a measured outcome and its scope.

## 2. SQL debugging · 180 s

**Ticket 1 closed at sequence 4 and reopened at 9. Write SQL for every ticket whose latest update is closed. What goes wrong if you filter first?**

Given `tickets(id)` and `updates(seq, ticket_id, closed)`, return registered tickets whose latest update is closed. A higher sequence number indicates a later event. Assume sequence numbers are unique.

```sql
SELECT t.id
FROM tickets AS t
JOIN updates AS u ON u.ticket_id = t.id
WHERE u.seq = (
    SELECT MAX(v.seq)
    FROM updates AS v
    WHERE v.ticket_id = t.id
)
AND u.closed = 1
ORDER BY t.id;
```

**Dry run.** Tickets 1, 2 and 3 are registered. Ticket 1 has events (4, closed) and (9, open). Ticket 2 has (5, closed). Ticket 3 has none. The latest events are 9 and 5. Only ticket 2 qualifies. Filtering to closed events inside the subquery incorrectly revives event 4. A global LIMIT 1 can lose other qualifying tickets.

**Scaling follow-up.** In a realistic database, test an index on `(ticket_id, seq)` and compare actual query plans. If sequence numbers can tie, agree on a deterministic secondary key before choosing a winner.

*Scoring cue* — Correlate by ticket, find the latest event across every status, then filter.

## 3. Release checks · 90 s

**When does the system stop, and how can a query pass the public examples and still be withheld?**

Each attempted generation consumes a call. The public checks may inform a revision. The eight gate cases can only authorize release or withhold it. The 48 audit databases grade released SQL after the decision. No gate or audit example enters the next prompt. An audit failure counts as a wrong release even though the gate passed.

For the follow-up, eight signed-ID checks and 24 public ID rotations run after the original gate. Failure at any gate withholds the query. The separate 96-case follow-up audit is available only to the evaluator. Each accepted answer has to pass all 96 cases to count as verified.

*Scoring cue* — Separate public feedback, terminal gates and offline scoring.

## 4. ML evaluation · 100 s

**How would you prevent data leakage when learning whether to repair, switch or abstain?**

Keep both models and all tasks for the target schema together. Remove that schema before creating training labels, computing normalization parameters or choosing hyperparameters. Score only signals available before the revision, such as the source model, budget and public failure category. A missing action pair supplies no preference label. A pair of observed abstentions is a genuine tie.

Compare the learned router with a draft-only policy and a fixed Qwen3 revision on identical starts. A ranking win alone cannot tell you whether both alternatives are worse than abstaining. Record wrong releases and cost alongside wins. The registered-ID experiment isolates a deterministic rewrite and gives no evidence of an improvement in the learned router.

*Scoring cue* — Group by schema before label creation, fit inside each fold and respect decision time.

## 5. Metrics · 90 s

**The raw policy released nine answers from 40 starts and two failed the audit. Compute coverage, verified yield and selective risk. What if nothing was released?**

**Raw policy.** Coverage = 9 / 40 = 22.5%. Verified yield = 7 / 40 = 17.5%. Selective risk = 2 / 9 = 22.2%. If the system withholds everything, coverage and yield are zero and selective risk is undefined.

**Uncertainty.** Even with independent, identically distributed releases, the one-sided 95% upper bound for zero errors among 15 is 1 − 0.05^(1/15), about 18.1%. The actual starts share tasks and schemas, so this is an sample-size illustration.

*Scoring cue* — Correct denominators, empty denominator handling and uncertainty.

## 6. Decision theory · 90 s

**A call costs 0.05. It verifies with probability 0.30 and releases a wrong query with probability 0.15. Wrong answers cost twice the reward of a correct one. Should the router call?**

With rewards of +1 for verified, −2 for wrong and 0 for withheld, expected incremental utility is 0.30 − 2 × 0.15 − 0.05 = −0.05. Abstaining earns zero, so stop. The break-even verification probability is 0.35 at this fixed error rate. A positive score cannot override an exhausted budget or deadline.

*Scoring cue* — Compute utility relative to withholding and describe the hard budget.

## 7. System design · 180 s

**Size the service for 20 requests per second at 1.8 calls per request and two seconds per call. How do you handle a burst?**

At 20 requests per second × 1.8 calls per request, the service needs 36 model calls per second. Two seconds of occupied time implies 72 busy call slots on average. At 75% target utilization, budget 96 equivalent slots before accounting for batching, memory, bursts and tail latency. These are hypothetical interview numbers. A slot measures concurrency. Several slots may share a GPU.

Put authentication, admission control and a bounded queue ahead of the model workers. Keep model queues separate when load times differ. Run the synthetic verifier in isolated workers. Track queue wait, time to first token, generation time, verification time, end-to-end p95, rejection rate, calls per request and the audit outcomes by schema. A replay latency measurement omits live inference.

*Scoring cue* — Translate throughput into concurrency. Give headroom, queue limits and observability.

## 8. Reliability · 90 s

**The first generation consumed nearly the entire deadline. What should the system do about retries and late results?**

Set a monotonic deadline at admission. Reserve verification time, cap each model timeout to the remaining time and count a timed-out attempt. Cancel queued work where supported. Withhold if the caller’s deadline expires, even if a late result arrives. Use an idempotency key for client retries and bound the lifetime of cached responses. Test a slow first call and prove there is no third attempt.

*Scoring cue* — Propagate remaining time, bound retries, stop late releases and handle cancellation.

## 9. Ablation · 120 s

**How would you isolate the benefit of the registered-ID rewrite from the effect of a stricter verifier?**

Use all 40 task–model starts and the same recorded candidates. On the primary audit, the raw policy gave 7 verified, 2 wrong, 31 withheld and 75 calls. Distinct ordered IDs gave 10 verified, 2 wrong, 28 withheld and 74 calls. Registered IDs gave 18 verified, 0 wrong, 22 withheld and 61 calls. The evaluator still compares exact ordered outputs.

**Same stricter gates.** The follow-up counts were 7, 10 and 15 verified. Each policy had zero wrong releases. Ten schemas share one parent–child structure. Present this as a narrow experiment.

**Counterexample.** If only ticket 2 qualifies and a draft returns registered ticket 1, intersecting with tickets preserves 1. The verifier must reject it. Applying this transformation to top-k rankings or meaningful duplicate rows could destroy the answer.

*Scoring cue* — Hold candidates, checks and budget fixed. Compare all three rules on the same starts.

## 10. Live coding · 180 s

**Write a function returning sorted unique integer IDs that belong to the registry. Test booleans, zero, duplicates and missing values. What is its complexity?**

```python
def registered_ids(registry, predicted):
    valid = {x for x in registry if type(x) is int}
    return sorted({x for x in predicted
                   if type(x) is int and x in valid})

assert registered_ids([1, 2, 7], [7, 2, 7, 99, None, True]) == [2, 7]
assert registered_ids([0, -1], [0, -1, 0]) == [-1, 0]
assert registered_ids([], [3]) == []
assert registered_ids([1], [True, 1.0, '1']) == []
```

For n registered rows, m outputs and k accepted unique IDs, expected time is O(n + m + k log k), with O(n + k) auxiliary space. Python treats True as equal to 1, so the exact integer check matters here. This exercise assumes typed integer inputs. In RelayRank the transformation produces a new SQL statement and the checker compares unmodified query results with the oracle.

*Scoring cue* — Use exact integer checks and a set. Separate the exercise from the SQL verifier.

## 11. Research defense · 120 s

**The primary audit found zero errors in 18 releases. Why did you choose a setting that released only 15?**

**Counterexample.** A query used `COALESCE(stop_id, 0) != 0` to reject missing stops. It also discarded registered stop 0. The first generator sampled IDs from 2 to 95, so the problem stayed hidden. With signed IDs, three registered-policy releases failed. Eight extra random cases caught two, and rotating each registered position through zero and negative keys caught the third.

The follow-up retained 15 verified, 0 wrong and 25 withheld on 40 starts with 96 audit seeds per task. Two transit seeds produced the same database. It used the same model outputs. Because those failures inspired the guard, the result is exploratory. For the next test, freeze the rules and use independently authored schemas with fresh generations.

*Scoring cue* — Identify the distribution shift. Explain the failure, repair and remaining uncertainty.

## 12. Behavioral · 90 s

**Tell me about a time evidence changed an engineering decision. What did you personally do, and how did you verify it?**

**Situation.** The initial audit looked clean. **Task.** Check whether an integer key’s value could change an answer when only membership mattered. **Action.** Inspect SQL, try signed IDs and rotate every key position through a known set. **Result.** Three queries were withheld. The revised comparison still verified eight more starts than raw SQL at the same gates and used 14 fewer calls. Describe the parts you implemented or validated yourself and give credit for assistance.

*Scoring cue* — Give the starting assumption, evidence, engineering change and a measurable limitation.

# A 45-minute mock interview

Spend 3 minutes on the pitch, 8 on the SQL query, 8 on the coding exercise, 10 on design and failure handling, 10 on evaluation, and 6 on the hardest objection and your own questions. Repeat only the questions you missed before your next full run.

# Demo from the repository

Use Python 3.11+ and SQLite 3.37+. The three commands replay previously collected SQL without a model server.

```powershell
python robust_replay.py --task parcel.late --budget 1
python robust_replay.py --task parcel.late --budget 2
python robust_replay.py --task transit.transfer --source qwen2:7b
```

The first answer is withheld. The second releases a revised query. The third reaches `rename_withheld`. Explain why the final guard can reject a plausible SQL statement even when a model call remains.

# Résumé bullet

Evaluated a two-call SQL router across 40 paired starts on 10 synthetic schemas. With identical ID checks, a registered-ID rewrite raised verified yield from 17.5% to 37.5% and cut replayed calls from 75 to 61, with no observed errors among 15 releases.

# Questions for the interviewer

- When your system abstains, what is the user’s fallback, and how do you measure its cost?
- How do you sample production failures for evaluation without leaking them into the next benchmark?
