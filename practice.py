"""Day 2. Replay with an explicit remaining-call budget and the Day 1 decision rule."""
from argparse import ArgumentParser
from mastery import next_action
from models import MODELS, fingerprint, replay_index
from tasks import check, prompt, revision_prompt


def replay(limit, task="college.never_submitted.v1"):
    if type(limit) is not int or limit not in (1, 2):
        raise ValueError("Choose one or two calls")
    index = replay_index()
    request = prompt(task)
    for used in range(1, limit + 1):
        model = MODELS[used - 1]
        sql = index[(model, fingerprint(request))]["sql"]
        base = check(task, sql)
        checks = [*base, *check(task, sql, extra=True)]
        action = next_action([c.verdict for c in checks], used, limit)
        yield {"model": model, "sql": sql, "action": action,
               "results": {c.check_id: c.verdict for c in checks}}
        if action != "SWITCH":
            break
        request = revision_prompt(task, sql, base)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--calls", type=int, choices=(1, 2), default=2)
    for attempt in replay(parser.parse_args().calls):
        print(attempt["model"], attempt["results"])
        print(attempt["action"])
