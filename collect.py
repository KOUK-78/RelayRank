"""Produce a separate paired pilot log. Runs one model at a time."""
from pathlib import Path
import argparse
import json
from models import MODELS, private_server, generate, fingerprint, ROOT, DIGESTS
from tasks import QUESTIONS, prompt, check, revision_prompt


def collect(logfile, port, reuse_initial):
    index = {}
    if logfile.exists():
        for raw in logfile.read_text(encoding="utf8").splitlines():
            row = json.loads(raw)
            if DIGESTS.get(row["model"]) != row["digest"]:
                raise ValueError("Model mismatch in resume file")
            index[row["model"], row["prompt_hash"]] = row

    def sample(task, model, text, branch, source_model, cached=None):
        key = model, fingerprint(text)
        if key not in index:
            record = cached if cached is not None else generate(port, model, text)
            record.update(task=task, branch=branch, source_model=source_model)
            with logfile.open("a", encoding="utf8") as out:
                out.write(json.dumps(record) + "\n")
            index[key] = record
            print(task, model, branch, record["wall_ms"], "ms", flush=True)
        return index[key]["sql"]

    if reuse_initial:
        task = next(iter(QUESTIONS))
        for line in (ROOT/"smoke_results.jsonl").read_text(encoding="utf8").splitlines()[1:]:
            row = json.loads(line)
            if row["call"] == 1:
                model = row["model"]
                row.update(digest=DIGESTS[model], prompt_hash=fingerprint(prompt(task)), origin="prior smoke")
                row.pop("checks")
                sample(task, model, prompt(task), "draft", model, row)

    with private_server(port):
        # Grouping reduces reloads. These are paired quality observations, not deployment timings.
        for model in MODELS:
            for task in QUESTIONS:
                sample(task, model, prompt(task), "draft", model)
        for target in reversed(MODELS):
            for source in MODELS:
                for task in QUESTIONS:
                    draft = index[source, fingerprint(prompt(task))]["sql"]
                    evidence = check(task, draft)
                    text = revision_prompt(task, draft, evidence)
                    branch = "repair" if target == source else "switch"
                    sample(task, target, text, branch, source)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=21571)
    parser.add_argument("--out", type=Path, default=Path("new_trial.jsonl"))
    parser.add_argument("--reuse-initial", action="store_true")
    args = parser.parse_args()
    collect(args.out, args.port, args.reuse_initial)
