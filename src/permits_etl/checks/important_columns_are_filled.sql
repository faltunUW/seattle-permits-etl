-- Are the important columns filled in as much as usual?
-- Each limit is a bit above what we measured on 2026-12-23. It catches a sudden change.
WITH limits (column_name, most_empty_percent) AS (
    VALUES
        ('permit_num', 0),
        ('status_current', 0),
        ('latitude', 2),
        ('neighborhood', 3),
        ('est_project_cost', 25),
        ('applied_date', 30),
        ('issued_date', 35)
),
one_row AS (
    -- count(column) skips empty cells, and count(*) counts every row.
    SELECT
        100 - 100.0 * count(permit_num) / count(*) AS permit_num,
        100 - 100.0 * count(status_current) / count(*) AS status_current,
        100 - 100.0 * count(latitude) / count(*) AS latitude,
        100 - 100.0 * count(neighborhood) / count(*) AS neighborhood,
        100 - 100.0 * count(est_project_cost) / count(*) AS est_project_cost,
        100 - 100.0 * count(applied_date) / count(*) AS applied_date,
        100 - 100.0 * count(issued_date) / count(*) AS issued_date
    FROM permits
),
measured AS (
    -- Turn the one wide row into one row per column.
    UNPIVOT one_row ON COLUMNS(*) INTO NAME column_name VALUE empty_percent
)
SELECT column_name, round(empty_percent, 1) AS empty_percent, most_empty_percent
FROM measured
JOIN limits USING (column_name)
WHERE empty_percent > most_empty_percent;
