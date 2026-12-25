# Concurrent replay and cutoff sensitivity

25 December 2026 · [Setup](REPRODUCE.md) · [Study design](../experiments/v5/PLAN.md)

## Do concurrent requests change the answer?

Run from the project root after installing `requirements-replay.txt`. No credentials, GPU, public endpoint or persistent database are needed.

```powershell
python load_replay.py --clients 1 4 8 --cycles 80
python -m unittest tests.core.test_load_replay tests.research.test_cutoff
python -m experiments.cutoff_audit
```

Each client waits for a response before sending the next request. A barrier starts clients together after warm-up. The authenticated loopback endpoint runs on temporary ports with four replay slots. Each level submits 80 cycles of the three [recorded scenarios](../results/release/week4.json). The one-call case must withhold an unsuccessful draft. The two-call repair must release the exact checked SQL. A failed gate must withhold the answer. For every successful request the harness checks the complete trace, action, limit, gate and answer against recorded expectations.

| Clients | Completed / sent | Releases | Withheld | p50 ms | p95 ms | p99 ms | Completed/s |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 240/240 | 80 | 160 | 2.468 | 2.941 | 3.142 | 397.71 |
| 4 | 240/240 | 80 | 160 | 10.573 | 12.103 | 13.149 | 375.26 |
| 8 | 240/240 | 80 | 160 | 19.936 | 22.436 | 23.553 | 395.32 |

[Recorded run](../results/load_replay/windows.json) on Windows, Python 3.14.8. No client timed out or received a rejection. Each level lasted under a second. The workload excludes model generation and repeats three examples. It cannot establish sustained throughput, production latency or general SQL accuracy. Reported timings are nearest-rank percentiles of completed requests, including client-side validation. Throughput counts valid releases and abstentions. HTTP 429 counts separately. An entirely rejected run, timeout, unexpected response or mismatch fails the command. CI runs a short functional check without a machine-specific time threshold. The controlled saturation test in `tests/core/test_week4.py` holds all four slots and verifies HTTP 429 and recovery.

## Live local generation

Use an idle machine with both pinned Qwen builds already installed, Ollama and the project Python environment. The script starts an isolated loopback server with one model resident at a time. Each output path must be new.

```powershell
python load_live.py first-run.json --timeout 120
python load_live.py extended-run.json --timeout 360
```

Each model receives two passes over 12 synthetic tasks, one call per task. The public gate requires four passing fixtures. The separate audit checks 48 additional fixtures per release. Timings include prompt construction, local generation and public verification. They exclude offline audit, HTTP admission and queueing. The deadline column counts completed decisions including abstentions.

The [first run](../results/load_live/first.json) stopped after 25 attempts. Qwen2 completed 24 calls. Qwen3 timed out on its first call at the 120-second setting. The [second run](../results/load_live/extended.json) used a fresh server and a 360-second timeout, Windows, Ollama 0.40.9 and a laptop RTX 4060. Both runs used the recorded model digests. No automatic retries were made.

| Model | First call | p95 after first | Within 2 s | Public passes | Passed audit |
|---|---:|---:|---:|---:|---:|
| Qwen2 7B | 97.12 s | 2.045 s | 21/24 | 1 | 1 |
| Qwen3 8B | 150.06 s | 2.408 s | 16/24 | 5 | 3 |

Across 48 calls, 37 completed within two seconds. Two of six public passes failed the audit. The measured 33.3% selective risk applies only to this public-only gate on repeated synthetic tasks. This is a sequential diagnostic, separate from strict replay and the fixed two-call Spider comparison. Avoid a hard two-second promise even with the first call excluded.

### Queue behavior

The v1 service has one worker and up to eight waiting jobs. It removes expired waiters at admission, status, health, metrics, cancellation and dispatch. Expiration is checked on access, so a quiet queue can retain an expired record until the next check. Cancellation removes pending work without adding executor jobs. The active slot stays occupied until its worker returns. The [dispatch tests](../tests/core/test_dispatch.py) simulate a blocked generation, saturation, eight expired waiters, ten cancellations and recovery after a worker error.

## Does the one-match lead survive the tie order?

This post hoc calculation uses the [additional 200 Spider questions](../experiments/v5/RESULTS.md). All policies received 400 charged attempts and made 30 releases, leaving 170 withheld per policy. No grade was missing among these releases. Each policy can only return the first draft.

| Policy | Shared with TabPFN | Matches | Mismatches | Risk | Possible matches under ties |
|---|---:|---:|---:|---:|---:|
| Priority | 12 | 28 | 2 | 6.67% | 26–29 |
| TabPFN | 30 | 27 | 3 | 10.00% | 27 |
| Hybrid | 26 | 27 | 3 | 10.00% | 27 |
| Logistic | 19 | 25 | 5 | 16.67% | 25 |
| Compact | 10 | 27 | 3 | 10.00% | 24–30 |

The priority rule fixed 19 matches above the boundary. Ten of 24 tied items filled the remaining slots. With 21 matches and three failures in the group, at least seven selected items must match and at most ten can match. That gives 26–29. The observed 28 used the original deterministic hash order. Across equally likely ten-item subsets, 62.94% exceed 27, 31.13% tie and 5.93% fall below. These percentages describe possible orderings on the same data. They cannot predict future performance.

[Aggregate inputs](../results/cutoff_audit/cutoffs.json) reproduce the combinatorics. They cannot verify individual reference judgments. This diagnostic leaves the four planned tests and all frozen grades unchanged. The next study should freeze one primary comparison, group related schemas, specify tie handling before scoring and use independent adjudication.

## Could the hybrid comparison reach statistical significance?

Run `python -m experiments.overlap_limit` with NumPy. This post hoc check uses the aggregate overlap and the 50 recorded database counts. Of 30 answers per policy, 26 were identical. Exactly four databases had one more hybrid release and four had one more TabPFN release. This accounts for all eight exclusive questions, each in a different database. With the same binary grade for any shared draft, shared answers cancel.

Enumerating the 256 possible assignments of match or mismatch to these eight questions gives a minimum unadjusted two-sided sign-flip p-value of 0.125. For example, if all four hybrid-only answers matched and none of the four TabPFN-only answers matched, two of 16 sign combinations would be as extreme. Even that result could not reach 0.05. The observed raw p-value was 1.00. This bound applies only to this contrast conditional on the actual selections. It says nothing about equivalence. A future design should model decision overlap and family dependence before choosing sample size.
