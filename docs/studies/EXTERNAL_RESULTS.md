# When a second SQL model helps

An exploratory transfer study on Spider 1.0 and BIRD development questions, 23 December 2026.

**Fallback increased the number of matched answers from 68 to 78. It also increased mismatches from 71 to 102.** On this panel it cost 53 extra calls, of which 10 produced new matches, 31 produced mismatches and 12 produced no releasable result. For an analyst reviewing suggested SQL, showing both candidates can be useful. For unattended execution, neither fallback nor agreement established a sufficiently reliable check.

## Scope of this run

The public development questions, supplied BIRD evidence and reference SQL are external. We could read the question records, but the original SQLite downloads timed out. We therefore used approximate schema cards and scripted synthetic values, chosen using the questions, for every execution. These numbers cannot be compared to official evaluation scores. We did not submit to a leaderboard.

For each benchmark we selected 24 questions in each of four databases, for 96 questions total. The study used 384 local calls with two models on the same 192 prompts, including two empty Qwen2 outputs. Qwen3 did not see Qwen2's answer. The measured policies share these calls. Adding up all the policy cost columns would count the same generation multiple times. See [the selection and disclosure protocol](../../EXTERNAL_PROTOCOL.md) and [the panel](../../results/external/panel.json).

Each model alone releases a query only if it executes on all four public instances under the read-only limits. The fixed Qwen3 fallback in `study.choose` switches when the Qwen2 query fails to execute. Agreement requires both candidates to return equal bags across the four instances with at least one change between instances. It selects Qwen2's SQL. This is a research adapter for arbitrary output shapes. The earlier registered-ID synthesizer needs 24 labeled examples per task and a reviewed parent mapping. It could not be applied unchanged to this input.

The scorer ran each reference on 24 new draws. A match requires equal widths and equal outputs on every draw. Outer ORDER BY requires row order. Otherwise a multiset comparison preserves duplicates. Columns keep their positions, NULL is distinct from zero and floating-point values are rounded to eight places. Time-sensitive expressions use a fixed December 2026 clock. Statements face a four-million-instruction progress limit and a 4,096-row cap. Release decisions were stored before comparing model outputs with the reference results.

## Primary outcomes

M is the number of matching releases. D is the number of releases that disagreed or failed during grading. H is the number withheld. Coverage is (M+D)/96. Yield is M/96. Risk here measures disagreement D/(M+D), not the probability of a user-visible error.

| Questions | Policy | M | D | H | Coverage | Yield | Risk | Calls |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Spider | Qwen2 | 53 | 31 | 12 | 87.5% | 55.2% | 36.9% | 96 |
| Spider | Qwen3 | 51 | 44 | 1 | 99.0% | 53.1% | 46.3% | 96 |
| Spider | Fallback | 55 | 41 | 0 | 100% | 57.3% | 42.7% | 108 |
| Spider | Agreement | 38 | 6 | 52 | 45.8% | 39.6% | 13.6% | 192 |
| BIRD | Qwen2 | 15 | 40 | 41 | 57.3% | 15.6% | 72.7% | 96 |
| BIRD | Qwen3 | 26 | 48 | 22 | 77.1% | 27.1% | 64.9% | 96 |
| BIRD | Fallback | 23 | 61 | 12 | 87.5% | 24.0% | 72.6% | 137 |
| BIRD | Agreement | 10 | 2 | 84 | 12.5% | 10.4% | 16.7% | 192 |

The best observed yield on BIRD came from Qwen3 alone. Agreement gave lower mismatch rates on both samples but spent two calls on every question and withheld 136 of 192 answers. Under a simple utility of one per match and a penalty per mismatch, ignoring call cost, fallback beats Qwen2 on the combined panel only when the penalty is below 10/31. Real error costs need to be set by the application.

## Where the comparison breaks down

- Four Spider and six BIRD reference queries produced constant results across all audit draws. Restricting attention to varying references gives 51/92 and 23/90 matches for fallback, and 38/92 and 10/90 for agreement.
- A post-hoc diagnostic accepts any single output-column permutation that works for every draw of a task. It recovers three Spider agreement cases, rows 49, 50 and 73, and none in BIRD. The primary comparison keeps its original scoring. See [column sensitivity](../../results/external/sensitivity.json).
- Spider row 47 asks for the youngest dog. Its reference orders every pet by age. A query filtering for dogs can therefore disagree on a generated database in which the youngest animal is a cat. No label was changed.
- Only eight schemas were used. Paraphrases and instances within a family are related. The models may have seen benchmark examples in pretraining. Approximate schema fields, generated distributions, arbitrary ties, missing field values and database-specific conventions can distort both directions. The earlier 50/64 result on labeled synthetic tasks measures a different setting.

## Reproduction

The [per-task outcomes](../../results/external/outcomes.csv) and [report](../../results/external/report.json) contain no benchmark questions or reference queries. With Python 3.11+ and SQLite 3.37+, the public checks validate the frozen sources, all 192 task identities, the routing costs, the row counts and the aggregates. They do not regenerate the private predictions.

```powershell
python external_eval.py check
python -m unittest tests.research.test_external -v
```

For fresh inference, use the corresponding [Spider](https://yale-lily.github.io/spider) and [BIRD](https://bird-bench.github.io/) dev JSON releases in `..\work\datasets\spider\dev.json` and `..\work\datasets\bird\dev.json`. The exact source mirrors are in the protocol. The inputs must match the committed hashes. A changed annotation, row order or prompt must be identified and versioned separately. This run used Python 3.14.8, SQLite 3.50.4 and the local Ollama tags `qwen2:7b` and `qwen3:8b` with pinned digests. The collector requires those models to be installed. Budget 384 local generations. Use a new private directory for a new study.

```powershell
$run = '..\work\external-reproduction'
python external_inputs.py prepare $run --spider ..\work\datasets\spider\dev.json --bird ..\work\datasets\bird\dev.json
python external_eval.py validate-refs $run
python external_inputs.py collect $run
python external_eval.py seal $run
python external_eval.py grade $run
python external_sensitivity.py $run
python external_export.py $run ..\work\private-scoring
```

The export writes aligned, released-only predictions, references and an index recording every withheld task. It does not run the [Spider evaluator](https://github.com/taoyds/test-suite-sql-eval) or [BIRD evaluator](https://github.com/AlibabaResearch/DAMO-ConvAI/blob/main/bird/README.md). Evaluate only in an isolated benchmark environment using the matching database release. Record the scorer revision, SQL dialect, timeouts and tie handling. Keep the original 96-question denominator for verified yield and report abstentions separately. Running a scorer on releases alone measures conditional accuracy. A subset regrade would still be a development pilot.
