"""Create a coding exercise, run an edited solution or build the offline companion."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from sessions import DAYS, script

ROOT=Path(__file__).resolve().parent
WORK=ROOT/"runtime"/"lessons"


def starter(day, folder=WORK):
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/f"day{day:02}.py"
    if not path.exists():
        with path.open("x",encoding="utf-8") as out:
            out.write(script(day))
    return path


def examples(d):
    return ["solve("+", ".join(map(repr,args))+")  →  "+
            ("raises ValueError" if want=="!ValueError" else repr(want))
            for args,want in d["tests"]]


def render():
    lessons=[{**d,"starter":script(d["day"]),"examples":examples(d)} for d in DAYS]
    payload=json.dumps(lessons,ensure_ascii=True).replace("<",r"\u003c")
    return (ROOT/"practice.template.html").read_text(encoding="utf8").replace("@@DATA@@",payload)


def check(path, day, ask=input):
    """Only run the learner's own local exercise, on explicit CLI request."""
    try:
        result=subprocess.run([sys.executable,"-I",str(path)],timeout=15,check=False)
    except subprocess.TimeoutExpired:
        print("Time limit reached. Check loops and try again.")
        return False
    if result.returncode:
        return False
    d=DAYS[day-1]
    print(d["question"])
    for i,option in enumerate(d["options"],1):
        print(f"{i}. {option}")
    choice=ask("Choose 1, 2 or 3 > ").strip()
    passed=choice==str(d["key"]+1)
    print("Correct." if passed else "Try this concept again.",d["explain"])
    return passed


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("day",type=int,nargs="?",choices=range(1,len(DAYS)+1))
    parser.add_argument("--check",action="store_true",help="Run your local Python file and take its quiz")
    parser.add_argument("--html",type=Path,help="Build a self-contained offline HTML lesson book")
    args=parser.parse_args()
    if args.html:
        if args.day or args.check or args.html.suffix.lower()!=".html":
            parser.error("Use --html with an HTML path on its own.")
        if args.html.resolve()==(ROOT/"practice.template.html").resolve():
            parser.error("Choose a different path for the output.")
        args.html.write_text(render(),encoding="utf-8")
        return
    if not args.day:
        if args.check:
            parser.error("Choose a day to check.")
        for item in DAYS:
            print(f"{item['day']:2}. {item['title']}")
        return
    d=DAYS[args.day-1]
    path=starter(args.day)
    print(f"Day {args.day} / {d['title']}\n{d['why']}\n{d['goal']}",flush=True)
    if args.check:
        if not check(path,args.day):
            raise SystemExit(1)
    else:
        print("Edit solve() in",path)
        print("Run",f"python coach.py {args.day} --check")


if __name__=="__main__":
    main()
