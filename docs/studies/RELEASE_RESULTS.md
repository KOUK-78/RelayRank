# RelayRank on held-out Spider and BIRD development databases

**24 December 2026 · Release study 1**

**Decision — keep the learned release rule out of service.** It returned no answer. The best observed disagreement rate among eligible calibration thresholds was 1 in 6, above the 10% ceiling. Exact result agreement answered about 40% of questions and got roughly one released answer in four wrong under conservative scoring. Neither policy met the operating targets on both sources.

## What was measured

The two local Qwen models generated independent SQL for 1,565 questions. The selector used 243 fitting and 153 calibration questions before evaluation on 1,169 questions from 14 disjoint databases. Each policy could return only the Qwen2 draft and paid for both generations. The execution-only control released every draft that completed within bounds. Agreement required Qwen3 to produce the same unordered result, including duplicates. The scorer checked order when the reference requested it.

These are local reference comparisons on original development databases. Two semantically different queries can return the same result on one database. Training exposure of the underlying models is unknown. This experiment did not run TabPFN, revise a draft or switch the returned model.

### Primary outcomes

| Policy and source | Released | Matches | Observed wrong | Ungradable releases | Withheld | Coverage | Match yield | Conservative risk |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Agreement, Spider | 296 | 242 | 54 | 0 | 204 | 59.20% | 48.40% | 18.24% |
| Agreement, BIRD | 168 | 105 | 60 | 3 | 501 | 25.11% | 15.70% | 37.50% |
| **Agreement, pooled** | **464** | **347** | **114** | **3** | **705** | **39.69%** | **29.68%** | **25.22%** |
| Learned, pooled | 0 | 0 | 0 | 0 | 1,169 | 0% | 0% | Undefined |
| Executable, pooled | 791 | 434 | 348 | 9 | 378 | 67.66% | 37.13% | 45.13% |

For example, agreement released 464 answers. The risk calculation charges all three missing grades as failures, giving (114 + 3) / 464. Its yield ranges from 347 / 1,169 to 350 / 1,169, or 29.68–29.94%. The execution-only yield ranges from 37.13% to 37.90%. All 1,169 questions stay in the denominator. The primary decision is unchanged under either assignment.

### Why the learned rule failed

Of 223 fitting and 150 calibration cases with usable references, 136 and 99 also had executable drafts. The latter included 66 BIRD and 33 Spider cases. Of 91 distinct threshold choices with at least six calibration releases, zero achieved at most 10% disagreement. The frozen fallback threshold of 2.0 exceeds every possible probability. Zero releases make risk undefined. Lowering the threshold after observing results would invalidate this comparison.

Even when forced to release the same number as agreement within each source in the secondary ranking analysis, the learned scores selected 223 Spider and 102 BIRD matches. Together that is 325, **22 fewer** than agreement at equal coverage. Random withholding at those counts averaged 186.47 and 74.50 across 10,000 draws. Agreement is informative, yet fails the specified reliability target.

### Paired evidence and uncertainty

The learned rule lost 347 conservative matches, prevented 114 observed mismatches, withheld three ungradable releases and shared 705 abstentions with agreement. It needed at least 24 net new matches. Its yield difference was −29.68 percentage points. A paired 10,000-draw database bootstrap gave a descriptive 95% interval of −38.12 to −21.65 points. Leaving out one database at a time gave −34.00 to −27.10 points. The shared-pattern resampling interval was −34.57 to −24.71 points across 575 distinct patterns. Learned risk was undefined in every bootstrap draw. Only four BIRD databases contributed to evaluation, so the intervals provide limited evidence about new domains.

### Separate expanded-reference audit

The [first diagnostic](../../results/study_release1/reference_audit.json) resolved 41 of 43. The [expanded diagnostic](../../results/study_release1/reference_audit_v2.json) resolved all 43. The scorer used a fixed date for DATETIME() and permitted more work per query. Of 43 references, 25 exceeded the maximum possible length of any released answer. The other 18 allowed direct result comparison. Only nine of the 43 questions had executable drafts. Agreement had released three of the nine, all on BIRD.

The [secondary results](../../results/study_release1/sensitivity.json) add one match and two disagreements for agreement, bringing it to 348 matches and 116 errors in 464 releases. Risk falls to 25.00% and yield reaches 29.77%. The executable control adds one match and eight disagreements, giving 435 matches and 356 errors. The learned rule still withholds everything. No draft, threshold, decision, split or primary score changed.

### Cost and provenance

The collector recorded 3,130 distinct model and prompt pairs. Of these, 792 were for development and 2,338 were for evaluation. Each policy is charged the same 2,338 evaluation calls. Twelve generations reached their output limit, including six evaluation calls. No call was repeated for a better answer. Total reported input and output tokens were 926,707 and 131,610. The two passes spent 3,196.47 seconds inside model calls. Across 297 device samples, GPU load averaged 84.49% and peak whole-device memory use was 5,978 MiB. These measurements exclude some warm-up time and include other applications' device activity.

See the [protocol](../../RELEASE_PROTOCOL.md), [reproduction guide](RELEASE_RUN.md), [decision commitment](../../results/study_release1/commitment.json), [calibration diagnosis](../../results/study_release1/calibration.json) and [full primary report](../../results/study_release1/report.json). All decisions were committed locally before held-out grading. The working files keep queries, predictions, grades and databases private.
