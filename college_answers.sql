-- 1. Who never submitted assignment 3, including students with no submissions?
SELECT s.id
FROM students AS s
WHERE NOT EXISTS (
    SELECT 1 FROM submissions AS x
    WHERE x.student_id = s.id AND x.assignment_id = 3
)
ORDER BY s.id;

-- 2. Who submitted both assignment 3 and assignment 4?
SELECT s.id
FROM students AS s
WHERE EXISTS (
    SELECT 1 FROM submissions AS x
    WHERE x.student_id = s.id AND x.assignment_id = 3
)
AND EXISTS (
    SELECT 1 FROM submissions AS y
    WHERE y.student_id = s.id AND y.assignment_id = 4
)
ORDER BY s.id;

-- 3. Who submitted assignment 3 and never submitted assignment 4?
SELECT s.id
FROM students AS s
WHERE EXISTS (
    SELECT 1 FROM submissions AS x
    WHERE x.student_id = s.id AND x.assignment_id = 3
)
AND NOT EXISTS (
    SELECT 1 FROM submissions AS y
    WHERE y.student_id = s.id AND y.assignment_id = 4
)
ORDER BY s.id;
