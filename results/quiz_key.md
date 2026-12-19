# Worked quiz key

This reference scores 10/10 against the bundled quiz. Your own attempt is separate.

## 1. A student submitted assignments 3 and 4. What happens if you filter joined rows with assignment_id != 3?

**B.** The row for assignment 4 can incorrectly include the student

The condition applies to a row. Assignment 4 keeps the student in the answer.

## 2. Which predicate checks that no matching submission for assignment 3 exists for student s?

**A.** NOT EXISTS (SELECT 1 FROM submissions x WHERE x.student_id=s.id AND x.assignment_id=3)

The correlated subquery asks about assignment 3 for this particular student.

## 3. What can happen if NOT IN compares an unmatched ID against a list that contains NULL?

**C.** The condition can become unknown and exclude the row

SQL has three-valued logic. A WHERE clause retains only true results.

## 4. What does all([]) return in Python?

**B.** True

A universal check on an empty list is true. Require the expected length too.

## 5. A failed draft has consumed the only allowed call. What does day1.py do?

**C.** Abstains

Additional calls would exceed the cap. A failed answer must be withheld.

## 6. Why is model name plus exact prompt fingerprint used during replay?

**A.** To locate the candidate associated with that precise request

Different prompts and models can produce different answers. A changed prompt needs its own record.

## 7. Which value can be a routing feature before paying for a revision?

**B.** The first draft’s public test failure type

Use only data that exists before the action.

## 8. You ran a repair and it failed. The alternative model was never run. What comparison did you observe?

**C.** No observed pair

An unobserved action has an unknown result.

## 9. A router accepts 6 of 10 cases. Two of its accepted answers are wrong. Which figures are correct?

**A.** 60% coverage and 2/6 selective risk

Coverage counts accepted cases over all cases. Risk counts wrong answers among those accepted.

## 10. Why keep all questions from the same schema in one test fold?

**B.** It reduces leakage from shared schema structure

Different questions can share the schema and similar error patterns. The split measures transfer to unseen schemas.
