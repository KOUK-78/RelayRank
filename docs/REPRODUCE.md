# Reproducing the release candidate

[Home](../README.md) · [Architecture](ARCHITECTURE.md) · [CI commands](../.github/workflows/replay.yml)

Run all commands at the Git or extracted archive root. The CLI needs Python 3.11+ and SQLite 3.37+. Use CPython 3.14 for the pinned replay environment. Internet access is needed to install missing packages. The checks below then run locally.

## Install and verify

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-replay.txt
& $py -c "import sqlite3,sys,numpy; print(sys.version, sqlite3.sqlite_version, numpy.__version__)"
& $py main.py --calls 1
& $py main.py --calls 2
& $py deploy.py --smoke
& $py -m experiments.v5.check_report
& $py -m unittest discover -v
```

On macOS or Linux, use `python3.14 -m venv .venv` and substitute `.venv/bin/python` for `& $py`. The primary validation environment is Windows.

| Check | Success signal | Scope |
|---|---|---|
| CLI | `ABSTAINED` then `ACCEPTED` | Replays the college example |
| Deployment smoke | `Clean deployment smoke passed` | Local API authentication and Studio requests |
| Aggregate check | 400 questions and 100 databases verified | Recomputes counts, rates, tests and bootstrap intervals |
| Test suite | `OK` | Exercises the core, failure handling, archived protocols and study code |

## Inspect the results offline

```powershell
& $py export_journal.py --output runtime-practice-report.html
Start-Process .\runtime-practice-report.html
```

The exporter creates a new file. Use a fresh output name on repeat runs. Choose the two-wave study and compare V5 with TabPFN on **Additional 50**. At 200 questions, 27 matches, three failures and 170 abstentions give 15% coverage, 13.5% match yield and 10% selective risk. Changing to the combined group includes development data.

## Browser and container checks

The [workflow](../.github/workflows/replay.yml) installs Playwright and Chromium for browser verification. With Node.js and npm available in PowerShell, use the same versions locally.

```powershell
npm install --no-save --package-lock=false playwright@1.65.0
npx playwright install chromium
$env:RELAY_PYTHON = (Resolve-Path $py).Path
& $py export_dashboard.py runtime-dashboard.html
node tests/web/test_browser.cjs runtime-dashboard.html
& $py coach.py --html runtime-practice.html
node tests/web/test_practice.cjs runtime-practice.html
```

Stop any local service on ports 8794 and 8765 before the optional container test. Docker Desktop must have a running Linux engine. These commands retain the named volume.

```powershell
docker compose config --quiet
docker compose up --build --wait --wait-timeout 120
docker compose exec -T relayrank python deploy.py --probe
docker compose exec -T relayrank python deploy.py --smoke
docker compose down
```

## Limits and recovery

- If `numpy` is missing, use the same interpreter for installation and checks. Optional [TabPFN v2 scoring](../requirements-router2.txt) used a separate Python 3.12 environment.
- If a fingerprint fails, check for edited protocols or line-ending conversions and repeat in a clean checkout. Preserve the original evidence.
- The [V5 plan](../experiments/v5/PLAN.md) and [results](../experiments/v5/RESULTS.md) describe the private collection process. The public aggregate check cannot regenerate SQL, retrain the classifier or independently verify private grades. Missing private inputs are expected.
- Early external studies used generated rows. The two-wave study used selected public Spider training databases with row deletions. Neither study reports official leaderboard accuracy.
