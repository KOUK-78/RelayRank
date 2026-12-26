"""Finite, hand-authored SQLite operations for the six synthetic catalog schemas."""
from catalog import QUESTIONS
from .live import prefix

# This library defines supported semantics, not the operation a request must choose.
# No task suffix, expected output, model score or grading instance indexes a choice.
def menu(family):
    if family == "rental":
        base = "SELECT 1 FROM rentals r WHERE r.bike_id=p.id"
        active = base+" AND r.started<=5 AND (r.ended IS NULL OR r.ended>5)"
        pair = ("SELECT 1 FROM rentals a JOIN rentals b ON a.bike_id=b.bike_id "
                "WHERE a.bike_id=p.id AND a.rowid<b.rowid")
        return {
            "has rental active at time 5": f"EXISTS ({active})",
            "never rented": f"NOT EXISTS ({base})",
            "at least two rental records": f"EXISTS ({pair})",
            "no rental active at time 5": f"NOT EXISTS ({active})",
            "two overlapping rentals": f"EXISTS ({pair} AND (a.ended IS NULL OR b.started<a.ended) "
                                         "AND (b.ended IS NULL OR a.started<b.ended))",
            "has an open rental": f"EXISTS ({base} AND r.ended IS NULL)"}
    if family == "shop":
        def total(table):
            return f"COALESCE((SELECT SUM(amount) FROM {table} WHERE order_id=p.id),0)"
        a,b = total("payments"),total("refunds")
        return {
            "no refunds": "NOT EXISTS (SELECT 1 FROM refunds WHERE order_id=p.id)",
            "paid more than refunded": f"{a}>{b}",
            "paid less than refunded": f"{a}<{b}",
            "equal totals, including unpaid orders": f"{a}={b}",
            "at least one payment and equal totals":
                f"EXISTS (SELECT 1 FROM payments WHERE order_id=p.id) AND {a}={b}",
            "more than one payment": "(SELECT COUNT(*) FROM payments WHERE order_id=p.id)>1"}
    if family == "support":
        last = "(SELECT closed FROM updates WHERE ticket_id=p.id ORDER BY seq DESC LIMIT 1)"
        def transition(x,y):
            return ("EXISTS (SELECT 1 FROM updates u WHERE u.ticket_id=p.id "
                    f"AND u.closed={x} AND (SELECT v.closed FROM updates v "
                    f"WHERE v.ticket_id=p.id AND v.seq>u.seq ORDER BY v.seq LIMIT 1)={y})")
        return {
            "ever closed": "EXISTS (SELECT 1 FROM updates WHERE ticket_id=p.id AND closed=1)",
            "closed then immediately reopened": transition(1,0),
            "latest update marks open": last+"=0",
            "open then immediately closed": transition(0,1),
            "latest update marks closed": last+"=1",
            "no updates": "NOT EXISTS (SELECT 1 FROM updates WHERE ticket_id=p.id)"}
    if family == "graph":
        direct = "EXISTS (SELECT 1 FROM routes WHERE src=1 AND dst=p.id)"
        two = ("EXISTS (SELECT 1 FROM routes a JOIN cities m ON m.id=a.dst "
               "JOIN routes b ON b.src=m.id WHERE a.src=1 AND b.dst=p.id)")
        edge = "SELECT 1 FROM routes r JOIN cities c ON c.id=r.dst WHERE r.src=p.id AND c.id<>p.id"
        reverse = "EXISTS (SELECT 1 FROM routes s WHERE s.src=c.id AND s.dst=p.id)"
        return {
            "directly reachable from 1": direct,
            "reachable in two steps from 1 including direct neighbors": two,
            "outgoing edge without reverse": f"EXISTS ({edge} AND NOT {reverse})",
            "outgoing edge with reverse": f"EXISTS ({edge} AND {reverse})",
            "no outgoing edges to other cities": f"NOT EXISTS ({edge})",
            "reachable in two steps from 1 excluding 1 and direct neighbors": f"p.id<>1 AND {two} AND NOT {direct}"}
    if family == "course":
        missing = ("(SELECT COUNT(*) FROM required s WHERE NOT EXISTS "
                   "(SELECT 1 FROM earned e WHERE e.learner_id=p.id AND e.skill=s.skill))")
        return {
            "missing exactly one required skill": missing+"=1",
            "missing any required skill": missing+">0",
            "earned every required skill": missing+"=0",
            "missing two required skills": missing+"=2",
            "earned no skills": "NOT EXISTS (SELECT 1 FROM earned WHERE learner_id=p.id AND skill IS NOT NULL)",
            "earned at least one required skill":
                "EXISTS (SELECT 1 FROM earned e JOIN required r ON e.skill=r.skill WHERE e.learner_id=p.id)"}
    if family == "inventory":
        higher = ("(SELECT COUNT(DISTINCT a.stock) FROM items a "
                  "WHERE a.category=p.category AND a.stock>p.stock)")
        avg = "(SELECT AVG(a.stock) FROM items a WHERE a.category=p.category AND a.id<>p.id)"
        return {
            "highest known stock in category": "p.stock IS NOT NULL AND "+higher+"=0",
            "above average stock of other items in category": "p.stock>"+avg,
            "below average stock of other items in category": "p.stock<"+avg,
            "second highest distinct stock in category": "p.stock IS NOT NULL AND "+higher+"=1",
            "third highest distinct stock in category": "p.stock IS NOT NULL AND "+higher+"=2",
            "unknown stock": "p.stock IS NULL"}
    raise ValueError("Unsupported schema")


def options(task):
    if task not in QUESTIONS:
        raise ValueError("Only registered synthetic tasks are supported")
    return menu(task.split(".")[0])


def compile_sql(task, op):
    choices = list(options(task).values())
    if type(op) is not int or not 1 <= op <= len(choices):
        return ""
    return prefix(task)+choices[op-1]+") ORDER BY p.id"


def instruction(task):
    labels = "\n".join(f"{i}. {s}" for i,s in enumerate(options(task),1))
    return (f"Pick the operation that matches the request. Return only its digit. "
            f"Choose 0 if none fit.\n{labels}\nRequest: {QUESTIONS[task]}\nDigit:")
