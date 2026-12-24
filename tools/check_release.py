"""Check tracked paths, relative Markdown links and the scope of the public release."""
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {".env", "runtime", "data", "node_modules", "__pycache__", ".aws",
            "private_adjudication", "reviews", "archive", ".ssh"}
SUFFIXES = {".sqlite", ".sqlite3", ".db", ".pem", ".token", ".key", ".ckpt", ".pt",
            ".safetensors", ".zip", ".tex", ".pdf", ".log", ".pyc"}
REQUIRED = {"README.md", "LICENSE", "NOTICE.md", "CITATION.cff", "CONTRIBUTING.md",
            "docs/ARCHITECTURE.md", "docs/REPRODUCE.md", ".github/workflows/replay.yml",
            "results/router_v5/report.json", "experiments/v5/check_report.py"}
BANNED = {"PAPER_REVIEW.md", "IEEE_ROADMAP.md", ".github/workflows/paper.yml",
          "results/external/decisions.json", "docs/contract-study.html", "experiments/v5/blind.py"}


def main():
    if (ROOT / ".git").exists():
        raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
        files = set(raw.decode().strip("\0").split("\0"))
    else:
        files = {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()
                 and "__pycache__" not in p.parts}
    errors = [f"Missing {name}" for name in REQUIRED - files]
    for name in sorted(files):
        path = ROOT / name
        parts = Path(name).parts
        if (name in BANNED or EXCLUDED.intersection(parts) or path.suffix.lower() in SUFFIXES
                or any(t.startswith((".venv", ".env.")) for t in parts)
                or name.startswith("results/external/") and path.suffix == ".jsonl"):
            errors.append(f"Excluded path {name}")
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(ROOT):
            errors.append(f"Invalid path {name}")
            continue
        if path.suffix.lower() != ".md":
            continue
        doc = path.read_text(encoding="utf-8-sig")
        for ref in re.findall(r"\]\(([^)#]+)", doc):
            if ":" in ref:
                continue
            dest = (path.parent / unquote(ref)).resolve()
            if not dest.is_relative_to(ROOT):
                errors.append(f"Outside repository {name} -> {ref}")
                continue
            key = dest.relative_to(ROOT).as_posix()
            if key not in files and not any(f.startswith(key + "/") for f in files):
                errors.append(f"Broken link {name} -> {ref}")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Checked {len(files)} files, release paths and relative Markdown links.")


if __name__ == "__main__":
    main()
