# Research history

These studies answer different questions. Their success rates use different denominators and should be read separately.

| Stage | Design and finding |
|---|---|
| Local replay | [Early experiments](RESEARCH.md) compare routing, verification and call budgets on controlled tasks. A successful fixture check can still miss an error. |
| Contract checks | [Signed IDs and labeled examples](docs/studies/RELATION_STUDY.md) exposed assumptions about identifiers, multiplicity and joins. |
| External pilot | [192 questions](docs/studies/EXTERNAL_RESULTS.md) used generated SQLite rows. See [the routing analysis](ROUTING_RESULTS.md) for the later 96-question comparison. |
| Original database study | [The release study](docs/studies/RELEASE_RESULTS.md) used 3,130 charged generations. The learned selector withheld all evaluation answers. [The TabPFN v2 replay](docs/studies/ROUTER_V2_RESULTS.md) then compared rankers on the same panel. |
| Historical transfer | [873 further tasks](ROUTER_V3_RESULTS.md) showed that TabPFN duplicated agreement at matched release counts. The [authored probes](SCHEMA_PROBE.md) illustrated sensitivity to the database contents. |
| Wave 1 | [50 Spider databases](docs/studies/ROUTER_V4_RESULTS.md) informed the V5 design. V4 matched 27 of 30 releases and missed its strict risk target. One interrupted opinion was charged without a retry. |
| Wave 2 | [50 additional databases](experiments/v5/RESULTS.md) tested the predefined hybrid and four paired comparisons. Risk was 10% at 15% coverage, with no statistically significant advantage. |

## 24 December 2026 · Release candidate

The release separates offline application checks, aggregate statistical replay and private data collection. It preserves the original study plans, the negative results and the fitted-policy limitations. The [reproduction guide](docs/REPRODUCE.md) describes which claims can be checked with the files included here.

## 25 December 2026 · Interactive policy comparison

The redesigned Studio overview and offline report link the policy chart, outcome counts, coverage and selective risk. Each comparison uses the same archived 24 starts. For guided repair, enabling the gate kept four verified releases and removed three wrong releases without changing the 45 model calls. This is a replay of the earlier controlled study. The separate V5 grades and statistical conclusions remain unchanged. Browser tests exercise the chart, gate and policy controls on desktop and mobile. The CI workflow now packages the standalone report.

## 25 December 2026 — Concurrent replay and cutoff sensitivity

We checked whether concurrent HTTP replay changes the SQL, gate or call budget and whether the priority rule's one-match lead survives other tie orders. The [audit](docs/VALIDATION.md) reports 720 local replays at 1, 4 and 8 clients with no divergence. The separate post hoc enumeration on the additional 50 schemas found that priority could match 26–29 drafts at the same 30-answer quota. Its fixed ordering matched 28 and shared 12 releases with TabPFN. The checks used zero new model calls and preserved all primary selections. Keep the serving policy unchanged. Next, test live generation under load and evaluate a frozen comparator on new domain families.

## 25 December 2026 - Live execution, queue recovery and decision overlap

Could the two-second target hold during generation? The [local study](docs/VALIDATION.md) recorded a Qwen3 timeout on attempt 25 with a 120-second setting. A separate 360-second run completed 48 one-call decisions. Only 37 finished within two seconds, and two of six public passes failed the independent fixture audit. Keep strict checks and treat the workload as repeated synthetic tasks. A single dispatcher now removes expired and cancelled waiters before new admissions. Tests cover saturation, recovery and a worker exception.

Could the planned database-level hybrid comparison distinguish a gain? A [post hoc enumeration](experiments/overlap_limit.py) over eight exclusive questions found a minimum possible raw p-value of 0.125 across 256 assignments. The measured outcomes and original four tests remain frozen. Plan the next sample around the number of independently differing decisions.
