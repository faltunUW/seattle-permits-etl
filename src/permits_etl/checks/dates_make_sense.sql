-- Is every date possible, or already marked as a problem?
-- A permit can't be applied for, issued or completed after the day we downloaded it.
-- Dates before 1901 are the city's way of writing "unknown". Step 5 marks them.
SELECT record_id, applied_date, issued_date, completed_date
FROM permits, snapshot
WHERE greatest(applied_date, issued_date, completed_date) > snapshot_date
   OR (
       least(applied_date, issued_date, completed_date) < DATE '1901-01-01'
       AND NOT flag_placeholder_date
   );
