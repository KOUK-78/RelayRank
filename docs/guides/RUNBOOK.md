# RelayRank research tools

Start the combined release with [WEEK4.md](WEEK4.md). It serves Studio on port 8794 and the authenticated API on 8765. The commands below run the earlier CLI, study and API separately. Stop the combined deployment before starting another server on 8765.

Open RelayRank_Lab.html in a browser for a standalone replay explorer, quiz, 30-day roadmap and study notes. Open RelayRank_Lesson.html for the original college SQL lesson. The lab embeds a snapshot of the experiment. The Python programs rerun the SQLite checks for the recorded candidates. No online service or GPU is needed for replay.

## Reproduce the results

Extract the entire archive. In PowerShell, open the folder containing relay.py. The offline paths require Python 3.11+ with SQLite support. The tested environment was Python 3.14.8 and SQLite 3.50.4.

```powershell
python --version
python day1.py
python day1.py --calls 1
python relay.py --task support.latest --first qwen3:8b --policy diagnostic --strict
python relay.py --task inventory.second --first qwen3:8b --policy diagnostic --strict
python study.py
python ablation.py
python -m unittest -v tests.core.test_day1 tests.core.test_bench
```

The first pair ends in ACCEPT and ABSTAIN. The ticket example passes after a revision and the inventory case is withheld despite four public passes. A returned SQL statement is a candidate for this finite exercise. The exploratory router is unsuitable for arbitrary production queries. The only tasks are the entries in catalog.py. Trace candidates include rejected SQL, so use only the answer field as an accepted output.

The original study compares eight policies across six held-out families. The follow-up reevaluates seven policies with and without the extra gate on a fresh suite. Use RESEARCH.md to interpret the different audit distributions. The machine-readable results are in results. The README also covers the separate v1 college service.

## Your mastery test

Take the quiz under Mastery test. The worked implementation in mastery.py already passes its seven checks. For independent practice rebuild next_action in a copy of that file, then run your copy directly with Python. The targets are 8/10 on the quiz and 7/7 on the practical.

## API and full tests

The optional API requires the dependencies listed in requirements.txt. Use an existing environment with the pinned packages or create an isolated environment as follows.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe main.py --serve
```

The API prints a temporary local token unless RELAY_TOKEN is already configured. In a second PowerShell window, enter the token at the prompt.

```powershell
$token = Read-Host "Local bearer token"
$headers = @{ Authorization = "Bearer $token" }
Invoke-RestMethod http://127.0.0.1:8765/v2/catalog -Headers $headers
$case = @{task="support.latest"; first="qwen3:8b"; policy="diagnostic"; strict=$true; calls=2}
Invoke-RestMethod http://127.0.0.1:8765/v2/replay -Method Post -Headers $headers -ContentType "application/json" -Body ($case | ConvertTo-Json)
```

Stop the server with Ctrl+C. The two v2 endpoints are synchronous replay only. They do not accept custom SQL or write a new v1 run. v1 retains its own college tasks, queue, SQLite traces and policy names. Server startup creates a local runs database for v1.

## Fresh local model calls

Windows live mode requires Ollama, the exact two pinned model versions identified in smoke_results.jsonl, sufficient RAM/VRAM and a free loopback port. No model downloads occur automatically. A deadline includes model loading after the private listener is ready. The bundled timing data cannot estimate an actual model-switch cost.

```powershell
python relay.py --task support.latest --first qwen3:8b --policy diagnostic --strict --live --deadline-s 540
```

This command generates one new episode. The revision decision uses the archived training folds. Live results can vary. To collect a separate batch use `python catalog.py --out new_routing_records.jsonl`. The counterexample collector `python diagnostics.py --out new_diagnostics.jsonl` always uses the bundled initial drafts. Both resume from matching prompt hashes. Keep original and new generations separate. The optional TabPFN backend in rank.py is a separate research dependency. No TabPFN results are reported.

## Optional container

The current Dockerfile packages Studio and the replay API together. See [the release runbook](WEEK4.md#monitoring-and-deployment) for Compose startup, the named volume and probes. The local validation used the files listed in the Dockerfile in an empty directory. The local Docker engine was unavailable for image verification.
