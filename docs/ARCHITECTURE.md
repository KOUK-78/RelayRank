# RelayRank architecture

[Home](../README.md) · [Reproduce the studies](REPRODUCE.md) · [Operating guide](guides/WEEK4.md)

RelayRank has two interactive paths and a separate offline study. Choose the entry point that matches the question you want to answer.

| Path | Input | Decision | Evidence |
|---|---|---|---|
| College CLI and API | Registered college task | Execute a bounded policy | Stored attempt and check trace |
| Studio playground | Catalog task and configuration | Trust, revise, switch or abstain | Live events and optional strict verification |
| V5 study | Frozen pairs grouped into waves | Release the first draft or abstain | Per-database summaries and paired tests |

## Local application

```mermaid
flowchart TD
    cli["College CLI"] --> engine["Execution engine"]
    http["Authenticated API · 8765"] --> engine
    engine --> store["SQLite run store"]
    engine --> checks["College fixture checks"]
    ui["Browser · 8794"] --> studio["Studio server"]
    studio --> loop["Playground routing loop"]
    loop --> fixtures["Catalog checks and optional stress gate"]
    studio --> journal["Journal and study views"]
    journal --> reports["Published counts or local snapshots"]
```

[deploy.py](../deploy.py) starts the two loopback services. The [API](../api.py) uses the [engine](../engine.py) and [run store](../store.py). The [CLI](../main.py) prints the same kind of trace. The [Studio server](../studio.py) uses [relay.py](../relay.py) for playground runs. The two paths do not share a single policy implementation.

A one-call request cannot pay for a correction. With two calls, the playground may ask the first model to revise or switch to the other model. It reruns checks before returning a replacement. The strict gate can still withhold a candidate that passed the public fixtures. Timing out also withholds the answer. Recorded responses remain the default. Use only the supplied controlled tasks and databases.

## V5 evaluation boundary

```mermaid
flowchart TD
    sample["Question and schema"] --> draft["Qwen2 first draft"]
    sample --> opinion["Qwen3 independent opinion"]
    draft --> public["Original database and two visible variants"]
    opinion --> public
    public --> features["Agreement, changes, warnings and classifier scores"]
    features --> choose["Rank eligible drafts within the wave"]
    choose --> seal["Seal release or abstention decisions"]
    seal --> grade["Compare released drafts on three instances"]
    held["Reference SQL and two reserved variants"] --> grade
    grade --> report["Database counts and paired comparisons"]
```

The [panel](../experiments/v5/panel.py) uses a masked reference pattern during sampling. The mask and reference SQL stay outside [policy input](../experiments/v5/policy.py). The second SQL query supplies evidence. Only the first can be returned. Both attempts are charged, including unusable outputs.

The V5 eligibility check requires an informative result and agreement across the original and both visible copies. Two probes add up to four SQL executions per request. The priority score is the TabPFN estimate plus 0.025 per changed visible result minus 0.10 per syntax warning. A batch of 200 admits at most 30 releases. The quota couples the decisions, so this experiment does not specify a real-time service policy.

After sealing, the [grader](../experiments/v5/evaluate.py) compares the first draft against the reference on the original and two reserved variants. A single mismatch fails the task. The [statistical analysis](../experiments/v5/stats.py) uses paired differences within each database. Variants share rows and do not count as independent questions.

## Example of a shared error

For a request about customers without a credit card, suppose Ada has only a debit card and Bo has no cards. The intended result contains Ada and Bo. Two models can independently select customers with no cards and both return only Bo. If visible variants preserve the same omission, agreement still passes. This explains why the study reports reference matches and keeps an independent grading stage.

## Data boundaries

- `results/` contains checked-in evidence, including records for synthetic demonstrations and derived benchmark statistics.
- `runtime/` holds local state such as run history, credentials and learner work. The research journal uses local snapshots when present and published reports in a fresh checkout.
- `data/` and model caches stay local. Raw external questions, benchmark databases, private SQL predictions and adjudication materials are outside the distribution.
