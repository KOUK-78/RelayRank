"""Fixed task set. All identifiers and entities are synthetic."""
from models import MODELS, ROOT, DIGESTS, fingerprint, generate, private_server
import json
from pathlib import Path

SCHEMAS = {
    "rental": "CREATE TABLE bikes(id INTEGER PRIMARY KEY); CREATE TABLE rentals(bike_id INTEGER, started INTEGER NOT NULL, ended INTEGER);",
    "shop": "CREATE TABLE orders(id INTEGER PRIMARY KEY); CREATE TABLE payments(order_id INTEGER, amount INTEGER NOT NULL); CREATE TABLE refunds(order_id INTEGER, amount INTEGER NOT NULL);",
    "support": "CREATE TABLE tickets(id INTEGER PRIMARY KEY); CREATE TABLE updates(seq INTEGER PRIMARY KEY, ticket_id INTEGER, closed INTEGER NOT NULL);",
    "graph": "CREATE TABLE cities(id INTEGER PRIMARY KEY); CREATE TABLE routes(src INTEGER, dst INTEGER);",
    "course": "CREATE TABLE learners(id INTEGER PRIMARY KEY); CREATE TABLE required(skill INTEGER PRIMARY KEY); CREATE TABLE earned(learner_id INTEGER, skill INTEGER);",
    "inventory": "CREATE TABLE items(id INTEGER PRIMARY KEY, category INTEGER NOT NULL, stock INTEGER);"
}
QUESTIONS = {
    "rental.available": "Return bike IDs with no rental active at time 5. The start is inclusive and end exclusive. A NULL end is ongoing. Include bikes never rented.",
    "rental.overlap": "Return bike IDs with two distinct rental rows overlapping in time. Equal duplicate rows are distinct rentals. Start is inclusive, end exclusive, and NULL end means ongoing.",
    "shop.net": "Return order IDs whose total payments exceed total refunds. Include duplicates in each total. A missing total is zero.",
    "shop.balanced": "Return order IDs that have a payment and whose total payments exactly equal total refunds. Include repeated rows. Missing refunds sum to zero.",
    "support.latest": "Return ticket IDs whose most recent update has closed=1. Higher seq means more recent. Ignore tickets without updates.",
    "support.reopened": "Return ticket IDs with a closed=1 update immediately followed by a closed=0 update in that ticket's own sequence order, even if closed again later.",
    "graph.two": "Return city IDs reachable from city 1 by a two-edge directed path but not by a direct edge. Exclude city 1. Only registered cities may occur on a path.",
    "graph.oneway": "Return city IDs with at least one outgoing edge to another registered city for which the reverse edge is absent. Ignore self loops and NULL endpoints.",
    "course.all": "Return learner IDs who earned every required skill. Extra skills are allowed. When nothing is required, include all learners.",
    "course.one": "Return learner IDs missing exactly one required skill. Extra skills, duplicate rows and NULL skills do not count.",
    "inventory.second": "Return item IDs tied for second-highest distinct non-NULL stock within their own category. Omit categories with fewer than two distinct known stock values.",
    "inventory.high": "Return item IDs whose known stock is strictly greater than the average of the other known stock values in the same category. Omit items with no known peers."
}
LOG = ROOT / "routing_records.jsonl"


def message(task, draft=None):
    schema = SCHEMAS[task.split(".")[0]]
    text = (f"SQLite schema:\n{schema}\nTask: {QUESTIONS[task]}\n"
            "Return unique integer IDs in one column, ascending order. Use one read-only SELECT, "
            "no WITH, no window functions. Allowed functions: COUNT, MIN, MAX, SUM, AVG, COALESCE, IFNULL. "
            "Return JSON with the single key sql.")
    if draft is not None:
        text += ("\nReview this candidate and return a corrected full SELECT. Check duplicates, "
                 "missing rows, NULL values and boundary conditions. No explanation.\n" + draft)
    return text


def load_rows(path=LOG):
    index = {}
    for line in path.read_text(encoding="utf8").splitlines():
        r = json.loads(line)
        if DIGESTS.get(r["model"]) != r["digest"]:
            raise ValueError("Unexpected model version")
        key = r["model"], r["prompt_hash"]
        if key in index:
            raise ValueError("Repeated model and prompt key")
        index[key] = r
    return index


def collect(path, port):
    index = load_rows(path) if path.exists() else {}

    def sample(task, source, target, text, branch):
        k = target, fingerprint(text)
        if k not in index:
            r = generate(port, target, text)
            r.update(task=task, source_model=source, branch=branch)
            with path.open("a", encoding="utf8") as f:
                f.write(json.dumps(r) + "\n")
            index[k] = r
            print(len(index), task, target, branch, round(r["wall_ms"]), flush=True)
        return index[k]["sql"]

    with private_server(port):
        drafts = {}
        for source in MODELS:
            for task in QUESTIONS:
                drafts[task, source] = sample(task, source, source, message(task), "draft")
        for target in reversed(MODELS):
            for source in MODELS:
                for task in QUESTIONS:
                    sample(task, source, target, message(task, drafts[task, source]),
                           "repair" if source == target else "switch")


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="Collect both revisions for synthetic SQL questions locally")
    p.add_argument("--out", type=Path, default=Path("new_routing_records.jsonl"))
    p.add_argument("--port", type=int, default=21579)
    args = p.parse_args()
    collect(args.out, args.port)
