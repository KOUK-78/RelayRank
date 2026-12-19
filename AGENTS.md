# Working on RelayRank

RelayRank routes SQL drafts across local models with a one- or two-call budget. This directory is the Git root. Python 3.11+ and SQLite 3.37+ support the replay CLI. Use the pinned packages in `requirements.txt` for Studio and the complete suite.

## Source map

- `day1.py`, `practice.py`, `mastery.py`, `week1.py` and `tasks.py` cover the college exercise. The three college questions have a separate schema.
- `catalog.py`, `models.py` and `diagnostics.py` define the six-domain inputs, prompt fingerprints and recorded generations.
- `verify_sql.py` and `stress.py` implement public checks, the optional release gate and independent grading. `relay.py` owns the bounded serving loop.
- `rank.py` and `learned.py` implement ranking. `policy.py` owns posterior decisions. `study.py` and `ablation.py` retain the original and follow-up protocols. `week2.py` builds the comparative report.
- `studio.py` serves `web/` on loopback. `main.py` and `api.py` expose the separate research API. `plan.json` defines the learning milestones.
- `tabular.py` runs the matched binary comparison. `holdout.py`, `PROTOCOL.md` and `results/protocol_lock.json` define the frozen library pilot. `week3.py` regenerates that report, including separately labeled post-hoc checks.
- `sessions.py`, `coach.py` and `practice.template.html` build the offline course. CLI exercises under `runtime/lessons` belong to the learner. Never replace a learner's work with a reference answer.

## Run and verify

Use the environment's Python in the repository root. On Windows the launcher is `Start_RelayRank.cmd`.

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -v
python mastery.py
python week2.py --check
python week3.py --check
python coach.py --html runtime-practice.html
node test_practice.cjs runtime-practice.html
python studio.py --port 8792 --open
```

Use an available port for a second instance. For a UI change, verify the two-call support replay, the one-call refusal, a ranking trace, and the lesson pages. Check both wide and narrow windows. Keep the local demo usable with no Ollama installation. Keep changes to related files and report any verification you could not run.

## Data and experimental integrity

- Preserve the archived JSONL inputs. Use distinct paths for a new collection and record the prompt, model digest, sampling settings and evaluation split.
- Filter out the complete target schema family before creating training labels or fitting scaling parameters. At decision time use only observations available before a revision. Never use target audit results in a prompt or a feature.
- Keep missing comparisons separate from observed ties. Report verified, wrong, withheld, coverage, selective risk and calls together. Risk is undefined if nothing is released. Label simulations, replays and live runs distinctly.
- Changing a protocol requires regenerated evidence and a description of what changed. Run `python week2.py --write` to refresh the Week 2 exports after intentional changes. Check the resulting diff.
- Keep verification isolated to synthetic, in-memory, read-only test queries with execution bounds. Only release a passing answer within budget. Keep rejected drafts clearly labeled.
- Keep credentials, runtime databases, virtual environments, caches and personal data out of commits and shared bundles. Keep learner scores separate from worked solutions.
- Use `python holdout.py` for replay. Preserve the original freeze and pilot log. Begin a separate protocol and data file for a changed study. Checkpoints are optional and remain outside the project. Record unavailability when no real model was run.
