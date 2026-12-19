from argparse import ArgumentParser
from models import fingerprint, replay_index
from tasks import QUESTIONS, check, prompt, revision_prompt


def run(calls):
    if type(calls) is not int or calls not in (1, 2):
        raise ValueError("Choose one or two calls")
    task = "college.never_submitted.v1"
    records = replay_index()
    first, second = "qwen2:7b", "qwen3:8b"
    message = prompt(task)
    print(QUESTIONS[task])
    for attempt, model in enumerate((first, second), start=1):
        row = records[model, fingerprint(message)]
        sql = row["sql"]
        print(f"Attempt {attempt} | {model} | replay")
        print(sql)
        base = check(task, sql)
        tests = base + check(task, sql, extra=True)
        for test in tests:
            print(f"  {test.check_id}: {test.verdict}")
        if len(tests) == 4 and all(t.verdict == "pass" for t in tests):
            return "ACCEPT"
        if attempt >= calls:
            return "ABSTAIN"
        message = revision_prompt(task, sql, base)
        print("SWITCH")


if __name__ == "__main__":
    parser = ArgumentParser(description="Replay one recorded SQL routing decision.")
    parser.add_argument("--calls", type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    print(run(args.calls))
