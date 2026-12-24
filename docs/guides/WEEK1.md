# RelayRank Studio · Week 1

RelayRank helps developers catch SQL that executes successfully but returns the wrong IDs. It checks each draft on synthetic SQLite databases, then uses the remaining call budget to keep it, ask for a repair, switch models, or withhold the answer.

## Open the project, start the server and inspect a run

On the development computer, open [Studio](http://127.0.0.1:8794/) while the launcher is running. Choose **Week 1** for the video, transcript, seven exercises, SQL examples and model records.

On a new Windows machine, extract the ZIP and open the RelayRank directory in VS Code. Use Python 3.11 or newer with SQLite 3.37 or newer. From a PowerShell terminal in that directory, run these commands once.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\Start_RelayRank.cmd
```

For later sessions, double-click **Start_RelayRank.cmd**. The launcher prefers the local virtual environment. Leave its console open while you use the app. Stop it with Ctrl+C. If the port is occupied, run `.\.venv\Scripts\python.exe studio.py --port 8793 --open`. After a restart, refresh the browser to get the new session key. The bundled RelayRank_Lab.html provides a separate offline snapshot if you do not want to install packages.

### Demo in under a minute

1. Open **Playground**, choose **Replay** and press **Reset**. The default task is **Latest ticket status**, with Qwen3 8B, guided repair, two calls and strict verification.
2. Click **Run replay** or press Ctrl+Enter. Inspect **Checks**. The first query passes two of four fixtures. The repaired SQL passes all four and eight additional checks. **Event log** shows the sequence. **Export** saves the episode as JSON.
3. Choose **1 call** and run again. RelayRank withholds the failed draft. You can still inspect the rejected candidate. Only the `result.answer` field represents released SQL.
4. Reset, select **Second-highest stock** and run it. The draft passes the initial checks, then fails the extra gate. Open **Run history** to compare episodes and **Benchmarks** to compare eleven policies.

The initial screen can reopen a saved successful demo. Click **Run replay** for a new measurement. The elapsed time for replay measures local lookup and verification. Model generation time is separate.

## Seven completed exercises

| Day | Implementation and evidence |
|---|---|
| 1 | [Decision rule](../../mastery.py) requires exactly four passes. The mixed case incorrectly returns student 1 with the row filter. [Reference answers](../../results/quiz_key.md) score 10/10. All seven practical checks pass. |
| 2 | [Independent replay](../../practice.py) matches day1.py for one call (ABSTAIN) and two calls (SWITCH, then ACCEPT). |
| 3 | [Record audit](../../results/week1.json) groups 18 college, 72 multi-schema and 21 guided responses. Overall there are 30 drafts, 30 repairs, 30 switches and 21 diagnostic responses. |
| 4 | [Three runnable SQL answers](../../college_answers.sql) cover absence, intersection and exclusion. Each passes the four college fixtures. |
| 5 | [Verifier](../../week1.py) compares SQL with Python sets on seven databases, covering empty inputs, mixed assignments, duplicates, NULLs and missing parents. A missing column is rejected. |
| 6 | [Pre-fix log](../../results/regression_before.txt) captures the zero-budget failure and missing implementation. Commit 1c69323 introduced the regression checks and 2493d54 fixed the failures in the local repository. The ZIP omits Git history. |
| 7 | [Two-minute narrated demo](../../web/walkthrough.mp4), [transcript](../../web/script.json) and [clean test log](../../results/tests.txt) document the complete loop. |

These are worked solutions. To measure your own progress, take **Mastery test** without the key, reimplement the rule in a copy of mastery.py, then explain the correction without notes. The targets are 8/10 and seven passing checks.

### Three SQL questions, one example

Use students 1, 2, 3 and 4. Student 1 submitted assignments 3 and 4, student 2 submitted 4, student 3 has no submissions and student 4 submitted 3 twice. Each correlated EXISTS checks one student's complete history. The outer query reads one row per student, so duplicate submissions do not duplicate the answer.

| Question | Condition | Expected IDs |
|---|---|---|
| Who never submitted 3? | No matching 3 | [2, 3] |
| Who submitted both 3 and 4? | Matching 3 and matching 4 | [1] |
| Who submitted 3 but never 4? | Matching 3 and no matching 4 | [4] |

Filtering joined rows by `assignment_id != 3` wrongly keeps student 1 via assignment 4. A NULL student ID inside `NOT IN` can also suppress valid results because the comparison becomes unknown. The video uses only the first three students.

## Reproduce the verification

In the project directory with dependencies installed, use the Python executable for that environment. Replace `python` with `.\.venv\Scripts\python.exe` if the environment is inactive.

```powershell
python day1.py --calls 1
python day1.py --calls 2
python practice.py --calls 2
python week1.py
python -m unittest discover -v
python mastery.py
```

The recorded run passed 50 automated tests plus 7 practical checks. Studio tests create separate databases, use recorded responses and simulate cancellation without GPU calls. The [independent study](../../RESEARCH.md) describes the separate 24-start benchmark. [RUNBOOK.md](RUNBOOK.md) covers the research CLI and the earlier API.

### Live mode and limits

Replay needs no GPU or model downloads. **Live** requires Ollama and both local model digests listed in smoke_results.jsonl for qwen2:7b and qwen3:8b. A private listener uses loopback port 21618. A [live smoke test](../../results/live_episode.json) of the ticket task passed the public and extra checks on the first Qwen3 draft. That single generation differed from the saved replay. It does not estimate average performance.

The Studio accepts predefined synthetic tasks only. Each instance runs one episode at a time and stores up to 100 completed traces locally in runtime/history.db. Cancel discards the result when the running generation returns. GPU readings are machine-wide. Failures to read NVIDIA telemetry do not affect replay. Strict verification tests a finite set of cases and can still miss mistakes. In the bundled independent follow-up, guided strict routing verified 4 of 24 starts and withheld 20. Generalization to other databases is untested.
