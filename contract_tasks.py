"""New synthetic domains for the registered-ID experiment. No historical tasks here."""
from dataclasses import dataclass
from random import Random
from models import fingerprint

PUBLIC = (0, 1, 2, 3)
GATE = tuple(range(120, 128))
AUDIT = tuple(range(620, 668))


@dataclass(frozen=True)
class Domain:
    parent: str
    child: str
    key: str
    fields: str
    values: tuple
    tasks: tuple

    @property
    def schema(self):
        cols = ", ".join(f"{f} INTEGER" for f in [self.key, *self.fields.split()])
        return f"CREATE TABLE {self.parent}(id INTEGER PRIMARY KEY); CREATE TABLE {self.child}({cols});"


DOMAINS = {
    "parcel": Domain("parcels", "scans", "parcel_id", "day status",
        ((1, 2, 4, 7, 9), (0, 1, 2, None)), (
        ("delivered", "at least one scan has status 2 on or before day 4.",
         "SELECT parcel_id FROM scans WHERE status=2 AND day<=4"),
        ("late", "there is a status 0 scan and a strictly later status 2 scan for this parcel.",
         "SELECT a.parcel_id FROM scans a JOIN scans b ON b.parcel_id=a.parcel_id WHERE a.status=0 AND b.status=2 AND a.day<b.day"))),
    "festival": Domain("passes", "entries", "pass_id", "hall day",
        ((1, 2, 3, None), (1, 2, 3)), (
        ("halls", "the pass was used in at least two different known halls, across any days.",
         "SELECT pass_id FROM entries GROUP BY pass_id HAVING COUNT(DISTINCT hall)>=2"),
        ("double", "on some day the pass was used in both hall 1 and hall 2.",
         "SELECT pass_id FROM entries WHERE hall IN (1,2) GROUP BY pass_id,day HAVING COUNT(DISTINCT hall)=2"))),
    "meter": Domain("meters", "readings", "meter_id", "watts",
        ((0, 1, 4, 5, 8, None),), (
        ("peak", "the maximum known watts is exactly 5.",
         "SELECT meter_id FROM readings GROUP BY meter_id HAVING MAX(watts)=5"),
        ("stable", "there are at least two known readings and the largest minus the smallest is at most 2. Count duplicates.",
         "SELECT meter_id FROM readings GROUP BY meter_id HAVING COUNT(watts)>=2 AND MAX(watts)-MIN(watts)<=2"))),
    "press": Domain("articles", "tags", "article_id", "tag",
        ((1, 2, 4, 7, None),), (
        ("only", "there is a tag 2 and no tag 7. Ignore NULL tags.",
         "SELECT a.id FROM articles a WHERE EXISTS(SELECT 1 FROM tags WHERE article_id=a.id AND tag=2) AND NOT EXISTS(SELECT 1 FROM tags WHERE article_id=a.id AND tag=7)"),
        ("untagged", "there are no non-NULL tags. Include articles with no tag rows.",
         "SELECT a.id FROM articles a WHERE NOT EXISTS(SELECT 1 FROM tags WHERE article_id=a.id AND tag IS NOT NULL)"))),
    "trail": Domain("trails", "closures", "trail_id", "first_day last_day",
        ((1, 2, 3, 5, 6, 7, 8), (0, 1, 3, None)), (
        ("closed", "a closure covers day 3. Both endpoints are inclusive. A NULL last_day means indefinite.",
         "SELECT trail_id FROM closures WHERE first_day<=3 AND (last_day IS NULL OR last_day>=3)"),
        ("free", "no closure intersects days 6 through 7. All intervals include both endpoints. NULL last_day means indefinite. Include trails without closures.",
         "SELECT a.id FROM trails a WHERE NOT EXISTS(SELECT 1 FROM closures WHERE trail_id=a.id AND first_day<=7 AND (last_day IS NULL OR last_day>=6))"))),
    "league": Domain("clubs", "games", "club_id", "points",
        ((-2, -1, 0, 1, 2, 4, None),), (
        ("total", "the sum of known points is at least 4. Include repeated rows.",
         "SELECT club_id FROM games GROUP BY club_id HAVING SUM(points)>=4"),
        ("losses", "negative scores outnumber positive scores. Ignore zero and NULL. Count duplicates.",
         "SELECT club_id FROM games GROUP BY club_id HAVING SUM(CASE WHEN points<0 THEN 1 WHEN points>0 THEN -1 ELSE 0 END)>0"))),
    "audio": Domain("tracks", "plays", "track_id", "listener seconds",
        ((1, 2, 3, None), (0, 5, 10, 12, 20)), (
        ("long", "some single play lasted at least 10 seconds. Listener may be NULL.",
         "SELECT track_id FROM plays WHERE seconds>=10"),
        ("repeat", "some non-NULL listener played the track at least twice, each time for at least 5 seconds. Count duplicates.",
         "SELECT track_id FROM plays WHERE listener IS NOT NULL AND seconds>=5 GROUP BY track_id,listener HAVING COUNT(*)>=2"))),
    "garden": Domain("plots", "plantings", "plot_id", "crop season",
        ((1, 2, 3, None), (1, 2, 3)), (
        ("rotation", "at least one known crop occurs in both seasons 1 and 3 on that plot.",
         "SELECT plot_id FROM plantings WHERE crop IS NOT NULL AND season IN (1,3) GROUP BY plot_id,crop HAVING COUNT(DISTINCT season)=2"),
        ("first", "the earliest planting season is 2. Any crop, including NULL, counts.",
         "SELECT plot_id FROM plantings GROUP BY plot_id HAVING MIN(season)=2"))),
    "workshop": Domain("tools", "checks", "tool_id", "inspector passed",
        ((1, 2, 4, None), (0, 1, None)), (
        ("clean", "all checks have passed=1 and there is at least one check. A NULL result disqualifies a tool.",
         "SELECT tool_id FROM checks GROUP BY tool_id HAVING COUNT(*)=SUM(CASE WHEN passed=1 THEN 1 ELSE 0 END)"),
        ("mixed", "one non-NULL inspector has recorded both a pass (1) and a failure (0) for the tool.",
         "SELECT tool_id FROM checks WHERE inspector IS NOT NULL GROUP BY tool_id,inspector HAVING COUNT(DISTINCT passed)=2"))),
    "transit": Domain("stops", "departures", "stop_id", "line minute",
        ((1, 2, 3, None), (0, 5, 8, 10, 14, 20)), (
        ("window", "at least one departure has minute in [5,10). Include departures with an unknown line.",
         "SELECT stop_id FROM departures WHERE minute>=5 AND minute<10"),
        ("transfer", "two different known lines depart at the same minute from this stop.",
         "SELECT stop_id FROM departures GROUP BY stop_id,minute HAVING COUNT(DISTINCT line)>=2"))),
}
TASKS = {f"{family}.{name}": (domain, question, gold)
         for family, domain in DOMAINS.items() for name, question, gold in domain.tasks}


def fixture(family, seed):
    d = DOMAINS[family]
    rng = Random(int(fingerprint(f"rr-contract-v1/{family}/{seed}")[:16], 16))
    ids = rng.sample(range(2, 96), 6)
    rows = []
    if seed != 1:
        owners = ids[:5] if seed < 3 else ids
        if seed >= 2:
            owners = owners + [None, 110, 121]
        for owner in owners:
            n = 1 if seed == 0 else rng.randrange(1 if owner in (None, 110, 121) else 0, 6)
            for _ in range(n):
                values = tuple(rng.choice(pool) for pool in d.values)
                if family == "trail" and values[1] is not None:
                    values = (values[0], sum(values))
                rows.append((owner, *values))
        if seed == 2 and family == "festival":
            rows.extend([(ids[-1], 1, 3), (ids[-1], 2, 3)])
        if seed == 2 and family == "meter":
            rows.append((ids[-1], 5))
        if seed >= 2:
            rows.extend(rng.choices(rows, k=3))
        rng.shuffle(rows)
    return {d.parent: [(i,) for i in ids], d.child: rows}


def qualifies(kind, rows):
    if kind == "delivered":
        return any(day <= 4 and s == 2 for day, s in rows)
    if kind == "late":
        return any(a < b and x == 0 and y == 2 for a, x in rows for b, y in rows)
    if kind == "halls":
        return len({h for h, _ in rows} - {None}) >= 2
    if kind == "double":
        return any((2, day) in rows for h, day in rows if h == 1)
    known = [r[0] for r in rows if r[0] is not None]
    if kind == "peak":
        return bool(known) and max(known) == 5
    if kind == "stable":
        return len(known) >= 2 and max(known) - min(known) <= 2
    if kind == "only":
        return 2 in known and 7 not in known
    if kind == "untagged":
        return not known
    if kind == "closed":
        return any(a <= 3 and (b is None or b >= 3) for a, b in rows)
    if kind == "free":
        return not any(a <= 7 and (b is None or b >= 6) for a, b in rows)
    if kind == "total":
        return sum(known) >= 4
    if kind == "losses":
        return sum(v < 0 for v in known) > sum(v > 0 for v in known)
    if kind == "long":
        return any(s >= 10 for _, s in rows)
    if kind == "repeat":
        listeners = [i for i, s in rows if i is not None and s >= 5]
        return len(listeners) > len(set(listeners))
    if kind == "rotation":
        return any((i, 3) in rows for i, s in rows if s == 1 and i is not None)
    if kind == "first":
        return min((s for _, s in rows), default=None) == 2
    if kind == "clean":
        return bool(rows) and all(p == 1 for _, p in rows)
    if kind == "mixed":
        return any((i, 0) in rows for i, p in rows if i is not None and p == 1)
    if kind == "window":
        return any(5 <= m < 10 for _, m in rows)
    if kind == "transfer":
        return any(i is not None and j is not None and i != j and a == b
                   for i, a in rows for j, b in rows)
    raise KeyError(kind)


def expected(task, data):
    d = TASKS[task][0]
    kind = task.split(".")[1]
    return sorted(i for i, in data[d.parent] if qualifies(
        kind, [r[1:] for r in data[d.child] if r[0] == i]))


def reference(task):
    """Only for testing the oracle. Never called during inference or selection."""
    d, _, gold = TASKS[task]
    return f"SELECT id FROM {d.parent} WHERE id IN ({gold}) ORDER BY id"
