# RelayRank 4 · Local release

**Use the strict guided policy for a demonstration.** On the original 24 starts it released four verified answers and withheld 20. The guided policy withheld all four starts on the separate library pilot. A deployment for a new schema needs a reviewed test oracle and separate evidence for that schema.

## Start on Windows

Run these commands from the folder containing `deploy.py`. The combined service was tested with Python 3.14.8 and SQLite 3.50.4. The CLI requires Python 3.11+ and SQLite 3.37+. NumPy enables the optional adapter tests. Local replay needs no GPU or Ollama.

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt numpy
& $py -m pip check
& $py deploy.py --smoke
.\Start_RelayRank.cmd
```

On a configured machine, double-click **Start_RelayRank.cmd**. The launcher prefers `.venv-w4`, then `.venv`, then the Python on PATH. It reopens a running instance if the probe succeeds. The smoke test uses temporary databases and random ports. Expect HTTP 401 without a token, 200 with a token and the sequence `public_pass, abstain, abstain, public_pass`.

[Studio](http://127.0.0.1:8794/) opens the overview. The [playground](http://127.0.0.1:8794/#play) runs requests. The API listens on port 8765. Leave the console open. Ctrl+C stops both services. For a separate PowerShell window use the following commands in the same project folder.

```powershell
$py = if (Test-Path .\.venv-w4\Scripts\python.exe) { ".\.venv-w4\Scripts\python.exe" } else { ".\.venv\Scripts\python.exe" }
& $py deploy.py --probe
```

Expect `Ready`. Run `& $py deploy.py --stop` to request shutdown. A live generation in progress can take time to return. Refresh Studio after restarting to load the new session key.

## Use the offline version

Open **RelayRank_Overview.html** and choose **Explore replays** below the request trace. Change the task, model, policy, budget or verification setting. The browser shows a locally stored trace and never sends a request. The Python exporter prepares 12 × 2 × 11 × 2 × 2 = 1,056 settings, including both call limits. Only 24 starting drafts are distinct. Each trace uses the default error penalty of 2 and zero time price. For new live calls, custom time costs, persistent history and fresh SQLite checks, use Studio.

## Try the failure first

1. Select **One-call limit** in Overview and click **Run in playground**. The first query uses an incorrect maximum. It returns `[3]` where `[1,3]` is expected. Two of four checks pass. With no generation left, the answer is empty.
2. Select **Successful repair**. The second SQL statement assigns a separate alias to each copy of the updates table. Its maximum sequence number is now specific to each ticket. Four public and eight additional checks pass. Copy SQL appears only for the accepted statement.
3. Select **Gate failure**. The inventory query passes all four public checks. Extra fixture 2006 expects `[2,5]` and observes `[2]`. The query combines stock levels from different categories. The answer is withheld and the rejected query stays visible for debugging.
4. Open **Week 2 → Day 10 → Run ranked replay**. The event log lists votes from 17 training starts outside the support family. A winning vote chooses the next action. Every candidate must still pass verification.

## Call the API

In the second PowerShell window, use the token from the active release. Keep it out of screen recordings, shell history and shared bundles. The server generates a new token on each launch unless `RELAY_TOKEN` is configured.

```powershell
$uri = 'http://127.0.0.1:8765'
$token = if ($env:RELAY_TOKEN) { $env:RELAY_TOKEN } else { (Get-Content -Raw -LiteralPath .\runtime\api.token).Trim() }
$headers = @{ Authorization = "Bearer $token" }
Invoke-RestMethod "$uri/health" -Headers $headers
$body = @{ task='support.latest'; first='qwen3:8b'; policy='diagnostic'; calls=2 } | ConvertTo-Json
$run = Invoke-RestMethod "$uri/v2/replay" -Method Post -Headers $headers -ContentType 'application/json' -Body $body
$run | Select-Object state, answer, @{Name='calls';Expression={$_.trace.Count}}
(Invoke-WebRequest "$uri/metrics" -Headers $headers -UseBasicParsing).Content -split "\r?\n" | Select-String '^relayrank_(runs|calls)_total'
```

The example returns `public_pass` with two recorded attempts. Read only `answer` as a released result. The trace includes rejected candidates. The v2 API defaults to strict verification. Pass `strict=false` explicitly for the public-only research comparison. The paired CLI still requires `--strict` to enable the extra gate. The offline [OpenAPI contract](../../openapi.json) lists authenticated routes.

| Interface | Contract and limit | Failure handling |
|---|---|---|
| Studio | One active run. The latest 100 terminal episodes persist in `runtime/history.db`. | Busy returns 409. Cancellation discards the answer after an ongoing model call. A failed history write withholds output and keeps a temporary failure record. |
| v1 college API | One worker and at most eight queued jobs. Reuse an Idempotency-Key only with identical content. | A changed body under the same key returns 409. A restart marks unfinished jobs interrupted. Completed runs remain in `runtime/service.db`. |
| v2 replay | Up to four simultaneous evaluations of registered tasks. Each gets one or two calls. | 422 indicates invalid input. 429 means all slots are occupied. 503 indicates unavailable recorded data. Retry transient errors with backoff. |
| Service ownership | One combined release per runtime directory. A separate process cannot recover this instance's jobs. | To use independent ports and storage run `& $py deploy.py --ui-port 8894 --api-port 8865 --runtime-dir runtime\second --open`. Use the same flags for probes and shutdown, omitting `--open`. |

## Inspect a performance claim

The old ranker ran 300 optimization steps for each fitted pair or action on each request. The new ranker stores up to 128 immutable fits, including training means, scales and weights. The cache separates schema families, feature names, actions, reward settings, training values, targets and model type. It never fits on a target request. Restart after changing an archive because training rows are also cached in memory.

| Sequential HTTP replays | Requests per version | Median before | Median after | p95 before | p95 after |
|---|---:|---:|---:|---:|---:|
| All policies | 528 | 3.01 ms | 2.61 ms | 35.20 ms | 4.29 ms |
| Logistic and ridge subset | 96 | 31.89 ms | 2.67 ms | 45.11 ms | 32.37 ms |

The comparison uses two runs on one Windows machine. Each run starts a fresh service, exercises basic health and replay requests, then issues the same shuffled sequence with seed 42. The workload is 24 starting drafts × 11 policies × 2 gate settings. Both versions used the same action, result category and number of calls on all 528 rows. The independent audit runs outside the timer. First fits still cost time. The learned subset shows this in its higher p95. Machine load and other changes between versions can affect the measurements.

Inspect [before](../../results/release/before_http.csv), [after](../../results/release/week4_http.csv) and the [matched report](../../results/release/week4.json). The older [Week 4 report](../../results/week4.json) is an independent earlier collection. Its 29.18 ms p95 is separate from the matched baseline.

### Live model checks

The dashboard charts [eight earlier cold and warm measurements](../../results/week4_live.jsonl). A [separate startup check](../../results/release/live_smoke.jsonl) used the pinned models on `support.latest`. Qwen3 passed on its first generation in 144.14 s and matched all 48 independent fixtures. Qwen2 used its single allowed generation in 55.18 s and the router withheld it. These observations have different budgets and are too few for a model comparison. The recorded two-call support demo remains unchanged.

For a new measurement with both model digests installed in Ollama, run `& $py profile_models.py runtime\new_profile.jsonl --rounds 2`. Use a new filename for every collection. The script checks residency, alternates model order and unloads the private server at exit.

### Verification and reproduction

```powershell
& $py -m unittest discover -v
& $py mastery.py
& $py week2.py --check
& $py week3.py --check
& $py week4.py
& $py week4.py --folder results/release
& $py deploy.py --smoke
& $py coach.py --html runtime-practice.html
node tests/web/test_practice.cjs runtime-practice.html
& $py export_dashboard.py runtime-dashboard.html
```

These checks cover recorded decisions, HTTP behavior, startup and shutdown, the Docker payload in an empty directory, held-out training, and the offline exercises. The worked practical test score is independent of learner progress. For a new 528-request measurement use the next command. It checks the new run against the current release and writes a fresh directory.

```powershell
$folder = Join-Path 'runtime' ('benchmark-' + [guid]::NewGuid().ToString('N'))
& $py week4.py --collect --folder $folder --baseline results/release
```

For browser regression tests, install Node.js with npm. The tests use a separate in-memory Studio server and Chromium at 1440 and 390 pixels.

```powershell
npm install --no-save --package-lock=false playwright@1.65.0
npx playwright install chromium
$env:RELAY_PYTHON = (Resolve-Path $py).Path
node tests/web/test_browser.cjs runtime-dashboard.html
```

## Monitoring and deployment

- Studio exposes `/healthz` for history reads, `/api/operations` for current activity and `/api/metrics` for Prometheus. The API protects both `/health` and `/metrics` with its bearer token. HTTP timing includes dashboard traffic. The summary reports the most recent 256 requests at most. Counters reset at restart.
- Monitor `relayrank_http_requests_total` by route and status, `relayrank_http_seconds`, `relayrank_runs_total`, `relayrank_calls_total` and `relayrank_queue_depth`. Investigate 5xx responses and failed runs. Frequent 429 responses mean capacity is full. A withheld SQL answer can be a successful HTTP response.
- For Docker, stop the Windows instance using the same ports first. Use a running Linux engine with Compose. The image contains the named runtime files. Compose publishes both ports on loopback, runs as a non-root user and persists the runtime in a named volume.

```powershell
docker compose config --quiet
docker compose up --build --wait
docker compose exec -T relayrank python deploy.py --probe
docker compose exec -T relayrank python deploy.py --smoke
docker compose down
```

The last command shuts down the deployment and retains the volume. The Windows validation covered Compose configuration and a clean copy of the Docker payload. The local engine was unavailable. Linux CI includes a real build and both probes.

## Remaining work

1. **Generalization.** The frozen library pilot withheld every start. Freeze additional independent schema families, customer-reviewed assertions, coverage targets and an acceptable wrong-release rate before the next data collection. Preserve the original ordering failures.
2. **Shared deployment.** Keep Studio on loopback. Its session key protects local writes. A shared service needs per-user authorization, isolated history, durable scheduling, model cancellation, backup and recovery drills, and sustained load tests.
3. **Optional research.** [The matched comparison](../../results/week4_classifier.json) has 16 fitted binary logistic pairs. The TabPFN package and genuine classifier checkpoint were unavailable. In a separate Python environment with the optional requirements installed, set `RELAY_TABPFN_CHECKPOINT` to an authorized local classifier file and run `python compare_tabpfn.py --output runtime\comparison-new.json`. Exit 2 means no TabPFN result. Avoid any claim about that model until the output includes real probabilities and a matching evaluation split.
