"""Opt-in SQL transformation for finite sets of registered integer IDs only."""
import re

RULES = ("raw", "distinct", "registered")


def transform(sql, parent, rule):
    """Produce a new candidate. Execution and verification are still mandatory."""
    if rule not in RULES or not re.fullmatch("[a-z][a-z_]*", parent):
        raise ValueError("Unknown rule or invalid registry")
    if rule == "raw":
        return sql
    # A conservative subset of the synthetic grammar. No strings, comments,
    # quoted identifiers, extra statements or parentheses escaping the subquery.
    if not isinstance(sql, str) or len(sql) > 2048:
        return None
    body = sql.strip().removesuffix(";").rstrip()
    if (not re.match(r"SELECT\b", body, re.I)
            or not re.fullmatch(r"[a-zA-Z0-9_.,() \n\t\r=<>!*+/%-]+", body)
            or any(x in body for x in ("--", "/*", "*/"))):
        return None
    depth = 0
    for char in body:
        depth += (char == "(") - (char == ")")
        if depth < 0:
            return None
    if depth:
        return None
    if rule == "distinct":
        query = f"SELECT DISTINCT * FROM (\n{body}\n) ORDER BY 1"
    else:
        query = f"SELECT * FROM (\n{body}\n) INTERSECT SELECT id FROM {parent} ORDER BY 1"
    return query if len(query) <= 2048 else None


def decide(draft, revision, *, parent, rule, public_ok, gate_ok, budget=2):
    """All checks are supplied locally. No audit or hidden gate feedback reaches revision."""
    if type(budget) is not int or budget not in (1, 2):
        raise ValueError("Budget must be one or two calls")
    trace = []
    for turn in range(1, budget + 1):
        sql = draft if turn == 1 else revision()
        candidate = transform(sql, parent, rule)
        if candidate and public_ok(candidate):
            selected = candidate
        elif sql and candidate != sql and public_ok(sql):
            selected = sql
        else:
            selected = None
        trace.append({"call": turn, "public_pass": selected is not None,
                      "transformed": bool(selected and selected != sql)})
        if selected is not None:
            passed = gate_ok(selected)
            return {"answer": selected if passed else None, "calls": turn, "trace": trace,
                    "state": "released" if passed else "gate_withheld"}
    return {"answer": None, "calls": budget, "trace": trace, "state": "public_withheld"}
