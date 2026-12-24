-- Does the table have exactly as many permits as the city sent?
-- Permits that the city has removed are kept in our table, so they aren't counted here.
WITH ours AS (
    SELECT count(*) AS permits_here
    FROM permits
    WHERE NOT is_deleted_in_source
)
SELECT ours.permits_here, snapshot.permits_downloaded
FROM ours, snapshot
WHERE ours.permits_here <> snapshot.permits_downloaded;
