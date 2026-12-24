# Data dictionary

What every column in the Seattle permits data means. Meanings are shortened from the city's own column
descriptions. "Empty" was measured on 2026-12-22 across 194,985 permits.

> **Everything arrives as text**, even numbers and dates (`"30000.0000"`). Step 4 converts them.
> "Clean name" and "Type" are what the staging table uses. A 0 / 1 column becomes false / true.

## What it is

| Raw name | Clean name | Type | Meaning | Empty |
|---|---|---|---|---|
| `permitnum` | `permit_num` | text | The permit's unique number. The ending shows the kind, e.g. `-CN` construction, `-DM` demolition | 0% |
| `permitclass` | `permit_class` | text | Kind of property, e.g. Single Family/Duplex, Commercial | 0% |
| `permitclassmapped` | `permit_class_mapped` | text | Residential or Non-Residential | 0% |
| `permittypemapped` | `permit_type_mapped` | text | Broad type: Building, Demolition, Roof, Grading, or an exemption request | 0% |
| `permittypedesc` | `permit_type_desc` | text | Narrower type, e.g. New, Addition/Alteration | 7% |
| `description` | `description` | text | Free-text summary of the work | <1% |
| `statuscurrent` | `status_current` | text | The latest finished stage, e.g. Issued, Completed | 0% |
| `link` | `link` | web link | The permit's page on the city's permit portal | 0% |
| `relatedmup` | `related_mup` | text | Number of a related land use permit | 93% |
| `parentpermitnum` | `parent_permit_num` | text | Number of the larger permit this one belongs to | 95% |
| `dependentbuilding` | `dependent_building` | 0 / 1 | 1 if it depends on another application | 0% |

## Money and housing

| Raw name | Clean name | Type | Meaning | Empty |
|---|---|---|---|---|
| `estprojectcost` | `est_project_cost` | number | Estimated cost of the work, in dollars, as entered | 18% |
| `housingunits` | `housing_units` | number | Net change in homes (added minus removed) | 0% |
| `housingunitsadded` | `housing_units_added` | number | Homes added | 52% |
| `housingunitsremoved` | `housing_units_removed` | number | Homes removed | 52% |
| `dwellingunittype` | `dwelling_unit_type` | text | Kind of home being built | 85% |
| `housingcategory` | `housing_category` | text | The city's housing group, e.g. Middle Housing | 0% |
| `standardplan` | `standard_plan` | 0 / 1 | 1 if it uses a pre-approved backyard cottage plan | 85% |

## Main dates

| Raw name | Clean name | Type | Meaning | Empty |
|---|---|---|---|---|
| `applieddate` | `applied_date` | date | The city accepted the application as complete | 24% |
| `issueddate` | `issued_date` | date | The permit was issued | 27% |
| `completeddate` | `completed_date` | date | All inspections were finished | 44% |
| `expiresdate` | `expires_date` | date | The permit runs out | 27% |

## Where

| Raw name | Clean name | Type | Meaning | Empty |
|---|---|---|---|---|
| `originaladdress1` | `original_address` | text | Street address | <1% |
| `originalcity` | `original_city` | text | City, typed by hand | 5% |
| `originalstate` | `original_state` | text | State | 5% |
| `originalzip` | `original_zip` | text | Zip code; keep as text | 5% |
| `latitude` | `latitude` | number | North-south position | <1% |
| `longitude` | `longitude` | number | East-west position | <1% |
| `location1` | (dropped) | point | Latitude and longitude again, in one column | <1% |
| `zoning` | `zoning` | text | Zoning code | 85% |
| `development_site` | `development_site` | text | The city's number for the property | 86% |

## Review time

| Raw name | Clean name | Type | Meaning | Empty |
|---|---|---|---|---|
| `totaldaysplanreview` | `total_days_plan_review` | number | Days from application to the end of all reviews | 79% |
| `daysinitialplanreview` | `days_initial_plan_review` | number | Days from application to the end of the first review | 79% |
| `daysplanreviewcity` | `days_plan_review_city` | number | Review days when the city was responsible | 79% |
| `daysoutcorrections` | `days_out_corrections` | number | Review days when the applicant was making corrections | 10% |
| `daysissuepermitcity` | `days_issue_permit_city` | number | City-controlled days from application to issue | 96% |
| `numberreviewcycles` | `number_review_cycles` | number | Number of review rounds | 6% |
| `initialreviewcompletedate` | `initial_review_complete_date` | date | First review finished | 79% |
| `planreviewcompletedate` | `plan_review_complete_date` | date | All reviews finished | 79% |
| `readytoissuedate` | `ready_to_issue_date` | date | Ready to issue, waiting for final fees | 71% |

## Who

| Raw name | Clean name | Type | Meaning | Empty |
|---|---|---|---|---|
| `contractorcompanyname` | `contractor_company_name` | text | Contractor on the permit | 83% |

## Columns the pipeline adds

| Column | Type | Meaning | Added in |
|---|---|---|---|
| `record_id` | text | What identifies a record: here, the permit number | step 4 |
| `fingerprint` | text | A code made from all the cleaned values. If any value changes, the code changes | step 4 |
| `neighborhood` | text | One of the 94 neighborhoods (`S_HOOD` in the city's file). Empty without coordinates or outside every shape | step 5 |
| `neighborhood_group` | text | The larger area it belongs to, one of 20 (`L_HOOD`) | step 5 |
| `geometry` | point | Longitude and latitude as a map point, EPSG:4326 | step 5 |

### Problem flags (step 5)

`true` means "this permit has the problem". An empty value never counts as a problem, except for missing coordinates.
Counts are from the 2026-12-23 snapshot of 195,011 permits. In total, 2,801 permits have at least one flag.

**These counts change.** One day later, the city had recalculated its review days, and `flag_negative_days` fell from
1,560 to 109. The newest counts are always in `data/report/quality_report.md`.

| Column | True when | Permits |
|---|---|---|
| `flag_placeholder_date` | Any date is before 1901 | 24 |
| `flag_missing_coords` | There is no latitude or longitude | 1,155 |
| `flag_outside_seattle_land` | The point is more than 300 meters outside the city's land borders (the 94 neighborhood shapes) | 8 |
| `flag_duplicate_id` | Another permit has the same `record_id` | 0 |
| `flag_issued_before_applied` | `issued_date` is before `applied_date` | 15 |
| `flag_completed_before_issued` | `completed_date` is before `issued_date` | 10 |
| `flag_negative_days` | Any of the five day columns is below zero | 1,560 |
| `flag_invalid_zip` | The zip code isn't exactly 5 digits | 32 |
| `flag_very_high_cost` | The cost is over $1 billion. Please check it; it may be real | 7 |

### History (step 6)

These are only in the final table, `data/curated/permits.parquet`. Every date is the date of a snapshot.

| Column | Type | Meaning |
|---|---|---|
| `first_seen` | date | The first snapshot that had this permit. **Not** when the city created it |
| `last_changed` | date | The last snapshot in which anything about it changed, including our own neighborhood or flags |
| `is_deleted_in_source` | yes/no | `true` if the newest snapshot no longer has this permit |
| `deleted_since` | date | The first snapshot without it. Empty if it's still there |

## The database (step 7)

`data/permits.duckdb` has two tables. `permits` is the final table, with every column above. `snapshot` has one row about
the newest download:

| Column | Type | Meaning |
|---|---|---|
| `snapshot_date` | date | The day we downloaded the data (UTC) |
| `city_updated_on` | date | The day the city last updated it (UTC) |
| `checked_on` | date | The day the checks ran (UTC) |
| `permits_downloaded` | number | How many permits the city sent |
