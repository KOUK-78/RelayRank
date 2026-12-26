# RelayRank v0.6.0-rc.1

Local release candidate · 26 December 2026 · [Quick start](README.md) · [Verification](docs/REPRODUCE.md)

## GitHub release notes

RelayRank compares SQL drafts under a fixed call budget and can withhold answers when checks fail. Run the offline demo with `python main.py --calls 1` and `python main.py --calls 2`. The first run abstains. The second releases a corrected query.

### Included in this candidate

- [V8 voting and transfer](experiments/v8/RESULTS.md) with 240 new generation attempts and a failed single-column intervention. No low-risk claim. Check the aggregate arithmetic with `python -m experiments.v8.check`.
- [V7 replay](experiments/v7/RESULTS.md), [V6 local diagnostics](experiments/v6/LIVE.md) and a separate [planned study](experiments/v6/PLAN.md). Inspect all comparisons in Studio or export a standalone report with `python export_dashboard.py runtime-dashboard.html`.

- A two-wave study across 400 Spider training questions and 100 databases. Recompute the paired comparisons with `python -m experiments.v5.check_report`.
- A V5 hybrid that ranks stable agreements using TabPFN, visible database variants and syntax checks. It matched 27/30 releases on the additional 50 schemas, tying TabPFN. The planned comparisons did not establish an improvement.
- An offline research journal, reorganized browser and Python tests, architecture diagrams, a reproduction guide and attribution metadata.
- A pinned replay environment for CPython 3.14. The standard-library CLI still supports Python 3.11+ with SQLite 3.37+.

### Compatibility and limits

The experimental selector remains outside the default application path. Test entry points moved under `tests/` and user guides under `docs/guides/`. Scripts used by frozen protocols retain their original paths. No raw external databases, private predictions, model weights or credentials are included. Reproducing every individual grade requires additional local inputs.

## Maintainer checklist

The proposed branch is `release/v0.6.0-rc.1`. No tag or GitHub release is implied.

1. Review the candidate diff against the current upstream and verify redistribution scope in [NOTICE.md](NOTICE.md).
2. Confirm publication timing and approval separately. Keep anonymous research material and review records outside the public repository.
3. Once authorized, run the [workflow](.github/workflows/replay.yml) on the proposed commit. Require both the Windows replay and Linux container jobs to pass before tagging.
4. Use the verified commit for the prerelease, include the source archive and provide its SHA-256 digest. Do not publish a working directory containing runtime state.

Suggested repository description — Local text-to-SQL routing with a two-call budget, SQLite verification, abstention and reproducible cross-schema experiments.

Suggested topics — `text-to-sql`, `sqlite`, `selective-prediction`, `llm-evaluation`, `model-routing`, `tabpfn`.
