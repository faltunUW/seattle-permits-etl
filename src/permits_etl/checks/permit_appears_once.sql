-- Does every permit appear only once?
SELECT record_id, count(*) AS times
FROM permits
GROUP BY record_id
HAVING count(*) > 1;
