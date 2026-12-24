# Local research journal

## Open the dashboard

Select **Two waves · 100 Spider schemas** and **Additional 50** to compare the V5 hybrid against TabPFN at 30 releases each. The earlier 50 informed design. Pooled results are exploratory. See [the significance tests and paired changes](experiments/v5/RESULTS.md). The live call counter tracks a different study.

Choose **Unseen SQL patterns** to compare the [50-schema stress study](docs/studies/ROUTER_V4_RESULTS.md) on all 200 tasks. The V4 row uses the original and two unseen audit copies for grading. Compare against **V3 priority** or **V4 without probes**. Separate, original-only results and BIRD replay appear in the study writeup.

For the [new transfer study](ROUTER_V3_RESULTS.md) choose **Schema transfer** from the study menu and select **BIRD** or **Spider**. The priority rule and learned rankers share a maximum quota of 15% rounded up per source. Compare the two **Equal count** policies to agreement for a different question about ranking all executable drafts. The separate four-schema stress test stays in its own report. The live call counter describes the earlier release study only.

When the [TabPFN v2 replay](docs/studies/ROUTER_V2_RESULTS.md) appears in the newest snapshot, the dashboard opens on the combined gate versus agreement. Choose TabPFN rank and Logistic rank for the fixed-coverage comparison. Choose Gated TabPFN and Gated logistic to compare calibrated policies. The generation panel above those charts shows the shared original run.

The live Release study 1 panel refreshes every three seconds while the Research journal is visible. It shows saved attempts, throughput, estimated generation finish in India time and current GPU readings. The estimate extrapolates up to 60 recent calls, excluding loads of at least one second. Prompt length and the second model can change this estimate. The clock excludes grading. A snapshot older than 330 seconds during collection suppresses the estimate. GPU readings cover the first NVIDIA device across applications. The offline export does not poll the machine. When the latest snapshot includes the 1,169-question study it opens on learned release versus agreement. Limited releases count as failures in those charts. The separate expanded audit stays out of the primary charts.

On Windows, double-click `Start_Research.cmd` in RelayRank. It starts Studio on a free loopback port, checks the journal endpoint and opens Research journal. Leave the terminal open while using it. For a check without opening a browser use `.\Start_Research.cmd --check`.

Run `python studio.py --port 8798` from the repository with the project environment, then open [Research journal](http://127.0.0.1:8798/#research). Reload the journal after a capture. The read-only endpoint shows up to 30 snapshots, newest first. Choose a policy row and baseline in the same study, switch between sources and select yield, risk, coverage or calls. A missing or undefined metric appears as a gap. Use the verification history to select an earlier snapshot. The original-database preflight panel always describes the current checkout, independent of the selected session.

The local Studio view omits raw task inputs, predictions, file lists, user identities and commit messages. If the database is absent it displays repository reports. The container falls back to a compact public summary. Check that snapshot with `python export_journal.py`. After reviewing intentional result changes use `python export_journal.py --write`. For a standalone comparison with no private history run `python export_journal.py --output ..\outputs\Research_Comparison.html` with a new filename. The portable report omits session progress and verification history.


## When a record is created

| Situation | What happens |
|---|---|
| Commit in the main checkout after installation | A local Git post-commit hook snapshots the working files, including any unstaged evidence. HEAD identifies the revision only. It does not assert a clean checkout or a passing test suite. |
| Agent-assisted development without a commit | Both AGENTS.md files direct the session to close with verification, or to record an incomplete session without checks if interrupted. This requires the agent to reach that step. |
| Editing independently without a commit | Run the optional foreground watcher during the session. It snapshots after five quiet minutes and on Ctrl+C. It does not run after its terminal closes. |
| Identical state and check results | The recorder skips the duplicate. A new commit, changed monitored file, new result, deleted result or changed verification outcome creates an event. |
| Interrupted session or hook failure | The next close captures the current working state. Intermediate changes that disappeared before any capture cannot be reconstructed. |

## Use in Windows PowerShell

Use Python 3.11+ on PATH and Git for the commit hook. The journal uses only the Python standard library. For the full checks use the project environment with `requirements.txt` plus NumPy. Run in the RelayRank directory. The installed hook is local to this checkout. New clones must install their own copy.

```powershell
python research_log.py install
python research_log.py close --verify
Get-Content runtime/research/HISTORY.md -Encoding utf8 -First 35
```

The verified close runs unittest discovery, mastery, the earlier external pilot check and the routing check. It records each pass or failure, returns a failing exit code if any failed, and does not store console output. A lightweight capture is `python research_log.py close`. Use `python research_log.py show` to rebuild the Markdown from SQLite and print it. The source of truth is `runtime/research/journal.sqlite`.

For non-commit work outside an agent session, open another terminal at the project root and leave this running while editing.

```powershell
python research_log.py watch --idle 300
```

Stop with Ctrl+C. Use one watcher per checkout. There is no global scheduled task, background service or network upload. A watcher records observed states after idle intervals. A forcibly closed editor or terminal is not an explicit session signal.

## Reading the findings

- Capture timestamps use India time. A first snapshot is a baseline of existing evidence. It does not date the original experiments.
- The recorder tracks content hashes of root Python, Markdown, CJS, dependency lists, manuscript TeX, workflow YAML and selected web source files. It parses the signed and robust contract reports, relation comparison and paired reports, external report, strict replay, projection study and current router summary.
- Supported future reports live at `results/router_v2/report.json`, higher numbered versions or `results/study_NAME/report.json`. A separate `pfn_report.json` is also recognized. New formats need an explicit adapter and tests. Unknown datasets, raw prompts, generated SQL, training data, environment variables, commit messages and learner history are outside the journal inputs.
- For each method the journal recomputes coverage, risk and yield from match, mismatch and withheld counts. It reports zero releases as undefined risk. It flags missing or malformed summaries and changed files. It stores earlier events intact. Diagnostics do not prove a report's provenance, a fresh experimental run or a scientific effect.
- With 15 matches, one mismatch and 80 withheld, coverage is 16/96, risk is 1/16 and yield is 15/96. The BIRD breakdown shows zero releases. Compare within one study. A changed sample size or protocol makes raw differences across versions ambiguous.

### Example of a supported future report

This miniature example is illustrative. Use actual measurements in real reports. Each group under `summary` maps method names to counts. If both benchmark groups are included they must sum to the pooled counts. TabPFN comparisons require genuine execution and a recorded checkpoint digest.

```json
{
  "summary": {
    "all": {
      "agreement": {"n": 10, "matched": 3, "mismatched": 1, "withheld": 6, "calls": 20},
      "adaptive": {"n": 10, "matched": 4, "mismatched": 0, "withheld": 6, "calls": 17}
    }
  }
}
```

## Recovery and safeguards

The installer preserves custom hooks and refuses a custom hooks directory. It copies the reviewed recorder to `.git/hooks/relayrank_journal.py`. Repeat installation after deliberately updating the recorder. The post-commit entry uses Python directly and skips linked worktrees. To disable it, inspect `.git/hooks/post-commit` for the RelayRank marker, then rename only that hook to `post-commit.relayrank-disabled`. This leaves existing records intact. Restore the original filename to resume.

The journal is ignored under `runtime/`. Keep backups private. Recording does not stage, commit, amend, tag, push, upload, edit frozen reports or rewrite the manual history. The Markdown view can be regenerated. The local database is an operational record, not tamper-proof evidence. A concurrent writer or a report in the middle of a write may produce a transient warning. Close again once the report is stable and keep the warning as a historical observation.

After changing the recorder, run `python -m unittest tests.core.test_research_log -v`. It uses temporary repositories to test real commits, existing hook protection, uncommitted edits, concurrent triggers, failed checks, redaction, source totals, revisions, deletion and recovery.
