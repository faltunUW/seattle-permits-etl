# Source profile: Seattle Building Permits

What the data is, whether we can trust it, and what's wrong with it. Measured live on 2026-12-22.

| | |
|---|---|
| **Publisher** | City of Seattle, Department of Construction and Inspections (SDCI) |
| **Page** | [data.seattle.gov, dataset 76t5-zqzr](https://data.seattle.gov/d/76t5-zqzr) |
| **Size** | 194,985 permits, 41 columns, one row per permit |
| **License** | Public Domain |
| **Updates** | Daily. Last updated 2026-12-22 02:05 UTC |
| **Covers** | Seattle: latitude 47.488 to 47.734, longitude -122.430 to -122.221 |
| **Time span** | Applications mostly from mid-2005 on; under 800 are dated before 2005, not counting placeholders |

## Can we trust it?

**Is it authentic?** Yes, as far as we can check:
- It's on the city's own website, and the site marks it as an official dataset from the City of Seattle.
- Every permit links to its page on the city's permit portal, so any row can be checked by hand. The portal blocks
  automated visits, so the pipeline doesn't try.
- **Independent check:** the US Census Bureau publishes new homes permitted in Seattle.

| Year | This dataset, homes added by "New" permits issued | US Census | Difference |
|---|---|---|---|
| 2023 | 5,805 | 5,299 | +10% |
| 2024 | 6,519 | 5,895 | +11% |
| 2025 | 5,605 | 4,366 | +28% |

The two agree on size and direction: up in 2024, down in 2025. They don't match exactly, and we haven't found out why.
The Census may count differently, or at a different time. The 2025 gap is large enough to look into before publishing
any housing totals. Census file: [2025, West region](https://www2.census.gov/econ/bps/Place/West%20Region/we2025a.txt).

**Is it up to date?** Yes. It was updated the same day we checked, and the newest application is from 2026-12-19.
The pipeline will save the source's last-updated time with every download, so old data can't pass as new.

**Is each permit listed once?** Yes. All 194,985 permit numbers are different.

## What's wrong with it

| Problem | Permits | Plan |
|---|---|---|
| No application date | 46,347 (24%) | Keep empty. 18,669 of them are marked Completed, so it isn't only new applications |
| Placeholder application date, 1900-01-01 | 21 | `flag_placeholder_date` |
| Placeholder issue / completion date | 4 / 2 | Same flag |
| No coordinates | 1,152 | `flag_missing_coords` |
| Coordinates, but in none of the 94 neighborhoods | 961 (step 5) | Neighborhood stays empty. 8 of them are far away and get `flag_outside_seattle_land`; see below |
| Issued before applied | 15, including placeholders | `flag_issued_before_applied` |
| Completed before issued | 10, including placeholders | `flag_completed_before_issued` |
| Negative number of days | 1,560 across all five day columns, as low as -2,302 (corrected in step 5) | `flag_negative_days` |
| Cost over $1 billion | 7 | `flag_very_high_cost`: please check, not "wrong" |
| City typed several ways (`SEATTLE`, `seattle`, `SEATLLE`) | 66 | Cleaned in step 4 |
| Address but no zip code | 9,280, mostly from 2018 on | Leave empty, never guess. 9,134 of them have coordinates, so they still get a neighborhood |
| Only one address per permit, even when the portal lists more | Unknown: the data doesn't show it | Known limit, see below |
| `N/A` written as text instead of left empty | 6,962 in `permitclass`, 78,593 in `housingcategory` | Cleaned in step 4 |
| Zip code that isn't 5 digits, such as `0` or `90` | 32 | `flag_invalid_zip` |

**Example of a cost we can't trust:** permit `7103217-CN` turns a tenant space into a hookah lounge for $3,320,000,555.
Two permits for one affordable housing building say $25 billion each. Any "total project value" that includes these is
wrong, but some very large costs may be real, such as $1.6 billion for a water treatment station.

**One address per permit.** Found by hand on 2026-12-22: the portal lists two addresses for permit `6883542-DM`,
5244 Rainier Ave S and 5201 42nd Ave S. The dataset has only the first and gives no hint of the second. The likely
reason is that one project covers both: related permits describe three apartment buildings, one filed at each of these
addresses. So a permit's location means "one point on the site", and a large site near a border could be counted in
only one of its neighborhoods.

**Negative days, corrected 2026-12-23.** The first count (83) looked only at `totaldaysplanreview`. The other day columns
have more: 1,478 in `daysplanreviewcity` and 295 in `daysissuepermitcity`. A permit can have several, so the total is
1,560 permits. We don't know why the city's numbers go below zero.

**Permits beside the water.** 961 permits have coordinates but are in none of the 94 shapes. Most of them (953) are
within about 260 meters of one, and many are houseboats and docks, because the shapes stop near the shore. The other 8
are 445 meters to 2.6 kilometers away, south of the city. All counts in this section are from the 2026-12-23 snapshot.

## Download notes for step 3

- Ask for pages in a fixed order (`$order=:id`), or rows can repeat or go missing between pages.
- We use the CSV version (D-13). In the JSON version, empty columns are left out of a row completely, and `link` and `location1` are nested.
- Asking for all 41 empty counts in one request made the server fail (error 500). One column at a time worked.

## Neighborhood lookup

94 polygons from the City of Seattle's Neighborhood Map Atlas (license ODC PDDL), checked 2026-12-20. See
[`PLAN.md`](PLAN.md) §3.
