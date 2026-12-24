# Contributing to RelayRank

Read [the architecture guide](docs/ARCHITECTURE.md) and set up the [replay environment](docs/REPRODUCE.md). Keep the standard-library CLI usable without an inference server.

## Change checklist

1. Choose a small reproducible case. For example, a student who submitted both assignments must be excluded from a query asking for students who never submitted the first.
2. Add a failing test under `tests/core/` or `tests/research/` before fixing a behavior. For Studio changes exercise both viewport sizes with `tests/web/test_browser.cjs`.
3. Run `python -m unittest discover -v`, `python -m experiments.v5.check_report` and `python deploy.py --smoke` from the project root.
4. Explain what changed, which checks ran and what remains uncertain. Include before and after counts for any change affecting release decisions.

## Experiments

Run `python tools/check_release.py` in a Git checkout to check tracked paths and relative Markdown links. In a source ZIP, run this check immediately after extraction, before creating a local environment or runtime files. The checker inspects the full extracted directory when Git metadata is absent.

Six frozen files retain a trailing blank line from collection. Their hashes are recorded in the experiment manifests. Avoid applying whitespace cleanup to protocols or previously measured programs.

Use a new versioned folder and report for a changed method. Record the comparison, sampling rule, model budget, decision inputs, stopping rule and grading procedure before collecting outputs. Keep previously measured results intact. Separate the fraction answered from the fraction matched and report the failure count among releases.

Run only on controlled local inputs. Keep SQL predictions from external data, raw benchmark files, tokens, model weights and local histories out of commits and issue reports. Share minimal synthetic reproductions. For a suspected security defect, use a private channel with the repository owner and omit sensitive details from public issues.
