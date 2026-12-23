# Data dictionary

What every column in the **raw** Seattle permits data means. Meanings are shortened from the city's own column
descriptions. "Empty" was measured on 2026-12-22 across 194,985 permits.

> **Everything arrives as text**, even numbers and dates (`"30000.0000"`). Step 4 converts them.
> "Type" below is what the value should become.

## What it is

| Column | Type | Meaning | Empty |
|---|---|---|---|
| `permitnum` | text | The permit's unique number. The ending shows the kind, e.g. `-CN` construction, `-DM` demolition | 0% |
| `permitclass` | text | Kind of property, e.g. Single Family/Duplex, Commercial | 0% |
| `permitclassmapped` | text | Residential or Non-Residential | 0% |
| `permittypemapped` | text | Broad type: Building, Demolition, Roof, Grading, or an exemption request | 0% |
| `permittypedesc` | text | Narrower type, e.g. New, Addition/Alteration | 7% |
| `description` | text | Free-text summary of the work | <1% |
| `statuscurrent` | text | The latest finished stage, e.g. Issued, Completed | 0% |
| `link` | web link | The permit's page on the city's permit portal | 0% |
| `relatedmup` | text | Number of a related land use permit | 93% |
| `parentpermitnum` | text | Number of the larger permit this one belongs to | 95% |
| `dependentbuilding` | 0 / 1 | 1 if it depends on another application | 0% |

## Money and housing

| Column | Type | Meaning | Empty |
|---|---|---|---|
| `estprojectcost` | number | Estimated cost of the work, in dollars, as entered | 18% |
| `housingunits` | number | Net change in homes (added minus removed) | 0% |
| `housingunitsadded` | number | Homes added | 52% |
| `housingunitsremoved` | number | Homes removed | 52% |
| `dwellingunittype` | text | Kind of home being built | 85% |
| `housingcategory` | text | The city's housing group, e.g. Middle Housing | 0% |
| `standardplan` | 0 / 1 | 1 if it uses a pre-approved backyard cottage plan | 85% |

## Main dates

| Column | Type | Meaning | Empty |
|---|---|---|---|
| `applieddate` | date | The city accepted the application as complete | 24% |
| `issueddate` | date | The permit was issued | 27% |
| `completeddate` | date | All inspections were finished | 44% |
| `expiresdate` | date | The permit runs out | 27% |

## Where

| Column | Type | Meaning | Empty |
|---|---|---|---|
| `originaladdress1` | text | Street address | <1% |
| `originalcity` | text | City, typed by hand | 5% |
| `originalstate` | text | State | 5% |
| `originalzip` | text | Zip code; keep as text | 5% |
| `latitude` | number | North-south position | <1% |
| `longitude` | number | East-west position | <1% |
| `location1` | point | Latitude and longitude again, in one column | <1% |
| `zoning` | text | Zoning code | 85% |
| `development_site` | text | The city's number for the property | 86% |

## Review time

| Column | Type | Meaning | Empty |
|---|---|---|---|
| `totaldaysplanreview` | number | Days from application to the end of all reviews | 79% |
| `daysinitialplanreview` | number | Days from application to the end of the first review | 79% |
| `daysplanreviewcity` | number | Review days when the city was responsible | 79% |
| `daysoutcorrections` | number | Review days when the applicant was making corrections | 10% |
| `daysissuepermitcity` | number | City-controlled days from application to issue | 96% |
| `numberreviewcycles` | number | Number of review rounds | 6% |
| `initialreviewcompletedate` | date | First review finished | 79% |
| `planreviewcompletedate` | date | All reviews finished | 79% |
| `readytoissuedate` | date | Ready to issue, waiting for final fees | 71% |

## Who

| Column | Type | Meaning | Empty |
|---|---|---|---|
| `contractorcompanyname` | text | Contractor on the permit | 83% |

## Columns the pipeline adds

Filled in as steps 4–6 build them: `record_id`, the content fingerprint, the neighborhood, the quality flags, and
`is_deleted_in_source`.
