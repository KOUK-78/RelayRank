# RelayRank

**V8 external pilot** · [View results and reproduction steps](experiments/v8/RESULTS.md). A three-selector vote matched 2/4 releases on two new schemas and 4/5 on a same-schema follow-up. All 40 Restaurants questions were withheld. V8 missed its 5% risk target. Studio separates these 240 new generation attempts from historical replay. The default router is unchanged.

**New in Studio** · Open **SQL routing research** on the overview to compare [V7 and its controls](experiments/v7/RESULTS.md), [measured V6 runs](experiments/v6/LIVE.md) and [the prospective design](experiments/v6/PLAN.md). On 400 archived BIRD questions in batches of 40, logistic regression matched 52 of 58 releases, V7 matched 51 and both priority and TabPFN matched 50. These ten batches came from three databases. The independent 200-family study is pending.

**When is a second SQL draft worth the call?** RelayRank runs candidate queries against small SQLite databases, shows which checks fail and decides whether to trust the draft, revise it, switch models or abstain.

[![Python 3.11+ for CLI](https://img.shields.io/badge/CLI-Python%203.11%2B-265D91)](#quick-start)
[![SQLite 3.37+](https://img.shields.io/badge/SQLite-3.37%2B-146C78)](#quick-start)
[![100 Spider schemas](https://img.shields.io/badge/Spider-100%20schemas-5846A2)](experiments/v5/RESULTS.md)
[![MIT for original code](https://img.shields.io/badge/Code-MIT-25634D)](LICENSE)
[![Replay workflow](https://img.shields.io/badge/CI-replay%20workflow-364454?logo=githubactions&logoColor=white)](.github/workflows/replay.yml)

[Quick start](#quick-start) · [Studio](#open-studio) · [Architecture](docs/ARCHITECTURE.md) · [Evidence](#what-the-study-found) · [Reproduction](docs/REPRODUCE.md) · [Release notes](RELEASE.md)

![RelayRank Studio showing a SQL routing trace and verification results](docs/studio-overview.png)

**Try the comparison.** Select Guided repair and switch from **Strict gate** to **Public only**. The replay releases seven answers instead of four. The three additional answers all fail their independent checks. Switch the chart to **Model calls** to see that both configurations used the same 45 calls. The research journal contains the separate 100-schema study.

## Fast path for the registered SQL catalog

Run `python -m experiments.v6.catalog_route course.one support.latest` from the repository root. The local search tests six schema-specific operations per question, returns SQL only for a unique timely pass and uses no model calls. Add `--live` to have a pinned Qwen model pick one operation instead. These paths support 12 registered tasks on six synthetic schemas. See [measured results and limitations](experiments/v6/LIVE.md).

The [new study design](experiments/v6/PLAN.md) separates model-call budgets, families and grading. Its power calculations are simulations. The previous 100-schema study remains the latest completed external comparison.

## What happens under load?

The [concurrency test and ranking audit](docs/VALIDATION.md) cover two separate questions. Across 720 local HTTP replays, all decisions stayed within budget. On the additional Spider databases, priority and TabPFN shared just 12 of 30 releases. Changing only the ordering of tied scores could move priority from 26 to 29 matches. These checks use recorded inputs.

In a separate [live one-call test](docs/VALIDATION.md#live-local-generation), only 37 of 48 decisions finished within two seconds. Four of six public passes survived the independent fixture audit. Treat this as a local diagnostic on repeated synthetic tasks. The Spider comparison uses different policies and two calls per question.

## Quick start

From the extracted project folder or the root of the candidate branch, run these commands with Python 3.11+ and SQLite 3.37+. The demo replays recorded responses using the standard library. It works offline without a GPU, API key or model download.

```powershell
python main.py --calls 1
python main.py --calls 2
```

Both runs ask which students never submitted assignment 3. The first draft looks for a submission on another assignment. A student who submitted both 3 and 4 exposes the error.

| Call limit | Expected state | Explanation |
|---|---|---|
| 1 | `ABSTAINED` | The draft fails the mixed and duplicate cases. |
| 2 | `ACCEPTED` | The alternate model uses `NOT EXISTS`. All four public fixtures pass. |

Fixture success is limited evidence. A different database can still expose an error.

## Open Studio

Tested with Python 3.14 on Windows. Use PowerShell at the repository root.

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-replay.txt
& $py deploy.py --smoke
.\Start_RelayRank.cmd
```

Expect `Clean deployment smoke passed`. Open [Studio](http://127.0.0.1:8794/) and try **Playground**. Compare **One-call limit**, **Successful repair** and **Gate failure**. In **Research journal**, select **Two waves · 100 Spider schemas** and **Additional 50**. The authenticated API listens on port 8765. Stop both services with Ctrl+C. See [deployment and operations](docs/guides/WEEK4.md) for Docker Compose, API access and monitoring.

## How the playground routes a request

```mermaid
flowchart TD
    A["Registered task and call budget"] --> B["Draft SQL"]
    B --> C["Run public SQLite checks"]
    C --> D{"Policy decision"}
    D -->|Trust| E["Check release requirements"]
    D -->|Revise or switch| F["Use the remaining call"]
    F --> G["Check replacement SQL"]
    G --> E
    D -->|Abstain| H["Withhold SQL"]
    E -->|Pass within budget| I["Return candidate"]
    E -->|Fail or expire| H
```

The [architecture guide](docs/ARCHITECTURE.md) separates the college CLI, Studio playground and two-call research study. They use different task sets and decision policies.

## What the study found

**The prospective comparison did not establish a TabPFN advantage.** Each policy saw the same Qwen2 draft and independent Qwen3 opinion. It could return the draft or abstain. A release counted as a match only when it agreed with the reference on the original database and both reserved variants.

| Policy | Earlier 50 schemas | Additional 50 schemas | Risk on additional schemas |
|---|---:|---:|---:|
| V3 priority rule | 26/30 | 28/30 | 6.67% |
| Compact-result rule | 25/30 | 27/30 | 10.00% |
| Logistic regression | 25/30 | 25/30 | 16.67% |
| TabPFN v2 | 29/30 | 27/30 | 10.00% |
| V5 hybrid | 28/30 | 27/30 | 10.00% |

Fractions are **matches / releases**. Each wave used four questions per database, 200 questions and 30 releases at this quota. Only the additional 50 schemas tested the frozen V5 plan prospectively. V5 missed its target of fewer failures than TabPFN and risk strictly below 10%. All four Holm-adjusted p-values were 1.00. At the broader agreement quota TabPFN made exactly the same choices as agreement on all 400 questions.

This is a selected sample from Spider training data. It cannot establish semantic correctness, official benchmark accuracy or deployment safety. V5 remains experimental.

[Study plan](experiments/v5/PLAN.md) · [Error analysis and paired comparisons](experiments/v5/RESULTS.md) · [Aggregate results](results/router_v5/report.json) · [History](PROJECT_HISTORY.md)

## Verify the evidence

Use the environment created above. Neither command requires private data or a TabPFN checkpoint.

```powershell
& $py -m experiments.v5.check_report
& $py -m unittest discover -v
```

The report check recomputes counts, rates, paired tests and intervals from database summaries. Follow the [reproduction guide](docs/REPRODUCE.md) for the exact scope and troubleshooting steps. Run `python export_dashboard.py runtime-dashboard.html` to build the interactive overview with a standalone replay explorer. Successful Windows workflow runs save this report as the `relayrank-replay` artifact for 14 days.

## Repository map

| Area | Entry points |
|---|---|
| CLI and API | [main.py](main.py), [engine.py](engine.py), [api.py](api.py), [OpenAPI](openapi.json) |
| Studio | [studio.py](studio.py), [relay.py](relay.py), [web assets](web/), [launcher](Start_RelayRank.cmd) |
| Experiments | [V5](experiments/v5/), [historical studies](docs/studies/), [reports](results/) |
| Tests | [Core](tests/core/), [research](tests/research/), [browser](tests/web/), [CI](.github/workflows/replay.yml) |
| Learning | [Guides](docs/guides/), [practice sessions](LESSONS.md), [research journal](RESEARCH_LOG.md) |

Older protocols and scripts retain their root paths because the stored fingerprints depend on them. See [contributing](CONTRIBUTING.md) for how to add a new study without changing historical evidence.

## Citation and license

Use [CITATION.cff](CITATION.cff) for software credit. The [MIT license](LICENSE) covers original software and its documentation. See [NOTICE.md](NOTICE.md) for dataset, recording and third-party exclusions.
