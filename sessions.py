"""Each exercise has ordered Python statements, a transfer question and executable cases."""
from textwrap import indent

DAYS=[]


def lesson(title,why,signature,goal,body,tests,question,options,key,explain):
    DAYS.append(dict(day=len(DAYS)+1,title=title,why=why,signature=signature,goal=goal,
                     lines=body.split("|"),tests=tests,question=question,options=options,
                     key=key,explain=explain))


lesson("Stop or switch",
 "A draft must pass every expected check before it earns a release. The budget limits model attempts.",
 "checks, used, limit","Return ACCEPT for exactly four True values. Otherwise switch if a call remains or abstain. Assume valid budgets.",
 'passed = checks == [True] * 4|if passed:|    return "ACCEPT"|return "SWITCH" if used < limit else "ABSTAIN"',
 [(([True]*4,1,1),"ACCEPT"), (([],1,1),"ABSTAIN"), (([True]*3,1,2),"SWITCH"), (([False]*4,2,2),"ABSTAIN")],
 "Why can all(checks) be dangerous?",["An empty list passes","A tuple cannot be used","It always returns False"],0,
 "Python treats all([]) as true. Check the expected length as well.")

lesson("Bound the replay",
 "A policy can finish early. Each model attempt has a cost even when no query is released.",
 "passed, limit","Count attempts through the first passing draft, up to the limit. Empty input costs zero.",
 'calls = 0|for ok in passed[:limit]:|    calls += 1|    if ok:|        break|return calls',
 [(([True,False],2),1),(([False,True],1),1),(([False,True],2),2),(([],2),0)],
 "A draft passes on the first attempt. With a cap of two, how many requests count?",["Two","One","Zero"],1,
 "A cap limits spending. A correct first draft finishes early.")

lesson("Count branches",
 "The JSONL archive stores one model response per line. Grouping by branch reveals which alternatives were collected.",
 "rows","Count each branch in a list of dictionaries. Return an empty dictionary for no rows.",
 'counts = {}|for row in rows:|    key = row["branch"]|    counts[key] = counts.get(key, 0) + 1|return counts',
 [(([{"branch":"draft"},{"branch":"repair"},{"branch":"draft"}],),{"draft":2,"repair":1}),(([],),{}),(([{"branch":"switch"}],),{"switch":1})],
 "Twelve tasks, two starting models and three stored branches per start give how many responses?",["24","36","72"],2,
 "The archive contains 12 × 2 × 3 = 72 records. One real request uses only selected branches.")

lesson("Find the missing students",
 "A student can submit several assignments. Checking a single joined row can admit somebody who also submitted assignment 3.",
 "students, rows","Return sorted registered IDs with no assignment 3. Rows are pairs of student ID and assignment number.",
 'sent = {s for s, a in rows if a == 3}|missing = set(students) - sent|return sorted(missing)',
 [(([1,2,3],[(1,3),(1,4),(2,4)]),[2,3]),(([2,1],[]),[1,2]),(([1,2],[(1,3),(1,3),(None,3)]),[2])],
 "Which SQL test asks whether a student has no matching assignment?",["A row-level inequality","Correlated NOT EXISTS","A count of all submissions"],1,
 "The correlated query checks the entire submission history for the current student.")

lesson("Verify the returned IDs",
 "The evaluator expects a single ascending column of unique integer IDs. Duplicates and ordering matter.",
 "expected, got","Reject non-list outputs, booleans and duplicates. The expected list is sorted and unique.",
 'if type(got) is not list:|    return False|ints = all(type(x) is int for x in got)|return ints and got == expected',
 [(([1,2],[1,2]),True),(([1],[True]),False),(([],None),False),(([1,2],[2,1]),False),(([1],[1,1]),False)],
 "Why use type(x) is int?",["True compares equal to 1","Floating-point values cannot compare","It sorts the IDs"],0,
 "Checking exact type prevents Python booleans from impersonating IDs.")

lesson("Guard a deadline",
 "A late answer is ineligible, even if it is correct. The clock and attempt cap are independent.",
 "used, cap, elapsed, deadline","Return True only when a call remains and elapsed time is strictly below the deadline.",
 'remaining = cap - used|on_time = elapsed < deadline|return remaining > 0 and on_time',
 [((1,2,3,4),True),((2,2,1,4),False),((1,2,4,4),False),((0,0,0,5),False)],
 "What should happen at the exact deadline?",["Start another call","Release any draft","Stop"],2,
 "Equality means no time remains under a strict deadline.")

lesson("Explain a trace",
 "A trace shows the action taken after each check. An interview explanation should account for every model call.",
 "flags","Given one or more pass flags, return decisions through the first success. The sequence length is the cap.",
 'actions = []|for i, ok in enumerate(flags):|    if ok:|        return actions + ["ACCEPT"]|    actions.append("SWITCH" if i+1 < len(flags) else "ABSTAIN")|return actions',
 [(([False,True],),["SWITCH","ACCEPT"]),(([False],),["ABSTAIN"]),(([True,False],),["ACCEPT"]),(([False,False],),["SWITCH","ABSTAIN"])],
 "Which evidence is available before a switch?",["The other model’s final grade","The first draft’s public failure","The revision’s token count"],1,
 "The router observes public checks before deciding how to spend the remaining budget.")

lesson("Measure selective risk",
 "Coverage is the share released. Selective risk is the fraction of those released answers that were wrong.",
 "verified, wrong, withheld","Return selective risk, or None for an empty denominator.",
 'released = verified + wrong|if released == 0:|    return None|return wrong / released',
 [((4,2,4),1/3),((0,0,9),None),((5,0,3),0.),((0,2,1),1.)],
 "A router releases 6 of 10 and two releases are wrong. What is its coverage?",["60%","20%","33%"],0,
 "Six out of ten gives coverage. Two out of six gives selective risk.")

lesson("Price a fixed policy",
 "Every start pays for one draft. An attempted retry costs another request whether it passes or fails.",
 "starts, failures, cap","Count calls when every failure is revised once if permitted. Cap is 1 or 2.",
 'retry = cap == 2|extra = failures if retry else 0|return starts + extra',
 [((24,21,2),45),((24,21,1),24),((4,0,2),4)],
 "Which measurement is missing from a count of model calls?",["Number of drafts","Number of attempts","Wall-clock latency"],2,
 "Loading a different model can change runtime even when two policies spend the same number of calls.")

lesson("Add pairwise votes",
 "Each prediction gives one total vote across two actions. The probability for the opposite direction is one minus p.",
 "ab, ac, bc","Given the preferences A>B, A>C, B>C, return three vote totals in A, B, C order.",
 'a = ab + ac|b = (1-ab) + bc|c = 3 - a - b|return [a, b, c]',
 [((.75,.5,.25),[1.25,.5,1.25]),((.5,.5,.5),[1.0,1.0,1.0]),((1,1,1),[2,1,0])],
 "Only the repair arm ran. What is its observed comparison with switching?",["A tie","Missing","A repair win"],1,
 "An unobserved action supplies no training label. A tie requires two observed outcomes.")

lesson("Calculate a gradient",
 "The slope update for logistic regression uses the average prediction error times the standardized feature.",
 "xs, ys","At zero weights, return the mean slope gradient for nonempty aligned observations.",
 'errors = [0.5 - y for y in ys]|terms = [e*x for e, x in zip(errors, xs)]|return sum(terms) / len(terms)',
 [(([-1,1],[0,1]),-.5),(([0,0],[1,0]),0.),(([1,2],[0,0]),.75)],
 "A training column has zero variance. What scale keeps its centered value finite?",["1","0","Infinity"],0,
 "Replacing zero with one keeps every centered training value in the constant column at zero.")

lesson("Split by schema",
 "Questions sharing tables can share mistakes. Hold out the complete database family before learning from any labels.",
 "tasks, held","Return task IDs outside the held family. Each ID starts with the family followed by a dot.",
 'prefix = held + "."|kept = [t for t in tasks if not t.startswith(prefix)]|return kept',
 [((["shop.net","shop.x","support.latest"],"shop"),["support.latest"]),((["a.x","aa.y"],"a"),["aa.y"]),(([],"graph"),[])],
 "Where should you fit feature scales?",["All rows","Test rows only","Training rows only"],2,
 "A held-out schema must not influence feature normalization or the fitted decision rule.")

lesson("Smooth uncertainty",
 "Nine possible paired outcomes receive 1/9 prior count each. The prior adds one count in total.",
 "count, total","Return the posterior probability of a single cell.",
 'mass = count + 1/9|denominator = total + 1|return mass / denominator',
 [((4,5),37/54),((0,5),1/54),((0,0),1/9)],
 "What is the total posterior mass after five matched pairs?",["Five","Six","Fourteen"],1,
 "Five data points plus one total unit of prior mass gives six.")

lesson("Charge for another call",
 "A revision can earn a positive reward before charging for time and still be worth declining.",
 "reward, seconds, price","Return RETRY for strictly positive net reward. Otherwise return STOP.",
 'charge = seconds * price|net = reward - charge|return "RETRY" if net > 0 else "STOP"',
 [((1/9,8,0),"RETRY"),((1/9,8,.02),"STOP"),((0,0,0),"STOP")],
 "A switch earns 1/9 before a charge of 0.16. Which action wins?",["Stop","Switch","Tie"],0,
 "The net switch value is negative. Withholding has value zero.")

lesson("Compute attention",
 "A query scores each key. Softmax converts scores into weights. Values carry the evidence being combined.",
 "logits, values","Compute a weighted scalar context for equal-length nonempty lists. Use math.exp and subtract the largest logit.",
 'peak = max(logits)|weights = [math.exp(x - peak) for x in logits]|total = sum(w*v for w, v in zip(weights, values))|return total / sum(weights)',
 [(([0,0,0],[0,1,1]),2/3),(([1000,1000],[2,4]),3.),(([0],[7]),7.)],
 "With weights 1/7, 2/7, 4/7, the final value changes from 1 to 0. How far does the context fall?",["1/7","2/7","4/7"],2,
 "Holding the query and keys fixed leaves the weights unchanged. Only the last value changes.")

lesson("Read model probabilities",
 "Classifiers may return class columns in a different order. Locate the positive class explicitly.",
 "classes, probabilities","Return the probability for class 1 from a single prediction row.",
 'index = classes.index(1)|positive = probabilities[index]|return positive',
 [(([1,0],[.9,.1]),.9),(([0,1],[.4,.6]),.6),(([0,1],[1.,0.]),0.)],
 "For n rows and four input features, what shape is X?",["[n]","[n, 4]","[4, 4]"],1,
 "The target vector has shape [n]. Binary probabilities have two columns for every queried row.")

lesson("Choose public feedback",
 "A model can use an observed discrepancy to revise its query. The private audit remains unavailable.",
 "checks","Return the first failed public check name, otherwise None. Each tuple is (name, passed).",
 'for name, ok in checks:|    if not ok:|        return name|return None',
 [(([("basic",True),("edge",False),("mixed",False)],),"edge"),(([("example",True)],),None),(([],),None)],
 "Which information can enter the repair prompt?",["Expected IDs from a failed public example","All audit rows","The final private grade"],0,
 "Use only public evidence available before the correction. An independent audit stays sealed.")

lesson("Reject dangling edges",
 "A route can contain a missing city. Validate both endpoints against the registered IDs.",
 "cities, routes","Return valid directed pairs in input order. Keep duplicate pairs if present.",
 'known = set(cities)|valid = [(a,b) for a,b in routes if a in known and b in known]|return valid',
 [(([1,2],[(1,2),(1,99),(88,1)]),[(1,2)]),(([1],[(None,1)]),[]),(([3],[(3,3),(3,3)]),[(3,3),(3,3)])],
 "A query passes four public examples. Is it correct on every graph?",["Yes","Only if it uses JOIN","No"],2,
 "A new database with missing endpoints can expose an assumption absent from all four public checks.")

lesson("Value an observation",
 "Information has value when seeing another outcome can change the best action.",
 "gain, uses, seconds","Compute priority as expected gain times uses per audit second. Raise ValueError for nonpositive time.",
 'if seconds <= 0:|    raise ValueError("positive seconds required")|benefit = gain * uses|return benefit / seconds',
 [((1/12,12,2),.5),((1/6,12,2),1.),((1,1,0),"!ValueError")],
 "Which equal-marginal example has larger information value?",["Aligned at 1/12","Different at 1/6","They must be equal"],1,
 "Paired dependence affects how often an extra observation changes the decision.")

lesson("Build a loan oracle",
 "Write an independent Python definition of overdue borrowing. Day 10 itself is the boundary.",
 "members, loans","Return sorted distinct registered members with an unreturned loan due before 10. Rows are (member, due, returned).",
 'known = set(members)|overdue = {m for m,d,r in loans if d < 10 and r is None}|return sorted(known & overdue)',
 [(([1,2],[(1,9,None),(2,10,None),(99,4,None)]),[1]),(([1],[(1,4,0)]),[]),(([3],[(3,8,None),(3,8,None)]),[3])],
 "Why is returned_day equal to zero different from None?",["Zero is a recorded return","Zero always means overdue","Both are missing"],0,
 "An explicit comparison with None preserves valid returns on day zero.")

lesson("Score a frozen pilot",
 "A fair comparison fixes the utility and failure rules before generating answers.",
 "verified, wrong, starts, calls","Compute mean utility. Wrong releases cost 2 and each extra call costs 0.05. Assume positive starts.",
 'extra = calls - starts|reward = verified - 2*wrong - 0.05*extra|return reward / starts',
 [((4,0,4,4),1.),((2,1,4,5),-.0125),((0,0,4,4),0.)],
 "What does a result from four starts in one database family establish?",["General superiority","Production safety","A small transfer check"],2,
 "Preserve the initial protocol and report observed outcomes. Generalization needs more unseen families.")


def script(day,worked=False):
    item=DAYS[day-1]
    body="\n".join(item["lines"]) if worked else "raise NotImplementedError('Replace this line with your code')"
    return ('"""'+item["goal"]+'"""\nimport math\n\n\ndef solve('+item["signature"]+'):\n'+
            indent(body,"    ")+"\n\n\n"+RUNNER.replace("TEST_DATA",repr(item["tests"])))


RUNNER='''def check():
    tests = TEST_DATA
    for i, (args, expected) in enumerate(tests, 1):
        try:
            got = solve(*args)
        except ValueError:
            if expected == "!ValueError":
                continue
            raise
        ok = got == expected and expected != "!ValueError"
        if type(expected) is float:
            ok = type(got) in (int, float) and math.isclose(got, expected, abs_tol=1e-8)
        if type(expected) is bool:
            ok = got is expected
        if not ok:
            raise SystemExit(f"Case {i}: got {got!r}, expected {expected!r}")
    print(f"Passed {len(tests)}/{len(tests)} cases.")


if __name__ == "__main__":
    check()
'''
