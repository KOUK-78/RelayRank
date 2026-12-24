"""Bounded SQL synthesis over typed relations. No dependency on a benchmark or an oracle."""
from dataclasses import dataclass
from itertools import combinations, permutations
import operator
from random import Random
import re


@dataclass(frozen=True)
class Relation:
    table: str
    fields: tuple[str, ...]
    key: str
    via: str = ""    # Intermediate table for a two-hop relationship.
    owner: str = "owner_id"


@dataclass(frozen=True)
class Layout:
    parent: str
    relations: tuple[Relation, ...]

    def __post_init__(self):
        identifiers = [self.parent]
        for rel in self.relations:
            identifiers += [rel.table, rel.key, rel.owner, *rel.fields]
            if rel.via:
                identifiers.append(rel.via)
        if any(not re.fullmatch("[a-z][a-z0-9_]*", s) for s in identifiers):
            raise ValueError("Only reviewed simple schema identifiers are supported")


@dataclass(frozen=True)
class Result:
    sql: str | None
    primitives: int
    signatures: int
    compatible: int


def constants(question):
    return tuple(sorted({int(x) for x in re.findall(r"(?<![\w.])-?\d+\b", question)}))


def observations(layout, examples):
    labels, columns = [], [[] for _ in layout.relations]
    for db, wanted in examples:
        owners = [i for i, in db[layout.parent]]
        positives = set(wanted)
        if not positives.issubset(owners) or len(positives) != len(wanted):
            raise ValueError("Labels must form a subset of the registry")
        labels.extend(i in positives for i in owners)
        for j, relation in enumerate(layout.relations):
            groups = {i: [] for i in owners}
            via = {row[0]: row[1] for row in db[relation.via]} if relation.via else {}
            for row in db[relation.table]:
                # Projected input rows have form (key, field...) or (id, key, field...).
                key, *values = row[-1-len(relation.fields):]
                parent = via.get(key) if relation.via else key
                if parent in groups:
                    groups[parent].append(tuple(values))
            columns[j].extend(groups.values())
    return labels, columns


def mask(truths):
    return sum(1 << i for i, v in enumerate(truths) if v)


def search(layout, literals, examples, *, random_seed=None):
    """Select using labeled public input only. A later verifier must run the compiled SQL.

    One primitive is a per-owner row test, an aggregate threshold or a grouped
    test. Collapse observational duplicates before enumerating Boolean pairs.
    The candidate set contains all exact single matches and compatible pairs of
    retained representatives. Random selection uses this same pool.
    """
    labels, inputs = observations(layout, examples)
    target = mask(labels)
    all_bits = (1 << len(labels)) - 1
    if target in (0, all_bits):
        return Result(None, 0, 0, 0)
    if any(type(n) is not int for n in literals) or len(literals) > 8:
        raise ValueError("Use at most eight integer literals")
    numbers = sorted({0, 1, 2, *literals})
    ops = (("=", operator.eq), (">", operator.gt), ("<", operator.lt),
           (">=", operator.ge), ("<=", operator.le))
    count, best, matches, measures = 0, {}, {}, []

    def add(bits, sql, cost, pairable=True):
        nonlocal count
        count += 1
        score = (cost, len(sql), sql)
        if bits == target:
            matches[sql] = min(score, matches.get(sql, score))
        if pairable and bits not in (0, all_bits) and (bits not in best or score < best[bits]):
            best[bits] = score

    def exists(src, cond=""):
        return f"EXISTS(SELECT 1 FROM {src}" + (f" AND {cond}" if cond else "") + ")"

    for r, (rel, groups) in enumerate(zip(layout.relations, inputs)):
        alias = f"t{r}"
        src = f"{rel.table} {alias}"
        if rel.via:
            src += (f" JOIN {rel.via} j{r} ON j{r}.id={alias}.{rel.key} "
                    f"WHERE j{r}.{rel.owner}=p.id")
        else:
            src += f" WHERE {alias}.{rel.key}=p.id"
        names = [f"{alias}.{s}" for s in rel.fields]
        has = mask(groups)
        add(has, exists(src), 1)
        add(all_bits ^ has, "NOT " + exists(src), 1)
        stats = []
        rows = [(i, row) for i, group in enumerate(groups) for row in group]
        row_tests = []

        def project(rowmask):
            seen = 0
            while rowmask:
                bit = rowmask & -rowmask
                seen |= 1 << rows[bit.bit_length() - 1][0]
                rowmask -= bit
            return seen

        def atom(col, predicate, matching, weight):
            bits = project(matching)
            add(bits, exists(src, predicate), weight)
            add(all_bits ^ bits, "NOT " + exists(src, predicate), weight + 1)
            misses = project(((1 << len(rows)) - 1) ^ matching)
            universal = f"NOT EXISTS(SELECT 1 FROM {src} AND ({predicate}) IS NOT TRUE)"
            add(has & ~misses, f"({exists(src)} AND {universal})", weight + 3, False)
            row_tests.append((col, predicate, matching, weight))

        for col, field in enumerate(names):
            values = [[row[col] for row in g if row[col] is not None] for g in groups]
            agg = [("COUNT", [len(v) for v in values]), ("DISTINCT", [len(set(v)) for v in values]),
                   ("MIN", [min(v, default=None) for v in values]),
                   ("MAX", [max(v, default=None) for v in values]),
                   ("SUM", [sum(v) for v in values]),
                   ("AVG", [sum(v)/len(v) if v else None for v in values])]
            for name, vector in agg:
                expr = f"COUNT(DISTINCT {field})" if name == "DISTINCT" else f"{name}({field})"
                sql = f"(SELECT {expr} FROM {src})"
                if name == "SUM":
                    sql = f"COALESCE({sql},0)"
                stats.append((sql, vector, name))
                for n in numbers:
                    for sign, op in ops:
                        bits = mask(x is not None and op(x, n) for x in vector)
                        add(bits, f"{sql}{sign}{n}", 3 + (n not in literals))
            nonnull = mask(row[col] is not None for _, row in rows)
            atom(col, field + " IS NOT NULL", nonnull, 1)
            atom(col, field + " IS NULL", ((1 << len(rows)) - 1) ^ nonnull, 1)
            for n in numbers:
                for sign, op in ops:
                    hit = mask(row[col] is not None and op(row[col], n) for _, row in rows)
                    atom(col, f"{field}{sign}{n}", hit, 2 + (n not in literals))

        measures.append(stats)
        for (_, ca, a, wa), (_, cb, b, wb) in combinations(row_tests, 2):
            bits = project(a & b)
            cond = f"{ca} AND {cb}"
            add(bits, exists(src, cond), wa + wb, False)
            add(all_bits ^ bits, "NOT " + exists(src, cond), wa + wb + 1, False)

        # General two-column bags: grouping on either column suppresses missing group keys.
        for i, j in permutations(range(len(names)), 2):
            key, attr = names[i], names[j]
            buckets = []
            for group in groups:
                by_key = {}
                for row in group:
                    if row[i] is not None:
                        by_key.setdefault(row[i], []).append(row[j])
                buckets.append(list(by_key.values()))

            def grouped(bits, cond, having):
                where = f" AND {cond}" if cond else ""
                add(bits, f"EXISTS(SELECT 1 FROM {src} AND {key} IS NOT NULL{where} "
                          f"GROUP BY {key} HAVING {having})", 7, False)

            for n in numbers:
                if n >= 2:
                    bits = mask(any(len(set(v) - {None}) >= n for v in g) for g in buckets)
                    grouped(bits, "", f"COUNT(DISTINCT {attr})>={n}")
            for lo, hi in combinations(numbers, 2):
                bits = mask(any(lo in v and hi in v for v in g) for g in buckets)
                grouped(bits, f"{attr} IN ({lo},{hi})", f"COUNT(DISTINCT {attr})=2")
            for n in numbers:
                for sign, op in ops:
                    for limit in numbers:
                        if limit < 2:
                            continue
                        bits = mask(any(sum(v is not None and op(v, n) for v in bucket) >= limit
                                        for bucket in g) for g in buckets)
                        grouped(bits, f"{attr}{sign}{n}", f"COUNT(*)>={limit}")

    for left, right in combinations(measures, 2):
        for a, va, _ in left:
            for b, vb, _ in right:
                for sign, op in ops[:3]:
                    bits = mask(x is not None and y is not None and op(x, y) for x, y in zip(va, vb))
                    add(bits, f"{a}{sign}{b}", 7, False)

    # Boolean pairs are evaluated by integer bit operations, not repeated SQL execution.
    for (ma, (ca, _, a)), (mb, (cb, _, b)) in combinations(best.items(), 2):
        for bits, op in ((ma & mb, "AND"), (ma | mb, "OR"), (ma ^ mb, "<>")):
            if bits == target:
                sql = f"({a}) {op} ({b})"
                matches[sql] = (ca + cb + 1, len(sql), sql)
    if not matches:
        return Result(None, count, len(best), 0)
    choice = (min(matches.values())[2] if random_seed is None
              else Random(random_seed).choice(sorted(matches)))
    sql = f"SELECT p.id FROM {layout.parent} p WHERE {choice} ORDER BY p.id"
    return Result(sql, count, len(best), len(matches))
