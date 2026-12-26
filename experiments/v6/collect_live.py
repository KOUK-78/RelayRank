"""Record paired one-call decisions privately. No reserved labels are used here."""
import argparse
import json
from pathlib import Path
import platform

from catalog import QUESTIONS
from models import MODELS, DIGESTS, OPTIONS, private_server
from relay_smoke import request
from .live import decide, preload


def schedule():
    for model in MODELS:
        for repeat in range(2):
            for index, task in enumerate(QUESTIONS):
                styles = ("original", "predicate")
                for style in styles[::-1] if (index + repeat) % 2 else styles:
                    yield model, repeat, task, style


def collect(output, port):
    with output.open("x", encoding="utf8") as stream, private_server(port):
        def save(row):
            stream.write(json.dumps(row) + "\n")
            stream.flush()
        save(dict(digests=DIGESTS, options=OPTIONS, python=platform.python_version(),
                  ollama=request(port, "/api/version")["version"]))
        current = None
        for i, (model, repeat, task, style) in enumerate(schedule(), 1):
            if current != model:
                current = model
                duration = preload(port, model)
                print("Load", model, duration, flush=True)
                save(dict(model=model, startup_ms=duration))
            row, sql = decide(port, model, task, style)
            save(dict(row, repeat=repeat, candidate=sql))
            print(i, model, task, style, row["reason"], round(row["elapsed_ms"]), flush=True)
            if "error" in row:
                raise RuntimeError("Incomplete collection. Aborting without retry.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--port", type=int, default=21988)
    args = parser.parse_args()
    collect(args.output, args.port)
