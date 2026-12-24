-- Can every permit be drawn on a map, unless it's marked as having no location?
-- X is east-west (longitude) and Y is north-south (latitude). Mixing them up is a common mistake.
SELECT record_id, longitude, latitude, ST_AsText(geometry) AS point
FROM permits
WHERE (geometry IS NULL AND NOT flag_missing_coords)
   OR NOT ST_IsValid(geometry)
   OR ST_X(geometry) <> longitude
   OR ST_Y(geometry) <> latitude;
