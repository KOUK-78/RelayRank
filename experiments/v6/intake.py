"""Count local development assets. No source is approved by a file count."""
from collections import defaultdict
import json
from pathlib import Path
import sys
from .protocol import SIZE, PER_SOURCE, SOURCES


def inventory(root):
    root = Path(root) / "data"
    sources = {}
    for name, path in (("Spider train", root/"router_v3/questions.json"),
                       ("Spider dev", root/"development/spider/dev.json"),
                       ("BIRD dev", root/"development/bird/dev.json")):
        rows = json.loads(path.read_text(encoding="utf8"))
        unique = defaultdict(set)
        for row in rows:
            q = " ".join(row["question"].casefold().split())
            if q:
                unique[row["db_id"]].add(q)
        if name == "Spider train":
            files = {p.parent.name for p in (root/"router_v4").glob("*/original.sqlite")}
            files.update(p.stem for p in path.parent.glob("*.sqlite"))
        else:
            files = {p.stem for p in path.parent.glob("*.sqlite")}
        sources[name] = dict(questions=len(rows), databases=len(unique),
                             staged_originals=len(files & unique.keys()),
                             staged_with_40=sum(len(unique[k]) >= SIZE for k in files & unique.keys()))
    return dict(status="development_only", sources=sources, approved_families=0,
                required_sources=SOURCES, required_families=SOURCES*PER_SOURCE,
                required_questions=SOURCES*PER_SOURCE*SIZE, new_attempts=0)


if __name__ == "__main__":
    print(json.dumps(inventory(sys.argv[1]), indent=2))
