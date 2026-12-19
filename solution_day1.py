"""Reference answer for mastery.py. Open only after attempting the exam."""
def next_action(verdicts, used, limit):
    if type(used) is not int or type(limit) is not int or not (1<=used<=limit<=2):
        raise ValueError("Invalid budget")
    if len(verdicts)==4 and all(v=="pass" for v in verdicts):
        return "ACCEPT"
    return "SWITCH" if used<limit else "ABSTAIN"


if __name__ == "__main__":
    import mastery
    mastery.next_action = next_action
    mastery.unittest.main(module=mastery,verbosity=2)
