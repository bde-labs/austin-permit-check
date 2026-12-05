# austin-permit-check

Check saved City of Austin Issued Construction Permits CSV and JSON exports offline for schema, derived-column, date, valuation, and parent-permit consistency.

[![Checks](https://github.com/bde-labs/austin-permit-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/austin-permit-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing on a saved portal export
uvx --from git+https://github.com/bde-labs/austin-permit-check austin-permit-check path/to/permits.csv --as-of 2026-12-04

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/austin-permit-check
austin-permit-check --json path/to/permits.json

# Or clone the repository and run the module / offline test suite
git clone https://github.com/bde-labs/austin-permit-check.git && cd austin-permit-check
python3 -B -m austin_permit_check [--json] [--as-of YYYY-MM-DD] [--no-parents] FILE.csv|FILE.json
bash check
```

Example output on a synthetic 6-row permit table:

```text
permits.csv - layout info: 6 rows; applieddate empty on 0, expiresdate on 0, completed_date on 0
permits.csv - last-30-days info: issued_in_last_30_days not tested (no --as-of)
permits.csv - dates info: applied-after-issue 0 (0 by more than 365 days), expires-before-issue 0, completed-before-issue 0 (0 by more than 30 days)
permits.csv - job-valuation-sum info: 0 of 1 rows with a job value and a trade value differ; 0 of them have trade values summing to 0
permits.csv - remodel-sum info: 0 of 1 rows with a remodel total and a remodel trade value differ
permits.csv - coordinates info: 1 rows have no latitude and no longitude
permits.csv - parents info: 3 trade permits name a parent: 0 missing, 0 not a BP
result errors=0 warnings=0 infos=7
counts coordinates=1 dates=1 job-valuation-sum=1 last-30-days=1 layout=1 parents=1 remodel-sum=1
not checked: street, description, legal description, contractor and applicant columns, permit statuses, fee schedules, whether any permit or project is sound
```

## Scope and data disclaimer

Engineering demo. An offline checker for a saved copy of the City of Austin, Texas "Issued Construction Permits" table (data.austintexas.gov, dataset id `3syk-w9eu`). It checks that a saved table is intact and agrees with the city's own column descriptions and with itself. It does not check whether any permit, project or building is correct, legal or safe. It judges arithmetic and order only.

The table is the City of Austin's. It may change at any time. The portal metadata lists it as a U.S. government work (`USGOV_WORKS`) and attributes it to the City of Austin.

The dataset carries an Austin Development Services disclaimer. In short:

1. The data are for informational use only and may differ from official department data.
2. The database is continuously updated, so reports run at different times may produce different results.
3. The department assumes no liability for decisions made in reliance on the data.

## Input

A file saved from the portal API, with the 43 fields listed in `austin_permit_check/fields.py`:

- `FILE.csv`: the API CSV (`https://data.austintexas.gov/resource/3syk-w9eu.csv`), header row of lowercase field names. The file is read row by row. Extra columns are ignored and never read.
- `FILE.json`: the API JSON array of row objects. The API leaves a key out when its value is empty, so an absent key or `null` is an empty value. Every value must be a JSON string. The whole JSON file is loaded at once, so use it for API pages, not for the whole table.

The tool never reads, stores or prints the street, description, legal description, contractor, applicant or phone fields.

## CLI and exit codes

```sh
python3 -B -m austin_permit_check [--json] [--as-of YYYY-MM-DD] [--no-parents] FILE.csv|FILE.json
```

- `--as-of` is the date the file was refreshed (the portal's "last updated" date). Without it, `issued_in_last_30_days` is not tested.
- `--no-parents` skips the parent-permit check, so the list of trade permits' `masterpermitnum` values and the set of building-permit `project_id`s are not kept. Every `permit_number` and `project_id` is still kept for the repeat test. With the parent check, peak memory was about 614 MB on the 2,388,131-row table of Dec 4, 2026 (Python 3.12).

To save a complete copy, page the API by a unique field (for example `$where=permit_number > '<last value>'` with `$order=permit_number`). On Dec 4, 2026, `$offset` paging repeated 992 rows and missed 1,190; the tool reports repeated keys as `layout` errors but cannot see missing rows.

Exit code: 2 for a usage or input problem, 1 when there is an error finding, else 0.

## What it checks

- `layout` (error): a field that does not fit the allowlist (dates `YYYY-MM-DDT00:00:00.000`, decimals, the five permit types, the permit number form), a required field that is empty, a repeated `permit_number` or `project_id`, a CSV row with the wrong number of fields.
- `derived` (error): `day_issued` is the weekday of `issue_date` (case ignored); `calendar_year_issued` is its year; `fiscal_year_issued` is its year plus 1 for October to December; `permit_class_mapped` is `Residential` when `permit_class` starts with `R`, else `Commercial`; the last two letters of `permit_number` equal `permittype`; one `permit_type_desc` for each `permittype`. The fiscal-year rule and the `R` rule were read from the portal's column descriptions on Dec 2, 2026.
- `last-30-days` (error, only with `--as-of`): `issued_in_last_30_days` is `Yes` exactly when `issue_date` is from 30 days before the as-of date to the as-of date.
- `applied-after-issue`, `expires-before-issue`, `completed-before-issue` (warnings) and `slow` (info, more than 3,650 days from application to issue).
- `job-valuation-sum` (warning): `total_job_valuation` differs by more than 0.005 from the sum of the trade valuations present. The city says the job value "will include" the trade values but gives no formula, so a difference is not proof of an error.
- `remodel-sum` and `remodel-over-total` (warnings): the remodel trade columns against `total_valuation_remodel`, and that total against `total_job_valuation`.
- `negative-sqft` and `coordinates` (warnings, the box is 29.8 to 30.9 north and -98.3 to -97.2 east); `floors` above 120 and `units` above 50,000 (info).
- `master-missing` and `master-not-bp` (warnings): an EP, MP or PP permit whose `masterpermitnum` is not a `project_id` in the file, or is one that is not a BP.

All money and size arithmetic uses `decimal.Decimal`. File-level `info` lines give the row count and the summary counts.

## Not checked

Street, description, legal description, contractor and applicant columns; permit statuses; fee schedules; whether any permit or project is sound.

## Tests

`bash check` runs the offline unit tests. They build tiny made-up tables in memory; every permit is invented and no City of Austin row is used.

## Contributing

Bug reports and synthetic fixtures are welcome. Open an [issue](https://github.com/bde-labs/austin-permit-check/issues) or start a [discussion](https://github.com/bde-labs/austin-permit-check/discussions). Run `bash check` from the repository root to verify all tests offline.
