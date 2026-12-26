# Can agreement among selectors keep risk below 5%?

26 December 2026 · [Local design](PLAN.md) · [Counts](../../results/router_v8/report.json) · [Follow-up](../../results/router_v8/followup.json)

**No.** V8 failed the observed risk target on both external batches with releases. The one-column intervention also failed to reduce errors on new questions. Keep both policies experimental. Do not advertise the retrospective unanimity result as a safety guarantee.

## Fixed policies and measured outcomes

For each question Qwen2:7b generated a fixed draft. Qwen3:8b independently answered the same prompt. Every selector pays for both calls. The [voting policy](policy.py) starts with three shortlists of informative agreements, one each for priority, logistic and TabPFN. Require agreement under two visible probes and zero lexical warnings. Keep two votes for majority and three for unanimity. The maximum is 15% rounded up. No backfilling. The original and two reserved copies determine matches for Spider and both new datasets. Historical BIRD uses one database instance per question.

| Panel | Inputs | Calls | Priority | Logistic | TabPFN | V7 | V8 | Unanimity |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Spider development | 200 | 400 | 26/30 | 25/30 | 29/30 | 27/30 | 22/24 | 7/7 |
| Spider extension | 200 | 400 | 28/30 | 25/30 | 27/30 | 27/30 | 17/19 | 5/5 |
| BIRD historical | 461 | 922 | 63/70 | 65/70 | 62/70 | 65/70 | 64/70 | 32/32 |
| Geography pilot | 40 | 80 | 3/5 | 3/5 | 3/5 | 2/4 | 2/4 | 2/4 |
| Restaurants pilot | 20 | 40 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| Geography follow-up | 40 | 80 | 4/5 | 4/5 | 4/5 | 4/5 | 4/5 | 4/5 |
| Restaurants follow-up | 20 | 40 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |

Cells show reference matches over releases. Zero releases means risk is undefined. The first three rows reuse 1,722 archived calls. Only the last four contain new generations. Their 240 shared attempts consumed 239.45 and 220.88 seconds of summed generation time for the two 60-question samples, including model loading. One follow-up output was empty. No retries were made.

| V8 panel | Matched | Wrong | Withheld | Coverage | Yield | Risk |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Retrospective pooled | 103 | 10 | 748 | 13.12% | 11.96% | 8.85% |
| External pilot | 2 | 2 | 56 | 6.67% | 3.33% | 50.00% |
| Same-schema follow-up | 4 | 1 | 55 | 8.33% | 6.67% | 20.00% |

Retrospective unanimity selected 44 of 861 questions, with all 44 matching. Even under an independent binomial assumption its exact one-sided 95% upper risk bound would be 6.58%. The panels were already seen and include only three BIRD databases. No prospective risk guarantee follows.

## What failed

At identical release counts, all three individual rankers matched 3/4 on Geography while majority matched 2/4. Both wrong drafts projected an extra column. One used state population for a question about the capital city. Requiring a single output column would remove both in hindsight. We froze that restriction and tested it on 60 further questions. All five follow-up majority releases already had one column. One draft counted rivers by country instead of by state. Every voting variant retained this mistake. The apparent change from 50% to 20% observed risk occurred across different questions. The intervention had zero effect within the second sample.

The pilot used one new question per selected query group. The follow-up used 40 other Geography groups and 20 distinct Restaurants questions, 16 of which came from previously used groups. No normalized question was repeated. The original data release contains an invalid Restaurants foreign key. We kept the original intact, translated the ID reference to RESTAURANT_ID, removed corresponding restaurant and location IDs together in copies and checked for new unmatched records. Each panel had one unavailable Restaurants reference, always withheld. The first exceeded the 4,096-row cap with 9,171 rows. With no Restaurants coverage there is no evidence of reliable service on that schema.

## Reproduction

The public check needs Python 3.11 or later. Run `python -m experiments.v8.check`. For the suite use Python 3.14 with [the replay environment](../../requirements-replay.txt) and run `python -m unittest tests.research.test_v8`. The dashboard exposes the counts under **SQL routing research**.

To regenerate privately use the four files named in [collect.py](collect.py) from the [pinned Michigan data revision](https://github.com/jkkummerfeld/text2sql-data/tree/5050bad2309a93636ea4788d3660c9202bf11e0e/data), the archived V3–V5 runtime and data, Ollama 0.40.9 with the digests in the original smoke record, and Python 3.12 with TabPFN 2.0.9 and its V2 classifier checkpoint. Use two empty private directories outside the repository. Never rerun against the recorded sample to choose a new threshold. The following is a reproduction procedure for an independent installation.

```powershell
$archive = Read-Host 'Private project root with V3 through V5 inputs'
$pilot = Read-Host 'Private directory containing the four pinned files'
$next = Read-Host 'Empty private follow-up directory'
$pfn = Read-Host 'Path to the separate Python 3.12 executable for TabPFN'
python -m experiments.v8.collect prepare $pilot $archive
python -m experiments.v8.observe variants $pilot
python -m experiments.v8.collect collect $pilot
python -m experiments.v8.observe observe $pilot
& $pfn -m experiments.v8.pfn $pilot $archive
python -m experiments.v8.evaluate freeze $pilot $archive
$seal = Read-Host 'Decision digest retained before grading'
python -m experiments.v8.evaluate score $pilot $archive $seal

Copy-Item "$pilot\*.sqlite","$pilot\geography.json","$pilot\restaurants.json" -Destination $next
python -m experiments.v8.followup sample $next $pilot $archive
python -m experiments.v8.collect collect $next
python -m experiments.v8.observe observe $next
& $pfn -m experiments.v8.pfn $next $archive
python -m experiments.v8.followup lock $next
$second = Read-Host 'Follow-up decision digest retained before grading'
python -m experiments.v8.followup score $next $second
```

These are small external pilots with local decision locks. They cannot replace the [V6 design](../v6/PLAN.md). Preserve the unseen-family requirement for that work. The next study should vary the data relationships that make shared mistakes observable and include a minimum coverage requirement for each domain.
