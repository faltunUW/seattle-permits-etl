-- Did the city update this data in the last 8 days?
-- We download once a week, and one extra day leaves room for a late run.
SELECT city_updated_on, checked_on, checked_on - city_updated_on AS days_old
FROM snapshot
WHERE checked_on - city_updated_on > 8;
