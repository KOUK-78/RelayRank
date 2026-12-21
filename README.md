# RelayRank

**When a model writes the wrong SQL, is a second call worth it?** RelayRank tests the draft against small SQLite databases, chooses whether to revise it or switch models, and withholds answers that fail the required checks. Each request gets at most two model calls.

[Try the replay](#try-the-replay) · [Watch the walkthrough](web/walkthrough.mp4) · [Compare policies](#what-the-experiment-found) · [API contract](openapi.json) · [Deployment guide](WEEK4.md)

![RelayRank Studio showing a failed SQL draft, a successful guided repair and the release decision](docs/studio-overview.png)

## Try the replay

The command-line demo uses **Python 3.11+ and SQLite 3.37+**. It runs locally with the Python standard library and recorded model outputs. No GPU, API key or model download is required.

```powershell
git clone https://github.com/KOUK-78/RelayRank.git
Set-Location RelayRank
python main.py --calls 1
python main.py --calls 2
```

Both runs ask which students never submitted assignment 3. The first draft selects rows for other assignments. That incorrectly includes a student who submitted **both** assignments 3 and 4.

| Call limit | What happens | Final state |
| --- | --- | --- |
| 1 | The mixed and duplicate cases expose the mistake. The budget is exhausted. | `ABSTAINED` |
| 2 | A second model uses `NOT EXISTS` to check each student's full submission history. All four public checks pass. | `ACCEPTED` |

This introductory example uses the college schema. The experiment below uses a separate set of six schema families.

## Explore Studio

Run these commands in Windows PowerShell from the cloned directory.

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt numpy
& $py deploy.py --smoke
.\Start_RelayRank.cmd
```

The smoke test should print `Clean deployment smoke passed`. The launcher opens [Studio](http://127.0.0.1:8794/) and starts the authenticated API on port 8765. Press **Ctrl+C** in the launcher window to stop both.

1. Choose **One-call limit** and **Run in playground**. The ticket query returns `[3]` where the check expects `[1, 3]`.
2. Choose **Successful repair**. Inspect how the revision finds the latest update for each ticket.
3. Choose **Gate failure**. The draft passes all four public checks but misses an inventory item on an extra fixture. Studio withholds the SQL.

For a standalone report, run `& $py export_dashboard.py runtime-dashboard.html` and open the resulting HTML file. It shows precomputed traces. Studio reruns the SQLite checks.

## How a decision works

```mermaid
flowchart TD
    A["Registered task and call budget"] --> B["Recorded or live SQL draft"]
    B --> C{"All four public checks pass?"}
    C -->|No| D{"Time and a call left?"}
    D -->|No| X["Withhold SQL"]
    D -->|Yes| E["Choose a routing action"]
    E -->|Stop| X
    E -->|Repair or switch| F["Test the second draft"]
    F -->|Fail| X
    F -->|Pass| G{"Release checks satisfied?"}
    C -->|Yes| G
    G -->|No| X
    G -->|Yes| H["Return SQL"]
    H -.-> I["Independent offline audit"]
```

- **Public checks** give the router feedback. A guided repair can show the model a failing example.
- **The strict release gate** tests extra fixtures before returning a result. The v2 API enables this gate by default. Only `answer` contains released SQL. The trace can include rejected drafts.
- **The independent audit** grades released SQL against 48 separate fixtures per question. Its results stay out of routing decisions. Learned policies train on other schema families.

The verifier runs bounded, read-only queries on synthetic, in-memory databases. Each supported task needs a reviewed definition of the correct output.

## What the experiment found

Twelve questions across six schema families and two starting models produced **24 distinct starts**. Replaying 11 policies with two gate settings produced 528 comparison rows. The rows reuse the same 24 starts.

| Policy | Extra gate | Verified | Wrong | Withheld | Coverage | Wrong / released | Calls |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Draft only | On | 2 | 0 | 22 | 8.3% | 0/2 | 24 |
| Pairwise logistic ranking | On | 3 | 0 | 21 | 12.5% | 0/3 | 45 |
| Utility regression | On | 3 | 0 | 21 | 12.5% | 0/3 | 39 |
| Guided repair | Off | 4 | 3 | 17 | 29.2% | 3/7 | 45 |
| **Guided repair** | **On** | **4** | **0** | **20** | **16.7%** | **0/4** | **45** |

**The extra gate caught three wrong answers** while preserving all four verified answers for guided repair. Four releases are too few to establish a reliable error rate. On the [frozen library pilot](PROTOCOL.md), guided repair withheld all four starts. Coverage was zero and the error rate among released answers was undefined.

[Per-request data](results/week2_runs.csv) · [Policy comparison](results/week2.json) · [Library results](results/week3.json)

### Replay latency and live inference

In [two matched runs](results/release/week4.json) on one Windows machine, HTTP replay p95 fell from **35.20 ms to 4.29 ms**. The action, outcome and call count matched for all 528 requests. The timer excludes model generation and offline grading. [Live Ollama timings](results/week4_live.jsonl) include the cost of generation.

The [classifier comparison](results/week4_classifier.json) records logistic fits only. The TabPFN checkpoint was unavailable, so there is no measured TabPFN score.

## Reproduce the results

Use the same PowerShell session and virtual environment as the Studio setup.

```powershell
& $py -m unittest discover -v
& $py mastery.py
& $py week2.py --check
& $py week3.py --check
& $py week4.py --folder results/release
```

These commands check the bundled evidence. The [release guide](WEEK4.md) covers fresh measurements, live model requirements, Docker Compose, metrics and the limits of a single-machine deployment.

| Explore | Start here |
| --- | --- |
| Bounded routing and SQLite verification | [Router](relay.py) · [Verifier](verify_sql.py) · [Audit fixtures](stress.py) |
| Ranking and held-out evaluation | [Rankers](rank.py) · [Training](learned.py) · [Study design](RESEARCH.md) |
| Local API and recovery | [OpenAPI](openapi.json) · [Runbook](RUNBOOK.md) · [Test workflow](.github/workflows/replay.yml) |
| Guided practice | [First steps](LESSONS.md) · [SQL exercises](WEEK1.md) · [Ranking](WEEK2.md) · [Transfer study](WEEK3.md) |
| Demonstration and limitations | [Demo script](PORTFOLIO.md) · [Engineering review](REVIEW.md) |

Generate the offline course with `python coach.py --html RelayRank_Practice.html`. Run `python coach.py 1` to start the first of 21 exercises.

## Original college experiment

<details>
<summary>Expand the college CLI walkthrough, v1 API and practice exercises</summary>

The following standalone service also defaults to port 8765. Stop the combined release first, or use its existing API and token as shown in [the release guide](WEEK4.md).

Run an SQL routing experiment from a Windows terminal, inspect each decision, then test the candidate on databases the router did not use. The code includes CLI and authenticated REST entry points. The three questions use a fixed, synthetic college schema.

## 1. Five-minute lesson

Open PowerShell in the folder containing `main.py`. The CLI uses the Python standard library. Tested with Python 3.14.8 and SQLite 3.50.4. Use Python 3.11 or newer with SQLite 3.37 or newer. All commands in this section use recorded outputs and require no network access.

```powershell
python --version
python main.py
python main.py --calls 1
python main.py --task college.both.v1
```

**First run.** The question asks for students who have never submitted assignment 3. Qwen2's SQL checks whether a row exists for a different assignment. A student who submitted both 3 and 4 passes that condition because one row contains 4. The basic dataset hides this mistake. The mixed and duplicates fixtures reveal it. RelayRank switches to Qwen3 and tests the replacement. Expect ACCEPTED and a query containing NOT EXISTS.

**Second run.** Restricting the call budget to one forces ABSTAINED when public checks fail. The program withholds invalid SQL. A completed request can be an abstention.

**Third run.** The first answer passes all four checks. Expect ACCEPTED with one generation. Inspect the model and check lines to see why the second call was unnecessary.

Recorded attempts display original generation times. The request budget in replay measures current replay wall time. Use live runs to assess actual deadlines. The archive is designed to be writable for API persistence. CLI-only demonstrations keep an in-memory database.

## 2. Read the components in execution order

| File | What to learn | What to inspect |
|---|---|---|
| main.py | Parse arguments, construct dependencies and print a trace | run_demo submits and executes the task |
| tasks.py | Represent test cases as data | FIXTURES contains expected ID lists for each of three tasks |
| models.py | Hide provider details behind a small adapter | Replay indexes a model and exact prompt hash. Live runs validate model digests |
| relay_smoke.py | Test a narrow SQL subset | check calls test_query against fresh in-memory SQLite fixtures |
| store.py and schema.sql | Transactions, state transitions, idempotency and foreign keys | Pending attempts are recorded before invoking a model |
| engine.py | Connect the model, checks, decision policy and result | Read execute first, then attempt, inspect and choose |
| rank.py and example.json | Convert partial rankings to binary comparisons | For each pair only rows containing both actions contribute |
| collect.py | Capture matched branches | Repair and switch consume the same draft and public diagnostic prompt |
| grade.py | Use separate scoring logic | Python set operations define expected results independently of candidate SQL |
| paired_study.py | Count wins, ties and missing training evidence | Withhold one question and inspect which pairwise outcomes remain |
| api.py and openapi.json | Serve requests through an authenticated loopback API | One background worker drains the local queue |
| test_relay.py | Check correctness and recovery | Tests include repeated keys, queue limits, deadline expiry and 60 policy configurations |

### Trace a single decision

The runtime receives a registered task ID. It creates one run with a deadline. Each generation belongs to a decision and each fixture result belongs to an attempt. The default policy runs extra checks on the draft. If any fail and another call is available, it sends the original draft with the base diagnostic to the alternate model. Keeping the revision prompt identical across branches permits paired comparison. The final candidate must pass all four public fixtures.

An independent pass is a separate question. The public fixtures establish limited evidence only. The larger study must include varied domains and a locked test family. The local SQL checker is for the bundled synthetic tasks. It applies SQLite authorization and resource limits. It never opens a user database or executes generated Python.

## 3. Compare the strategies

```powershell
python main.py --policy local.fixed.v1
python main.py --policy local.repair.v1
python main.py --policy local.cascade.v1
python main.py --policy local.adaptive.v1
python main.py --policy local.rpc_demo.v1
python main.py --model qwen3:8b --task college.only_three.v1
```

| Policy | Intervention |
|---|---|
| local.fixed.v1 | Check only the initial answer |
| local.repair.v1 | Force one same-model revision when a second call is permitted |
| local.cascade.v1 | Force one alternate-model revision when a second call is permitted |
| local.adaptive.v1 | Check the original first. Switch only on a failed check if the budget permits |
| local.rpc_demo.v1 | Demonstrate action ranking using the synthetic examples and the local logistic classifier |

The first four are baselines. The RPC demonstration uses hand-authored teaching rows, not a learned policy validated on the pilot. For all policies, --calls 1 disables revisions. For the live service, --model determines the first model at server startup.

### Implement the paper’s calculation by hand

```powershell
python rank.py
```

An example row has an id, x = [number of tables, base check failures, seconds left] and an observed order. An order containing only repair contributes no direct comparisons. The program builds three binary comparisons, applies a CPU logistic model, adds each pair’s two complementary votes and sorts the totals. In the sample, the expected vote counts are approximately 1.823, 1.061 and 0.116. Their sum is three. The logits are illustrative. They do not estimate success probabilities.

For optional research use, the separate `--backend tabpfn` path in rank.py requires tabpfn 9.0.0, checkpoint access, model-specific licensing and compatible PyTorch. The paper’s TabPFN backend was not run for the included pilot. The default runtime uses no such dependency.

## 4. Reproduce the measured evidence

```powershell
python relay_smoke.py
python audit.py
python grade.py
python paired_study.py
```

- smoke_results.jsonl holds the earlier single-prompt captures, and audit.py repeats the original 256-subset experiment.
- pilot.jsonl holds 18 recorded candidates from three questions, two initial models and three choices per initial state. It reuses the first initial answer per model from the earlier recording.
- grade.py excludes three public row patterns to create 253 additional database subsets per candidate. It checks an ordered column of student IDs. The sample size is three questions in one schema.
- paired_study.py should report three original, four repaired and four switched candidates passing every public and independent check. With the missing-assignment prompt held out, the remaining comparisons do not provide both classes for learning to choose repair or switch.

Keep the supplied recordings immutable for reproduction. Edited prompts have new hashes. For a fresh trial create a separate JSONL file. Keep raw evaluation outcomes away from the runtime features.

## 5. Run local inference

Live inference requires Ollama with both model digests recorded in smoke_results.jsonl. The script starts a separate loopback-only server, disables Ollama cloud features, sets one resident model and stops its own server at exit. It does not download models. A first model load may take minutes. For a port conflict add --port 21572.

```powershell
python main.py --live
python collect.py --out trial_02.jsonl
python grade.py trial_02.jsonl
```

The collection command invokes multiple models and can take several minutes. An interrupted call can resume from the same valid JSONL file. Use a new file if changing model settings. A revision may fail its tests even when the model returns valid JSON. If an installed model digest changes, use replay or make a separately versioned experiment with its actual tags and weights. Never relabel old predictions as new.

## 6. Use the API

For a fresh installation, create an environment with `python -m venv .venv` and install with `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`. Run the optional commands with that same interpreter. In the first PowerShell window run:

```powershell
python main.py --serve
```

This prints a temporary local bearer token. For live inference, use `python main.py --serve --live` instead. Keep one process per database. The API persists local state under a mode-specific .db file. On restart it marks unfinished requests interrupted to avoid duplicate calls.

In another PowerShell window use the following request. When prompted, enter the temporary token printed in the first window.

```powershell
$relayBase = 'http://127.0.0.1:8765'
$relayToken = Read-Host 'Temporary RelayRank token'
$relayHeaders = @{
    Authorization = "Bearer $relayToken"
    'Idempotency-Key' = [guid]::NewGuid().ToString()
}
$relayBody = @{
    task_id = 'college.never_submitted.v1'
    policy_id = 'local.adaptive.v1'
    max_calls = 2
    budget_ms = 300000
} | ConvertTo-Json

Invoke-RestMethod "$relayBase/health" -Headers $relayHeaders
$run = Invoke-RestMethod "$relayBase/v1/runs" -Method Post -Headers $relayHeaders -ContentType 'application/json' -Body $relayBody
$runUri = "$relayBase/v1/runs/$($run.run_id)"
do {
    Start-Sleep -Milliseconds 400
    $result = Invoke-RestMethod $runUri -Headers $relayHeaders
} while ($result.state -in 'queued','running')
$result
Invoke-RestMethod "$runUri/trace" -Headers $relayHeaders | ConvertTo-Json -Depth 8
```

Reuse the same key only for a retry of the same body. Reusing a key with different input returns HTTP 409. A fresh submission needs a new key. Use Ctrl+C in the server window to stop it. In replay mode ollama_ready is false by design. Private verifier outcomes never appear on the trace endpoint.

### Test the project

```powershell
python -m unittest -v
```

The full suite includes the API packages. For a standard-library-only start, use `python main.py` and the four replay commands in section 4.

### Your first coding exercise

Read tasks.py and predict whether a student who submitted both assignments should appear for each question. Write those three expected ID lists before reading FIXTURES. Check your answer against the mixed fixture. Then explain why a SQL predicate on an individual row can disagree with a condition about the whole student.

The new library pilot withheld all four starts. The next milestone is to test the ordering failure on fresh families and measure whether guidance beats a fixed rule at the same cost. The optional TabPFN adapter still needs a real checkpoint run. See WEEK3.md and REVIEW.md.

</details>
