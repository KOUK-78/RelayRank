# RelayRank from scratch

The goal is to answer a question with a database query and avoid returning a known mistake. This lesson follows the small college example before moving to the six-domain playground. In a terminal in the project folder, run each command with Python 3.11 or newer. The examples use recorded responses and SQLite, so you can work offline.

## Day 1. Read a model decision

A table is a list of rows with named columns. Students has one row per student. Submissions has one row per assignment submission. The student ID links the two tables. Suppose student 1 submitted assignments 3 and 4, student 2 submitted 4 and student 3 submitted nothing. Who never submitted 3? Write down your prediction first.

A language model generates a draft SQL query. SQL tells the database which rows to return. Running without a syntax error only means the database could execute it. A verifier runs the same query against four tiny databases with known answers. We call each test database a fixture.

Run python day1.py --calls 1. Qwen2 gets the basic and nullable fixtures right but fails mixed and duplicates. With one allowed attempt already spent, the router chooses ABSTAIN and releases nothing. Run python day1.py --calls 2. This time SWITCH sends the failed draft and public feedback to Qwen3. All four tests pass and the decision is ACCEPT. The right IDs for the example are [2, 3].

Try predicting the decision for three passes and a missing fourth result. In mastery.py, an incomplete list cannot justify ACCEPT. A spare attempt permits SWITCH. Without a spare attempt the decision is ABSTAIN.

## Day 2. Build a bounded loop

A Python function takes inputs and returns a value. A for loop repeats work. In practice.py, range(1, limit + 1) counts attempts from one through the cap. A dictionary stores recorded responses by key. The key combines a model name with a fingerprint of the exact prompt. Changing a single character changes the lookup.

Replay reads an existing answer. Live mode asks an installed model for a new answer. Both can run the same verifier. A replay can tell you what a policy would have done on recorded candidates. It cannot tell you how long a new generation will take.

Run python practice.py --calls 2. The generator yields one record per attempt, so the caller can inspect it before the loop continues. The loop exits immediately on acceptance or abstention. Repair revises with the same model. Switch changes models. Guided repair supplies a concrete failing example to Qwen3, which can be the same model or a different one.

Exercise. Start with two available calls and a passing first draft. Only one call is spent. The limit is a maximum, not a target.

## Day 3. Read and count model records

JSON stores values under named keys. JSONL stores a separate JSON object on each line. In week1.py, json.loads turns one line into a dictionary. The model field tells you who produced the SQL. The branch field tells you why the request was made. The digest identifies the exact saved model version.

Run python week1.py. The record reader checks each digest, rejects repeated model and prompt keys within a file, and counts rows by model and branch. There are 18 college records, 72 records for the larger experiment and 21 guided revisions. That is 111 recorded responses, including alternatives a single router would never request together.

Exercise. Why are there 72 records for only 12 questions? Each question starts with two different models. For each of those 24 starts the experiment stored one draft and two possible revisions. That makes 24 times 3. The 21 guided calls are separate.

## Day 4. Spot the SQL mistake

A JOIN combines matching rows. A LEFT JOIN also keeps students who have no submissions. WHERE filters rows after the join. Student 1 creates two joined rows, (1, 3) and (1, 4). A filter that keeps assignment_id != 3 removes the first row but keeps the second. This incorrectly includes student 1. DISTINCT can remove repeated IDs but cannot repair that wrong inclusion.

NOT EXISTS asks a question for each student. Is there no submission with this student's ID and assignment 3? Student 1 has such a row, so is excluded. Student 2 has only 4 and student 3 has no rows. Both are included. See the first query in college_answers.sql, followed by the two related queries for both assignments and for 3 without 4.

NULL means unknown. If the exclusion list is [1, NULL, 9], the expression 2 NOT IN that list can be unknown. WHERE retains only true, so a correct student may disappear. A correlated NOT EXISTS avoids that problem by looking for a positive match.

Try the combined fixture below. The row filter produces [1, 2, 3], NOT IN produces [], and NOT EXISTS produces [2, 3]. The missing parent ID 9 cannot appear because we select from registered students.

## Day 5. Write an independent verifier

A test oracle computes what the answer should be. To avoid copying a mistake from SQL into the oracle, use Python sets. Start with registered IDs {1, 2, 3}. Remove every ID that submitted 3. Removing {1, None, 9} leaves {2, 3}. Sorting converts the set into [2, 3]. Duplicates do not matter in a set.

In week1.py, inspect creates a fresh SQLite database in memory, inserts the fixture, enables read-only checks, executes a bounded query and compares the ordered IDs with the oracle. A query that returns the wrong IDs fails. A missing column or unsupported query is invalid. Neither result can authorize a release.

Run python -m unittest -v test_week1.FailClosed.test_sql_and_counts. Look for OK. Add an empty submissions list on paper. The expected result is all three registered students because nobody submitted 3.

The playground has four public checks and an optional extra gate of up to eight fixtures. A separate audit scores accepted answers for research. Audit answers stay out of the request being served.

## Day 6. Reproduce a bug before fixing it

A regression test records a failure so that a later change cannot silently bring it back. Before the fix, calling the Python function with zero allowed attempts could still try a draft. The command-line parser rejected zero, but another Python function could bypass that parser. The fix checks the budget at the function boundary before any model lookup.

An empty list is another trap. Python returns True for all([]) because it finds no false element. Check the expected count as well. Require exactly four passes. A timeout similarly leaves too little evidence to release an answer.

Run python -m unittest -v test_week1. Compare the result with results/regression_before.txt. Then run python mastery.py. The seven checks cover valid acceptance, incomplete evidence, budget limits and failure handling.

Exercise. What if a model responds after the deadline? Even a valid candidate must be withheld when its time budget has expired.

## Day 7. Explain the system in an interview

Start with the failure. A model returned a query that ran successfully but included the wrong student. Explain the four fixtures, the one-call refusal and the two-call correction. Show the first draft and say why checking for a missing assignment differs from filtering one submission row.

Then open Playground and select Latest ticket status, Qwen3 8B, Guided repair, Replay, two calls and strict verification. Run it and open Checks. The first draft passes two public checks. The guided response passes four public checks and eight extra checks. Switch to one call and show that the failed draft is withheld.

The ticket demo uses guided repair. The college example uses a model switch. They illustrate different ways to recover from the same general problem. Neither proves that every released query is correct for all possible inputs.

Try the ten questions under Mastery test before reading the key. For independent coding practice, rebuild next_action in a copy of mastery.py and run the seven tests. Finish by explaining one example without notes.
