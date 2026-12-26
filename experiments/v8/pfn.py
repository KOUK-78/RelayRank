"""Reuse the V3 official offline scorer with the identical training roster."""
from pathlib import Path
import sys

import router3_pfn as scorer


def main(folder, archive):
    train = archive/"runtime/router_v3/train.json"
    if scorer.sha(train)!=scorer.json.loads((scorer.OUT/"panel.json").read_text())["train"]:
        raise ValueError("Training data differ")
    target = folder/"train.json"
    if not target.exists():
        with target.open("xb") as f:
            f.write(train.read_bytes())
    scorer.RUN = folder
    scorer.score()


if __name__=="__main__":
    main(*(Path(s) for s in sys.argv[1:]))
