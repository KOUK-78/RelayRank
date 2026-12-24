# Reproducing the registered-ID study

Use `robust_replay.py` for a demonstration. This opt-in CLI covers 20 synthetic tasks that require a sorted set of registered integer IDs. The earlier Studio and API policies remain unchanged. Read the [primary protocol](../../CONTRACT_PROTOCOL.md) and [interview exercises](INTERVIEW.md).

## Replay without a model server

Use Python 3.11+ with SQLite 3.37+ from the RelayRank directory. The study needs only the standard library. The reference run used Python 3.14.8 and SQLite 3.50.4 on Windows. Historical SQL can depend on the SQLite planner when an ORDER BY is missing. The strict comparison commands report any difference.

```powershell
python -c "import sqlite3,sys; print(sys.version, sqlite3.sqlite_version)"
python contract_study.py --preflight
python contract_report.py --check
python signed_ids.py --check
python robust_replay.py --check
python -m unittest tests.research.test_contract -v
```

The preflight checks 1,200 task–database combinations against separate Python and SQL reference implementations. The other checks validate stored outcomes against new executions of the recorded SQL. A hash mismatch, absent model branch or changed output is a failure. Preserve the sealed data and inspect the differing version or file before drawing conclusions.

## Three-minute demo

```powershell
python robust_replay.py --task parcel.late --budget 1
python robust_replay.py --task parcel.late --budget 2
python robust_replay.py --task parcel.late --budget 2 --rule raw
python robust_replay.py --task transit.transfer --source qwen2:7b
```

1. The Qwen2 draft fails the public examples. With one call it returns `public_withheld`.
2. With a second call the registered rule returns `released`. The revision correctly compares scan dates. Intersection removes any unregistered IDs and ensures sorted output.
3. The same revision without the rewrite reaches `signed_gate_withheld`. The gate failure ends the request.
4. The transfer query passes positive-ID checks and the first signed checks, but it discards valid stop 0. The public ID rotations trigger `rename_withheld`. Only `answer` contains releasable SQL. All withheld decisions return null.

For the earlier 24-start development replay, run `python contract_report.py --development` or `python contract_report.py --task support.reopened --rule registered`. The older inputs have already influenced design. Keep them separate from the new pilot.

## How to read the results

Each row below allows at most two model calls per start. An audit failure counts as a wrong release. Coverage = (verified + wrong) / starts. Verified yield = verified / starts. Risk = wrong / released, stored as null when no answer is released. Utility is an illustrative value of +1 per verified release, −2 per wrong release and −0.05 per extra call, divided by starts.

| Experiment and policy | Verified | Wrong | Held | Coverage | Risk | Calls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Development raw | 4 | 0 | 20 | 16.7% | 0/4 | 45 |
| Development registered | 6 | 0 | 18 | 25.0% | 0/6 | 43 |
| Primary raw | 7 | 2 | 31 | 22.5% | 2/9 | 75 |
| Primary distinct | 10 | 2 | 28 | 30.0% | 2/12 | 74 |
| Primary registered | 18 | 0 | 22 | 45.0% | 0/18 | 61 |
| Signed audit, registered | 15 | 3 | 22 | 45.0% | 3/18 | 61 |
| Signed audit, registered with eight extra checks | 15 | 1 | 24 | 40.0% | 1/16 | 61 |
| Final challenge, raw | 7 | 0 | 33 | 17.5% | 0/7 | 75 |
| Final challenge, distinct | 10 | 0 | 30 | 25.0% | 0/10 | 74 |
| Final challenge, registered | 15 | 0 | 25 | 37.5% | 0/15 | 61 |

**The same 40 starts appear in the primary and follow-up studies.** The follow-ups use earlier errors to design new checks and give exploratory evidence. Do not add their counts together. The comparison charges only calls reached by the policy. Data collection physically generated 40 drafts and 35 revisions, with zero empty completions. Both starting models can share tasks, which makes treating 40 observations as independent questionable.

## Provenance and data flow

- `contract_tasks.py` defines the domains, questions, deterministic fixtures and oracles. `id_contract.py` transforms a candidate before any verification. The raw fallback must pass the same checks. Changing the verifier to sort observed rows would be a different experiment.
- `results/contract/lock.json` records the pre-collection inputs, fixture fingerprints, options and pinned model digests. This was a local freeze on 22 December 2026. `calls.jsonl` stores the complete model outputs and prompts. `seal.json` checks the model log and primary lock with normalized line endings. These files allow integrity checks and provide no independent timestamp attestation.
- `contract_study.py` validates the exact model-major draft sequence and revisions. Public seeds 0–3 alone may supply feedback. Gate seeds 120–127 can only authorize a release or veto it. `contract_report.py` fixes all policy decisions before audit seeds 620–667 and writes paired outcomes in `report.json`.
- `signed_ids.py` adds eight signed cases (2200–2207). `signed.json` compares releases with and without these checks on 48 distinct audit seeds (5300–5347). Three Qwen2 releases failed before the new gate. The gate caught `league.total` and `transit.window`. It missed `transit.transfer`.
- `robust_replay.py` then tests all six assignments per public input using cyclic shifts of (−1001, −1, 0, 1, 2, 1001). It accepts only if all 24 cases pass. The change was defined in `robust_plan.json` before the additional challenge, after the signed study. `robust.json` grades the already selected releases with 96 more seeds per domain (8000–8095). Seeds 8040 and 8080 coincide for transit. The 960 generated cases contain 959 distinct databases. The regression suite reruns the deduplicated transit comparison.
- The new checks run entirely against synthetic SQLite data. All extra checks are terminal and consume no model calls. CPU cost can rise. This comparison does not measure live end-to-end latency. No learned ranking or TabPFN claim follows from this experiment.

## Optional independent collection

Use a separate directory and machine-local Ollama with the exact `qwen2:7b` and `qwen3:8b` digests in the lock. No model weights, downloads or credentials are bundled. Select a fresh integer for a replication. A sealed collection refuses to restart. The collector resumes a verified, incomplete prefix only.

```powershell
python contract_study.py --replicate 1 --collect --port 21640
python contract_report.py --replicate 1 --write
python contract_report.py --replicate 1 --check
```

This writes the new log and primary report under `runtime/replica-1`. Model outputs may differ between runtimes. The signed and final checks in this release target the original sealed log only. For another experiment use a new protocol, separate data and untouched study inputs.

## Before submission

The manuscript is an exploratory working paper. A stronger test would freeze the final rule before collecting new data, use independent multi-table schemas, measure added SQL verification time and report paired outcomes across model versions. Include counterexamples involving meaningful rank and duplicate rows as out-of-scope controls. Keep the 40 starts here for development only in that next experiment.
