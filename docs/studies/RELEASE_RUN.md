# Running and checking Release study 1

Use the [locked protocol](../../RELEASE_PROTOCOL.md) and [method manifest](../../results/release_study/method.json). This run measures a common draft on the original Spider and BIRD development databases. It does not use official leaderboard scoring. All three policies are charged both calls. The release rule can only withhold or return the first candidate. TabPFN and adaptive switching are outside this comparison.

## Local requirements

- Use the project environment with Python 3.14.8, SQLite 3.50.4 and NumPy 2.5.4. The collector checks these exact versions against the local lock. Studio additionally uses the dependencies in `requirements.txt`.
- Use the private development directories described in the protocol. The collector requires both Ollama tags with the recorded digests. Allow the private loopback port 21749. Keep the machine awake. The live device panel uses `nvidia-smi` if available.
- The private folder `runtime/release1/` holds generated SQL, timestamps, fitted selector, per-task decisions and grades. Keep it and `data/` out of Git and public archives. The individual model outputs never appear on the monitor.
- The checked-in aggregate evidence lives in `results/study_release1/`. Existing differing artifacts are protected. A fresh replication with independent timings and outputs needs a clean working copy without those derived artifacts. Keep the original lock, split and intake files. Do not delete an existing run.

## Sequence in PowerShell

From the application Git root, open `.\Start_Research.cmd` to inspect progress. In another terminal run the following commands in order. Stop at the first nonzero exit code.

```powershell
$python = ".\.venv-w4\Scripts\python.exe"
& $python release_study.py verify-data
& $python release_limits.py
& $python -u release_collect.py
& $python release_eval.py decide
& $python release_eval.py grade
& $python release_eval.py audit
& $python release_eval.py check
& $python -m unittest tests.research.test_release_eval
& $python research_log.py close --verify
```

`release_limits.py` is independent of collection. It reads no model outputs. The original reference-only diagnostic and its expanded version are separate. `decide` needs all 3,130 purchased attempts and no pending call. It fits only on development cases, persists the coefficients and cutoff, then writes all 1,169 decisions and a hash commitment before `grade` compares them with references. `audit` runs the expanded references again and reuses the exact same released drafts. `check` recomputes both sets of summary statistics from local paired outcomes, verifies the decision and generation hashes, and rejects changes outside the limited cases. It requires no model calls. Local commitments provide a consistency check. They do not establish external registration.

### Interruptions

The collector checks every committed sequence number, prompt, model digest and payload checksum before resuming. Run only one collector. If the process stopped cleanly between calls, rerunning it resumes from the next missing attempt. A pending row blocks automatic retry because an output might already have been consumed. Preserve the database and logs. Confirm whether the model responded before deciding how to proceed under the protocol. Empty SQL, including length-truncated output, remains a paid attempt. Do not reroll it.

## What changed in the diagnostic

The frozen scorer permits 4,096 rows and roughly four million instructions. It marks 43 held-out reference cases ungradable. The primary report includes all questions, shows lower and upper yield, and treats released ungradable cases as errors in its decision. `observed_wrong` counts actual disagreements. `mismatched` adds released ungradable cases for the conservative analysis. A withheld item never counts as a mismatch. Risk for no releases is undefined.

The first diagnostic allowed two million rows, five billion instructions and 180 seconds. It resolved 41 references. The supplemental pass allowed 20 billion instructions and 600 seconds. One expensive query repeatedly computes a maximum. Another uses zero-argument DATETIME(), which the diagnostic anchors to the scorer's 23 December 2026 midnight literal. That clock choice is a secondary assumption. Both passes use isolated copies. Neither changes database rows, creates indexes, repairs SQL logic or changes classifier inputs. The largest result contained 278,230 rows.

For example, a released draft has at most 4,096 rows. A fully streamed 4,097-row reference must disagree even if its first 4,096 rows all match. This resolves 25 long results without retaining their rows. For 18 shorter results the audit compares normalized rows, respecting outer order and duplicate counts. Only released cases affect the results. The other 23 limited labels in fitting and calibration remain excluded.

## Reading the evidence

- The primary comparison is learned minus agreement on 1,169 paired cases. The gain threshold is 24 matches. Each source independently needs at least 15% coverage and at most 10% observed disagreement for learned release. The executable control and matched-coverage ranking are diagnostics.
- Intervals resample databases within sources, keeping fixed question weights for the two sources. The report also resamples patterns within source and uses a common weight for the 13 patterns shared across sources in a second global analysis of 575 patterns. Leave-one-database-out values pool the remaining requests. The four BIRD databases sharply limit precision.
- Secondary random withholding uses the same executable drafts, independent within-source permutations, 10,000 draws and seed 42. Repeated candidate identities across policies incur one physical cost and equal nominal policy charges. Prompt counts are the engine's reported evaluation counts. Context-limit indicators flag possible truncation and cannot rule out unseen engine-side shortening.
- Generation wall time sums the local call timings. CPU time and process peak working set apply to the scoring stages, excluding the separate Ollama service. Optional GPU samples record whole-device values during part of the run. They are not an energy measurement or an exclusive model memory estimate.
