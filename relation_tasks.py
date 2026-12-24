"""Two synthetic three-table suites. Independent Python labels and reference queries."""
from dataclasses import dataclass
from random import Random
from models import fingerprint
from verify_sql import execute_fixture

PUBLIC = tuple(range(24))
GATE = tuple(range(100, 132))
AUDIT = tuple(range(1000, 1096))


@dataclass(frozen=True)
class Schema:
    root: str
    a: str
    x: str
    b: str
    y: str
    chain: bool

    @property
    def key(self):
        return "link_id" if self.chain else "owner_id"

    @property
    def ddl(self):
        return (f"CREATE TABLE {self.root}(id INTEGER PRIMARY KEY); "
                f"CREATE TABLE {self.a}(id INTEGER PRIMARY KEY, owner_id INTEGER, {self.x} INTEGER); "
                f"CREATE TABLE {self.b}({self.key} INTEGER, {self.y} INTEGER);")

    @property
    def facts(self):
        first = f"{self.a} u WHERE u.owner_id=p.id"
        second = (f"{self.b} v JOIN {self.a} w ON w.id=v.link_id WHERE w.owner_id=p.id"
                  if self.chain else f"{self.b} v WHERE v.owner_id=p.id")
        return first, second


# Parallel records point at the parent. Chain records point at an intermediate entity.
PARALLEL = (
    ("shops", "receipts", "units", "returns_log", "units_back"),
    ("stations", "arrivals", "delay", "outages", "minutes"),
    ("farms", "crops", "yield_kg", "orders", "kg"),
    ("hotels", "visits", "nights", "ratings", "stars"),
    ("schools", "classes", "capacity", "clubs", "members"),
    ("machines", "runs", "duration", "repairs", "hours"),
    ("libraries", "issues", "books", "donations", "quantity"),
    ("warehouses", "deliveries", "boxes", "dispatches", "cartons"),
)
CHAIN = (
    ("studios", "films", "length", "reviews", "score"),
    ("campuses", "buildings", "floors", "rooms", "desks"),
    ("vendors", "products", "cost", "sales", "quantity"),
    ("airports", "flights", "delay", "bookings", "seats"),
    ("leagues", "teams", "rank_no", "matches", "goals"),
    ("departments", "projects", "budget", "milestones", "days"),
    ("galleries", "shows", "duration", "tickets", "price"),
    ("forests", "paths", "distance", "surveys", "sightings"),
)
SCHEMAS = {r[0]: Schema(*r, chain) for chain, rows in ((False, PARALLEL), (True, CHAIN)) for r in rows}
KINDS = ("max", "distinct", "both", "exception", "balance", "fewer", "uniform", "empty",
         "window", "every", "larger", "mean", "common", "exclusive", "combined", "majority")
# Each construction occurs twice per suite. No template is fitted to outcomes.
TASKS = {f"{name}.{KINDS[(i + j * 4) % 16]}": (d, KINDS[(i + j * 4) % 16], 2 + (i + j) % 4)
         for i, (name, d) in enumerate(SCHEMAS.items()) for j in range(4)}


def question(task):
    d, kind, k = TASKS[task]
    x, y = d.x, d.y
    return {
        "max": f"the maximum {x} is exactly {k}",
        "distinct": f"at least 2 distinct {y} values occur",
        "both": f"some {x} is at most {k} and some {y} is greater than {k}",
        "exception": f"some {x} is greater than {k} and no {y} is greater than {k}",
        "balance": f"the total {x} exceeds the total {y}. An empty sum is zero",
        "fewer": f"there are fewer known {x} values than known {y} values, counting repetitions",
        "uniform": f"at least 2 known {y} values occur and all known {y} values are identical",
        "empty": f"there is no known {x} value, including when there are no related rows",
        "window": f"some {y} is at least {k} and strictly below {k+3}",
        "every": f"at least one {d.a} row exists and EVERY such row has {x} at most {k}. A NULL disqualifies it",
        "larger": f"some {y} is greater than at least one {x}",
        "mean": f"the average of known {y} values is strictly greater than {k}",
        "common": f"the sets of known {x} and {y} values have a value in common",
        "exclusive": f"exactly one of two statements holds: some {x} equals {k}, some {y} equals {k}",
        "combined": f"the sum of the {x} total and the {y} total exceeds {k}. An empty sum is zero",
        "majority": f"strictly more than half of the known {y} values exceed {k}, with at least one known value",
    }[kind]


def prompt(task):
    d = TASKS[task][0]
    link = (f"{d.b}.link_id references {d.a}.id. Include all matching children across those rows."
            if d.chain else f"{d.b}.owner_id independently references {d.root}.id.")
    return (f"SQLite schema:\n{d.ddl}\n{d.a}.owner_id references {d.root}.id. {link} "
            f"Return registered {d.root} IDs for which {question(task)}. "
            "Ignore dangling references. IDs can be zero or negative. Ignore NULL values unless stated. "
            "Count repeated facts. Return one ascending, unique integer ID column using one SELECT. "
            "No WITH or windows. Allowed functions COUNT, SUM, MIN, MAX, AVG, COALESCE, IFNULL. "
            "Return JSON with only key sql.")


def fixture(family, seed):
    d = SCHEMAS[family]
    rng = Random(int(fingerprint(f"relation-v1/{family}/{seed}")[:16], 16))
    n = 6 if seed < 1000 else 3 + seed % 8
    ids = [-1, 0, seed + 3000] + rng.sample(range(-300, -10), n - 3)
    rng.shuffle(ids)
    choices = (None, None, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9) if seed < 1000 else (
        None, None, 0, 1, 2, 3, 4, 5, 7, 10, 11, 19)
    rows = []
    for i in [*ids, None, 90001]:
        for _ in range(rng.randrange(5)):
            rows.append((len(rows) + 200, i, rng.choice(choices)))
    if seed == 0:
        rows = []
    rng.shuffle(rows)
    keys = [a for a, _, _ in rows] if d.chain else ids
    other = [(i, rng.choice(choices)) for i in [*keys, None, 90002]
             for _ in range(rng.randrange(4))]
    if other:
        other.extend(rng.choices(other, k=seed % 4))
    if seed == 1:
        other = []
    rng.shuffle(other)
    return {d.root: [(i,) for i in ids], d.a: rows, d.b: other}


def matches(kind, k, left, right):
    a = [x for x in left if x is not None]
    b = [y for y in right if y is not None]
    if kind == "max":
        return max(a, default=None) == k
    if kind == "distinct":
        return len(set(b)) >= 2
    if kind == "both":
        return any(x <= k for x in a) and any(y > k for y in b)
    if kind == "exception":
        return any(x > k for x in a) and not any(y > k for y in b)
    if kind == "balance":
        return sum(a) > sum(b)
    if kind == "fewer":
        return len(a) < len(b)
    if kind == "uniform":
        return len(b) >= 2 and len(set(b)) == 1
    if kind == "empty":
        return not a
    if kind == "window":
        return any(k <= y < k + 3 for y in b)
    if kind == "every":
        return bool(left) and all(x is not None and x <= k for x in left)
    if kind == "larger":
        return any(y > x for y in b for x in a)
    if kind == "mean":
        return sum(b) > len(b) * k
    if kind == "common":
        return bool(set(a) & set(b))
    if kind == "exclusive":
        return (k in a) != (k in b)
    if kind == "combined":
        return sum(a) + sum(b) > k
    if kind == "majority":
        return 2 * sum(y > k for y in b) > len(b)
    raise KeyError(kind)


def expected(task, data):
    d, kind, k = TASKS[task]
    result = []
    for i, in data[d.root]:
        left = {j: x for j, owner, x in data[d.a] if owner == i}
        keys = set(left) if d.chain else {i}
        right = [y for owner, y in data[d.b] if owner in keys]
        if matches(kind, k, list(left.values()), right):
            result.append(i)
    return sorted(result)


def reference(task):
    """Test oracle only. No reference queries are consumed by the candidate generator."""
    d, kind, k = TASKS[task]
    a, b = d.facts
    x, y = "u." + d.x, "v." + d.y
    sa = f"COALESCE((SELECT SUM({x}) FROM {a}),0)"
    sb = f"COALESCE((SELECT SUM({y}) FROM {b}),0)"
    predicate = {
        "max": f"(SELECT MAX({x}) FROM {a})={k}",
        "distinct": f"(SELECT COUNT(DISTINCT {y}) FROM {b})>=2",
        "both": f"EXISTS(SELECT 1 FROM {a} AND {x}<={k}) AND EXISTS(SELECT 1 FROM {b} AND {y}>{k})",
        "exception": f"EXISTS(SELECT 1 FROM {a} AND {x}>{k}) AND NOT EXISTS(SELECT 1 FROM {b} AND {y}>{k})",
        "balance": f"{sa}>{sb}",
        "fewer": f"(SELECT COUNT({x}) FROM {a})<(SELECT COUNT({y}) FROM {b})",
        "uniform": f"(SELECT COUNT({y}) FROM {b})>=2 AND (SELECT MIN({y})=MAX({y}) FROM {b})",
        "empty": f"NOT EXISTS(SELECT 1 FROM {a} AND {x} IS NOT NULL)",
        "window": f"EXISTS(SELECT 1 FROM {b} AND {y}>={k} AND {y}<{k+3})",
        "every": f"EXISTS(SELECT 1 FROM {a}) AND NOT EXISTS(SELECT 1 FROM {a} AND ({x} IS NULL OR {x}>{k}))",
        "larger": f"(SELECT MAX({y}) FROM {b})>(SELECT MIN({x}) FROM {a})",
        "mean": f"(SELECT AVG({y}) FROM {b})>{k}",
        "common": f"EXISTS(SELECT 1 FROM {a} AND {x} IN (SELECT {y} FROM {b}))",
        "exclusive": f"EXISTS(SELECT 1 FROM {a} AND {x}={k})<>EXISTS(SELECT 1 FROM {b} AND {y}={k})",
        "combined": f"{sa}+{sb}>{k}",
        "majority": f"(SELECT 2*SUM(CASE WHEN {y}>{k} THEN 1 ELSE 0 END)>COUNT({y}) FROM {b})",
    }[kind]
    return f"SELECT p.id FROM {d.root} p WHERE {predicate} ORDER BY p.id"


def check(task, data, sql):
    return execute_fixture(TASKS[task][0].ddl, data, sql) == expected(task, data)


def preflight():
    seeds = PUBLIC + GATE + AUDIT
    counts = {}
    for family in SCHEMAS:
        if len({str(fixture(family, n)) for n in seeds}) != len(seeds):
            raise ValueError(f"Duplicate database in {family}")
    for task in TASKS:
        positives = []
        for n in seeds:
            data = fixture(task.split(".")[0], n)
            if not check(task, data, reference(task)):
                raise ValueError((task, n))
            positives.append(len(expected(task, data)))
        counts[task] = (sum(positives[:len(PUBLIC)]), sum(positives[-len(AUDIT):]))
    return counts
