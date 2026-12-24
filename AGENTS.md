# Working on RelayRank

Run project commands from this directory. Start with [the architecture](docs/ARCHITECTURE.md), [history](PROJECT_HISTORY.md), [verification guide](docs/REPRODUCE.md) and [contribution rules](CONTRIBUTING.md).

## Code and tests

- `main.py` and `api.py` use `engine.py`. Studio uses `studio.py` and `relay.py`. Preserve local replay without an inference server.
- Keep each change covered in `tests/core`, `tests/research` or `tests/web`. Check the desktop and mobile views after a UI change.
- Use `python -m unittest discover -v`, `python -m experiments.v5.check_report` and `python deploy.py --smoke`. Follow the [CI workflow](.github/workflows/replay.yml) for full replay checks.
- For development sessions, use `python research_log.py close --verify` after changes. Keep journal history local. If full verification cannot run, capture with `python research_log.py close` and record the missing checks.

## Research boundaries

Keep frozen inputs, scripts and protocols in place. Create a new version in `experiments/` for changed methods. Preserve abstentions, failed generations and missing grades. Report the batch size and model-call budget alongside risk and coverage. Do not expose reserved grades to the policy. Keep model weights, raw data, predictions, credentials, private review material and learner history outside the distribution.
