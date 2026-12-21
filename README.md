# RelayRank Studio

Decide whether to spend another model call on a failed SQL draft. RelayRank runs local checks, ranks available corrections, and withholds candidates that fail the release tests. You can inspect the proposed query, the expected rows and the evidence behind the decision.

**[Start and operate the release](WEEK4.md)** · [Measured before and after](results/release/week4.json) · [API contract](openapi.json)

**[Week 1 from scratch](LESSONS.md)** · [Week 2 ranking lab](WEEK2.md) · [Research results and interview demo](PORTFOLIO.md) · [Setup and troubleshooting](WEEK1.md)

**[Week 3 experiments](WEEK3.md)** · [Engineering review](REVIEW.md) · [Frozen pilot](PROTOCOL.md)

## Run in PowerShell

Use Python 3.11+ with SQLite 3.37+. In the extracted RelayRank directory, run the following commands. The launcher opens [Studio](http://127.0.0.1:8794/) on Windows. Replay requires no GPU or model downloads.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe deploy.py --smoke
.\Start_RelayRank.cmd
```

Open **Week 2 → Day 10 → Run ranked replay** and inspect the event log. Try **1 call** to see a failed draft withheld. The live option needs both pinned local Ollama models. The main demo uses saved candidates and runs the SQL checks again.

The combined launcher starts Studio on 8794 and the authenticated API on 8765. Double-click **Start_RelayRank.cmd** on later visits. If you only want to explore the measurements, open **RelayRank_Overview.html** from the release ZIP. Choose **Explore replays** for 1,056 precomputed combinations of task, model, policy, budget and gate. No server is needed for this view.

### What changed in this release

| Check | Observed result |
|---|---|
| Same 528 HTTP replay requests before and after the update | p95 fell from 35.20 ms to 4.29 ms. All actions, call counts and audit outcomes matched. The timer excludes model inference. |
| Guided repair with the extra gate, 24 starts | Four verified, zero wrong, 20 withheld, 45 calls. Coverage was 16.7% and observed risk was 0/4. |
| Separate frozen library pilot | Guided repair withheld all four starts with six calls. Risk is undefined because it released no SQL. |
| Failure handling | Repeated or missing public checks cannot release SQL. The v2 API enables the extra gate by default. Busy replay requests return HTTP 429. |
| Operations | A single owner controls the runtime. Health checks, authenticated API metrics and a local activity view distinguish HTTP errors from refusals. |

**Scope.** This is a single-machine tool for registered synthetic reports. The main research limitation is low coverage on unfamiliar schemas. The [release guide](WEEK4.md) lists the verification commands, genuine live examples, optional TabPFN requirements and remaining deployment work.

## Practice offline

Open **RelayRank_Practice.html** from the extracted package to work through 21 lessons offline. From a source checkout, run the following commands to create the same practice book and your first editable exercise.

```powershell
python coach.py --html RelayRank_Practice.html
python coach.py 1
```

## System design

```mermaid
flowchart TD
    A["Registered SQL task"] --> B["Recorded draft or local Ollama"]
    B --> C{"Four public checks pass?"}
    C -->|Yes| H{"Extra gate enabled?"}
    C -->|No| D{"Call and time remaining?"}
    D -->|No| X["Withhold answer"]
    D -->|Yes| E["Choose repair, switch, guided feedback or stop"]
    T["Other families only"] --> E
    E -->|Stop| X
    E -->|Revise once| F{"Revised SQL passes?"}
    F -->|No| X
    F -->|Yes| H
    H -->|Yes| G{"Extra fixtures pass?"}
    G -->|No| X
    G -->|Yes| R["Release checked SQL"]
    H -->|No| R
    R --> I["Independent offline audit"]
```

## Evidence

The strict guided policy verified 4 of 24 recorded starts with 45 calls. Pairwise logistic ranking verified 3 with 45 calls. Utility regression verified 3 with 39 calls. Each withheld the remaining cases, so limited coverage is the main obstacle. These are exploratory results on synthetic workloads.

The [per-start CSV](results/week2_runs.csv) has 528 rows covering 11 policies and two gate settings on the same 24 starts. The [report](results/week2.json) lists all six held-out splits and the paired comparisons. Run `python -m unittest discover -v` and `python mastery.py` in the environment with requirements installed. The Week 1 offline HTML is a historical snapshot. Use Studio for the new policies and lessons.

## Original college experiment

<details>
<summary>Expand the college CLI walkthrough, v1 API and practice exercises</summary>

The following standalone service also defaults to port 8765. Stop the combined release first, or use its existing API and token as shown in [the release guide](WEEK4.md).

Run an SQL routing experiment from a Windows terminal, inspect each decision, then test the candidate on databases the router did not use. The code includes CLI and authenticated REST entry points. The three questions use a fixed, synthetic college schema.

## 1. Five-minute lesson

Extract the ZIP folder. Open PowerShell in the folder containing `main.py`. The CLI uses the Python standard library. Tested with Python 3.14.8 and SQLite 3.50.4. Use Python 3.11 or newer with SQLite 3.37 or newer. All commands in this section use recorded outputs and require no network access.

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
