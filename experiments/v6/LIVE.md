# Choosing how to answer registered SQL tasks

26 December 2026 · Local engineering diagnostic · [Study design for unseen families](PLAN.md)

**Use the model-free search for the 12 registered tasks.** On this workload it verified 24 of 24 requests with a p95 decision time of 19.74 ms. The registry contains six operations per synthetic schema. This approach needs a finite set of supported operations and a trusted way to check each answer. The results describe two passes over the same questions. They cannot establish performance on new schemas or unrestricted text-to-SQL.

## Run it

Use Python 3.11+ and SQLite 3.37+ for the catalog CLI. From the project root, run the commands below. The first runs offline. The second needs Ollama with both pinned Qwen builds already installed. No model downloads occur.

```powershell
python -m experiments.v6.catalog_route course.one support.latest
python -m experiments.v6.catalog_route --live --model qwen2:7b course.one support.latest
```

The first request asks for learners missing exactly one required skill. The search checks all six course operations. Only the operation that counts missing required skills and compares the count with one passes. It returns a checked SELECT. A tie, failed verification or a late result produces a null answer. An unknown task is rejected at the CLI. In live mode the model sees six operation labels and the question, chooses one digit or abstains, then the selected SQL is checked. There is no model retry or fallback to search.

## Selection versus search

The [catalog run](../../results/router_v6/catalog.json) used a pinned Qwen2 7B model on Windows with Ollama 0.40.9. One warm-up generation took 69.50 seconds before measurement. The model selector always ran before the search on each task. Search used no model calls and checked six candidates instead of one. This comparison changes both resources.

| Method | Calls | Candidates | Verified | Wrong | Withheld | Coverage | Observed risk | p50 ms | p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Model selects an operation | 24 | 24 | 16 | 0 | 8 | 66.7% | 0/16 | 177.52 | 255.34 |
| Search all operations | 0 | 144 | 24 | 0 | 0 | 100% | 0/24 | 10.23 | 19.74 |

The same four tasks failed to produce an eligible model selection on both passes. These were balanced payments, reopened tickets, one-way routes and exactly one missing skill. All decisions, including abstentions, finished within two seconds after warm-up. The measured risk is conditional on the releases. Zero observed failures does not certify a risk threshold.

## Paired one-call check

Both strategies use the same Qwen2 model and server. The order alternates by task and reverses on the second pass. Each side pays one generation per request, with up to 160 tokens for a full SQL draft and five for an operation index. A single startup decode is separate. The operation selector receives a hand-authored library, so any benefit is attributable to the complete method. This is a follow-up diagnostic on familiar tasks.

The [paired run](../../results/router_v6/paired.json) started with a 34.65-second warm-up. The model made 48 measured calls, 24 per strategy. The p95 includes time spent checking candidates, even when an answer was withheld.

| Method | Verified | Wrong | Withheld | Coverage | Observed risk | Within 2 s | p50 ms | p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Full SQL | 0 | 0 | 24 | 0% | Undefined | 20/24 | 1,461.84 | 2,425.38 |
| Operation selection | 16 | 0 | 8 | 66.7% | 0/16 | 24/24 | 129.01 | 161.25 |

All 20 timely full SQL candidates failed public checks. Of four late drafts, one passed the strict gate but missed the cutoff. It remained withheld. The selector gained 16 verified releases. Eight questions remained withheld across the two passes, covering the same four tasks as the first selection run. This experiment does not justify applying these templates to other schemas.

## Did generating only a condition help?

In the [original paired run](../../results/router_v6/live.json), Qwen2 and Qwen3 each saw all 12 tasks twice under both prompts, totaling 96 calls. The shorter prompt asks for a WHERE condition. A deterministic wrapper supplies the outer query. The original prompt asks for the complete query. The table applies three release policies to the same generated drafts.

| Policy | Prompt | Verified | Wrong | Withheld | Coverage | Observed risk | Decisions within 2 s |
|---|---|---:|---:|---:|---:|---:|---:|
| Public | Full | 5 | 1 | 42 | 12.5% | 1/6 | 37/48 |
| Public | Condition | 2 | 2 | 44 | 8.3% | 2/4 | 38/48 |
| Strict | Full | 5 | 0 | 43 | 10.4% | 0/5 | 37/48 |
| Strict | Condition | 2 | 0 | 46 | 4.2% | 0/2 | 38/48 |
| Strict and timely | Full | 2 | 0 | 46 | 4.2% | 0/2 | 37/48 |
| Strict and timely | Condition | 2 | 0 | 46 | 4.2% | 0/2 | 38/48 |

With public checks alone the condition prompt lost three verified releases and added two incorrect ones. Both prompts verified the same two timely strict releases. Retain the full-query prompt as the default in the experimental live CLI. Empty preloads took 44.25 and 73.86 seconds. The first real requests still took 69.94 and 145.22 seconds. Excluding the first pair for each model leaves 37/46 timely full-query decisions and 36/46 timely condition decisions. The interactive CLI now runs a real warm-up decode. The collection script preserves the original preload for reproducibility.

## Scope and reproducibility

Public verification checks four registered fixtures. Strict verification adds eight stress fixtures. The separate grader checks 48 reserved fixtures plus 48 further stress fixtures per released SQL, with early stopping on failure. The operation and warm paired studies also check 96 fixtures containing signed IDs. These synthetic checks share task definitions. They cannot substitute for independent semantic judgments. No reserved outcomes appear in model prompts or selection logic.

The two-second cutoff suppresses late SQL. During measurement a longer transport timeout allows late decisions to be counted. Times cover a sequential decision through verification and exclude offline grading, server startup, HTTP admission and production queueing. They cannot establish a hard response deadline. The registered path is an opt-in CLI. Studio, the API, existing replay policies and all frozen Spider outcomes are unchanged.

Use the pinned replay environment from the [reproduction guide](../../docs/REPRODUCE.md) to check the aggregates offline. Live reruns require the pinned models, exclusive available loopback ports and fresh output paths. Keep the decision logs private. Never reuse them to fit a policy on these test outcomes.

```powershell
python -m experiments.v6.check
python -m unittest tests.core.test_v6_live tests.research.test_v6

New-Item -ItemType Directory -Force runtime/v6
python -m experiments.v6.collect_live runtime/v6/drafts.jsonl
python -m experiments.v6.grade_live runtime/v6/drafts.jsonl runtime/v6/drafts.json
python -m experiments.v6.catalog_route --benchmark runtime/v6/catalog.jsonl
python -m experiments.v6.grade_catalog runtime/v6/catalog.jsonl runtime/v6/catalog.json
python -m experiments.v6.paired runtime/v6/paired.jsonl
python -m experiments.v6.paired runtime/v6/paired.jsonl --grade runtime/v6/paired.json
```

Grading reads a completed collection and checks pair order and budget. The public aggregate checker verifies totals and transition counts and reruns the planning simulation. Reproducing individual grades requires the private logs or fresh inference. Hardware, inference runtime and load can change both timings and generated outputs.
