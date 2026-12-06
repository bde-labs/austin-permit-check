"""Offline tests. Every permit here is made up; no real City of Austin row is used."""
import io
import json
import unittest
from typing import Dict, List, Optional, Tuple

from austin_permit_check.cli import FOOTER, USAGE, main
from austin_permit_check.fields import FIELDS

DESCS = {"BP": "Building Permit", "EP": "Electrical Permit", "MP": "Mechanical Permit",
         "PP": "Plumbing Permit", "DS": "Driveway / Sidewalks"}

# Six invented permits. Permit numbers use the year 2099, so none is real.
# (type, permit class, applied, issued, weekday, fiscal year, master)
BASE: List[Dict[str, str]] = []
for _n, (_type, _class, _applied, _issue, _day, _fy, _master) in enumerate([
        ("BP", "R- 101 Single Family Houses", "2021-03-01", "2021-03-11", "THURSDAY", "2021", ""),
        ("EP", "", "2021-09-20", "2021-10-04", "MONDAY", "2022", "99000001"),
        ("MP", "Commercial", "2021-12-01", "2021-12-31", "FRIDAY", "2022", "99000001"),
        ("PP", "Residential", "2021-06-01", "2021-06-15", "TUESDAY", "2021", "99000001"),
        ("DS", "C- 437 Addn & Alter (Non-Res)", "2021-07-01", "2021-08-02", "MONDAY", "2021", ""),
        ("BP", "C- 101 Commercial Test", "2021-10-01", "2021-11-11", "THURSDAY", "2022", ""),
], start=1):
    _row = {f: "" for f in FIELDS}
    _row.update({
        "permittype": _type, "permit_type_desc": DESCS[_type], "permit_number": "2099-%06d %s" % (_n, _type),
        "permit_class_mapped": "Residential" if _class.startswith("R") else "Commercial",
        "permit_class": _class, "work_class": "New", "applieddate": _applied + "T00:00:00.000",
        "issue_date": _issue + "T00:00:00.000", "day_issued": _day, "calendar_year_issued": "2021",
        "fiscal_year_issued": _fy, "issued_in_last_30_days": "No", "status_current": "Final",
        "statusdate": "2022-01-10T00:00:00.000", "expiresdate": "2022-06-30T00:00:00.000",
        "completed_date": "2022-01-10T00:00:00.000", "number_of_floors": "1", "housing_units": "1",
        "council_district": "5", "jurisdiction": "TEST FULL PURPOSE", "project_id": str(99000000 + _n),
        "masterpermitnum": _master, "latitude": "30.25", "longitude": "-97.75", "original_zip": "78701",
        "original_state": "TX", "original_city": "TESTVILLE",
    })
    BASE.append(_row)
BASE[0].update({"total_job_valuation": "49000", "building_valuation": "40000", "electrical_valuation": "9000"})
BASE[4].update({"latitude": "", "longitude": ""})
BASE[5].update({"total_job_valuation": "5000", "total_valuation_remodel": "1000",
                "building_valuation_remodel": "600", "electrical_valuation_remodel": "400",
                "remodel_repair_sqft": "250", "number_of_floors": "3", "housing_units": "0"})


def rows(changes: Optional[Dict[int, Dict[str, str]]] = None) -> List[Dict[str, str]]:
    out = [dict(r) for r in BASE]
    for i, change in (changes or {}).items():
        out[i - 1].update(change)
    return out


def to_csv(table: List[Dict[str, str]], header: Optional[List[str]] = None) -> bytes:
    names = header if header is not None else list(FIELDS)
    lines = [",".join(names)]
    for r in table:
        lines.append(",".join('"%s"' % r.get(n, "") if r.get(n, "") != "" else "" for n in names))
    return ("\n".join(lines) + "\n").encode("utf-8")


def to_json(table: List[Dict[str, object]]) -> bytes:
    return json.dumps([{k: v for k, v in r.items() if v != ""} for r in table]).encode("utf-8")


def run(data: bytes, name: str = "t.csv", extra: Optional[List[str]] = None) -> Tuple[int, str, str]:
    def opener(path: str) -> io.BytesIO:
        if path != name:
            raise AssertionError(path)
        return io.BytesIO(data)
    out, err = io.StringIO(), io.StringIO()
    code = main((extra or []) + [name], out, err, opener)
    return code, out.getvalue(), err.getvalue()


def findings(text: str) -> List[str]:
    """Finding lines without the file name and without the file-level info lines."""
    keep = []
    for line in text.splitlines():
        if line.startswith("t.csv ") or line.startswith("t.json "):
            rest = line.split(" ", 1)[1]
            if not rest.startswith("- "):
                keep.append(rest)
    return keep


def file_infos(text: str) -> List[str]:
    return [line.split(" ", 1)[1] for line in text.splitlines()
            if line.startswith("t.csv - ") or line.startswith("t.json - ")]


INFO_CLEAN = [
    "t.csv - layout info: 6 rows; applieddate empty on 0, expiresdate on 0, completed_date on 0",
    "t.csv - last-30-days info: issued_in_last_30_days not tested (no --as-of)",
    "t.csv - dates info: applied-after-issue 0 (0 by more than 365 days), expires-before-issue 0, "
    "completed-before-issue 0 (0 by more than 30 days)",
    "t.csv - job-valuation-sum info: 0 of 1 rows with a job value and a trade value differ; "
    "0 of them have trade values summing to 0",
    "t.csv - remodel-sum info: 0 of 1 rows with a remodel total and a remodel trade value differ",
    "t.csv - coordinates info: 1 rows have no latitude and no longitude",
    "t.csv - parents info: 3 trade permits name a parent: 0 missing, 0 not a BP",
]


class RowTests(unittest.TestCase):
    def test_clean_rows_only_info(self) -> None:
        code, out, err = run(to_csv(rows()))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "\n".join(INFO_CLEAN + [
            "result errors=0 warnings=0 infos=7",
            "counts coordinates=1 dates=1 job-valuation-sum=1 last-30-days=1 layout=1 parents=1 remodel-sum=1",
            FOOTER]) + "\n")

    def test_day_issued_one_day_off(self) -> None:
        code, out, _ = run(to_csv(rows({1: {"day_issued": "FRIDAY"}, 2: {"day_issued": "monday"},
                                        3: {"day_issued": "Friday"}})))
        self.assertEqual(code, 1)
        self.assertEqual(findings(out), [
            "2099-000001 BP derived error: day_issued is FRIDAY but issue_date is a THURSDAY",
        ])

    def test_fiscal_year_one_low_in_october(self) -> None:
        code, out, _ = run(to_csv(rows({2: {"fiscal_year_issued": "2021"}, 4: {"fiscal_year_issued": "2022"},
                                        6: {"fiscal_year_issued": "2022.0"}})))
        self.assertEqual(code, 1)
        self.assertEqual(findings(out), [
            "2099-000002 EP derived error: fiscal_year_issued is 2021 but issue_date gives 2022",
            "2099-000004 PP derived error: fiscal_year_issued is 2022 but issue_date gives 2021",
        ])

    def test_calendar_year_wrong(self) -> None:
        code, out, _ = run(to_csv(rows({5: {"calendar_year_issued": "2020"}})))
        self.assertEqual(code, 1)
        self.assertEqual(findings(out), [
            "2099-000005 DS derived error: calendar_year_issued is 2020 but issue_date gives 2021",
        ])

    def test_class_mapped_rule(self) -> None:
        code, out, _ = run(to_csv(rows({1: {"permit_class_mapped": "Commercial"},
                                        2: {"permit_class_mapped": "Residential"},
                                        3: {"permit_class": "r- 101 lower case"},
                                        5: {"permit_class": "Residential", "permit_class_mapped": "Residential"}})))
        self.assertEqual(code, 1)
        self.assertEqual(findings(out), [
            "2099-000001 BP derived error: permit_class_mapped is Commercial but the permit_class rule gives Residential",
            "2099-000002 EP derived error: permit_class_mapped is Residential but the permit_class rule gives Commercial",
        ])

    def test_suffix_and_desc(self) -> None:
        code, out, _ = run(to_csv(rows({3: {"permit_number": "2099-000003 PP"},
                                        6: {"permit_type_desc": "Building Permit (test)"}})))
        self.assertEqual(code, 1)
        self.assertEqual(findings(out), [
            "2099-000003 PP derived error: permit_number ends in PP but permittype is MP",
            "2099-000006 BP derived error: permit_type_desc differs from the first BP row",
        ])

    def test_last_30_days_with_as_of(self) -> None:
        table = rows({3: {"issued_in_last_30_days": "Yes"}, 6: {"issued_in_last_30_days": "Yes"}})
        code, out, _ = run(to_csv(table), extra=["--as-of", "2021-12-31"])
        self.assertEqual(code, 1)
        self.assertEqual(findings(out), [
            "2099-000006 BP last-30-days error: issued_in_last_30_days is Yes but the issue_date gives No "
            "for --as-of 2021-12-31",
        ])
        self.assertNotIn("not tested (no --as-of)", out)
        # 2022-01-30 minus 30 days is 2021-12-31, the issue date: the edge is inclusive.
        code, out, _ = run(to_csv(rows({3: {"issued_in_last_30_days": "Yes"}})), extra=["--as-of", "2022-01-30"])
        self.assertEqual((code, findings(out)), (0, []))
        code, out, _ = run(to_csv(rows({3: {"issued_in_last_30_days": "Yes"}})), extra=["--as-of", "2022-01-31"])
        self.assertEqual(findings(out), [
            "2099-000003 MP last-30-days error: issued_in_last_30_days is Yes but the issue_date gives No "
            "for --as-of 2022-01-31",
        ])
        code, out, _ = run(to_csv(rows()), extra=["--as-of", "0001-01-01"])
        self.assertEqual((code, findings(out)), (0, []))
        code, out, _ = run(to_csv(rows({3: {"issued_in_last_30_days": "YES"}})), extra=["--as-of", "2021-12-31"])
        self.assertEqual(findings(out), [
            "2099-000003 MP last-30-days error: issued_in_last_30_days is YES but the issue_date gives Yes "
            "for --as-of 2021-12-31",
        ])

    def test_dates_warnings(self) -> None:
        code, out, _ = run(to_csv(rows({
            1: {"applieddate": "2022-03-11T00:00:00.000"},
            2: {"applieddate": "2022-10-05T00:00:00.000", "expiresdate": "2021-10-03T00:00:00.000"},
            3: {"completed_date": "2021-12-01T00:00:00.000"},
            4: {"completed_date": "2021-05-15T00:00:00.000", "expiresdate": "",
                "applieddate": "2011-06-18T00:00:00.000"},
            5: {"applieddate": "2011-08-02T00:00:00.000", "completed_date": ""},
            6: {"applieddate": "2021-11-11T00:00:00.000", "completed_date": "2021-11-11T00:00:00.000",
                "expiresdate": "2021-11-11T00:00:00.000"},
        })))
        self.assertEqual(code, 0)
        self.assertEqual(findings(out), [
            "2099-000001 BP applied-after-issue warning: applieddate is 365 days after issue_date",
            "2099-000002 EP applied-after-issue warning: applieddate is 366 days after issue_date",
            "2099-000002 EP expires-before-issue warning: expiresdate is 1 days before issue_date",
            "2099-000003 MP completed-before-issue warning: completed_date is 30 days before issue_date",
            "2099-000004 PP completed-before-issue warning: completed_date is 31 days before issue_date",
            "2099-000005 DS slow info: 3653 days from applieddate to issue_date (more than 3650)",
        ])
        infos = file_infos(out)
        self.assertIn("- layout info: 6 rows; applieddate empty on 0, expiresdate on 1, completed_date on 1", infos)
        self.assertIn("- dates info: applied-after-issue 2 (1 by more than 365 days), expires-before-issue 1, "
                      "completed-before-issue 2 (1 by more than 30 days)", infos)

    def test_job_valuation_49000_against_zero(self) -> None:
        code, out, _ = run(to_csv(rows({
            1: {"building_valuation": "0", "electrical_valuation": ""},
            2: {"total_job_valuation": "1500.50", "electrical_valuation": "1500.496"},
            5: {"total_job_valuation": "1", "building_valuation": "0.00000000000000000000"},
            3: {"total_job_valuation": "100", "mechanical_valuation": "60", "medgas_valuation": "30"},
            4: {"total_job_valuation": "700", "plumbing_valuation": "0.5"},
        })))
        self.assertEqual(code, 0)
        self.assertEqual(findings(out), [
            "2099-000001 BP job-valuation-sum warning: total_job_valuation is 49000 but building_valuation = 0",
            "2099-000003 MP job-valuation-sum warning: total_job_valuation is 100 but "
            "mechanical_valuation + medgas_valuation = 90",
            "2099-000004 PP job-valuation-sum warning: total_job_valuation is 700 but plumbing_valuation = 0.5",
            "2099-000005 DS job-valuation-sum warning: total_job_valuation is 1 but "
            "building_valuation = 0.00000000000000000000",
        ])
        self.assertIn("- job-valuation-sum info: 4 of 5 rows with a job value and a trade value differ; "
                      "2 of them have trade values summing to 0", file_infos(out))

    def test_job_valuation_within_half_cent(self) -> None:
        code, out, _ = run(to_csv(rows({1: {"electrical_valuation": "9000.005"},
                                        2: {"total_job_valuation": "10", "plumbing_valuation": "10.0051"}})))
        self.assertEqual(code, 0)
        self.assertEqual(findings(out), [
            "2099-000002 EP job-valuation-sum warning: total_job_valuation is 10 but plumbing_valuation = 10.0051",
        ])

    def test_remodel_checks(self) -> None:
        code, out, _ = run(to_csv(rows({
            6: {"total_valuation_remodel": "6000", "mechanical_valuation_remodel": "5000"},
            1: {"total_valuation_remodel": "900", "plumbing_valuation_remodel": "800"},
            2: {"total_job_valuation": "300", "total_valuation_remodel": "300"},
        })))
        self.assertEqual(code, 0)
        self.assertEqual(findings(out), [
            "2099-000001 BP remodel-sum warning: total_valuation_remodel is 900 but plumbing_valuation_remodel = 800",
            "2099-000006 BP remodel-over-total warning: total_valuation_remodel is 6000 but total_job_valuation is 5000",
        ])
        self.assertIn("- remodel-sum info: 1 of 2 rows with a remodel total and a remodel trade value differ",
                      file_infos(out))

    def test_sqft_floors_units(self) -> None:
        code, out, _ = run(to_csv(rows({
            1: {"total_new_add_sqft": "-12", "remodel_repair_sqft": "-0.5", "total_existing_bldg_sqft": "-1"},
            2: {"number_of_floors": "121", "housing_units": "50001", "total_new_add_sqft": "0"},
            3: {"number_of_floors": "120", "housing_units": "50000"},
        })))
        self.assertEqual(code, 0)
        self.assertEqual(findings(out), [
            "2099-000001 BP negative-sqft warning: total_existing_bldg_sqft is -1",
            "2099-000001 BP negative-sqft warning: remodel_repair_sqft is -0.5",
            "2099-000001 BP negative-sqft warning: total_new_add_sqft is -12",
            "2099-000002 EP floors info: number_of_floors is 121 (more than 120)",
            "2099-000002 EP units info: housing_units is 50001 (more than 50000)",
        ])

    def test_coordinates(self) -> None:
        code, out, _ = run(to_csv(rows({
            1: {"latitude": "3.0267"},
            2: {"longitude": ""},
            3: {"latitude": "30.9", "longitude": "-97.2"},
            4: {"latitude": "29.8", "longitude": "-98.3"},
            6: {"longitude": "-98.31"},
        })))
        self.assertEqual(code, 0)
        box = "latitude or longitude is outside the Austin box 29.8 to 30.9, -98.3 to -97.2"
        self.assertEqual(findings(out), [
            "2099-000001 BP coordinates warning: " + box,
            "2099-000002 EP coordinates warning: only one of latitude and longitude is present",
            "2099-000006 BP coordinates warning: " + box,
        ])
        self.assertNotIn("3.0267", out)

    def test_master_missing_and_not_bp(self) -> None:
        code, out, _ = run(to_csv(rows({
            2: {"masterpermitnum": "99000077"},
            3: {"masterpermitnum": "99000005"},
            5: {"masterpermitnum": "99000077"},
            6: {"masterpermitnum": "88000000"},
        })))
        self.assertEqual(code, 0)
        self.assertEqual(findings(out), [
            "2099-000002 EP master-missing warning: masterpermitnum is not a project_id in the file",
            "2099-000003 MP master-not-bp warning: masterpermitnum names a permit that is not a BP",
        ])
        lines = out.splitlines()
        self.assertEqual(lines[-7:-4], [
            "t.csv - coordinates info: 1 rows have no latitude and no longitude",
            "t.csv 2099-000002 EP master-missing warning: masterpermitnum is not a project_id in the file",
            "t.csv 2099-000003 MP master-not-bp warning: masterpermitnum names a permit that is not a BP",
        ])
        self.assertEqual(lines[-4], "t.csv - parents info: 3 trade permits name a parent: 1 missing, 1 not a BP")

    def test_no_parents(self) -> None:
        code, out, _ = run(to_csv(rows({2: {"masterpermitnum": "99000077"}})), extra=["--no-parents"])
        self.assertEqual((code, findings(out)), (0, []))
        self.assertIn("- parents info: parent permits not tested (--no-parents)", file_infos(out))

    def test_repeated_keys_are_layout(self) -> None:
        code, out, _ = run(to_csv(rows({2: {"project_id": "99000001"}, 4: {"permit_number": "2099-000003 MP"}})))
        self.assertEqual(code, 1)
        self.assertEqual(findings(out), [
            "2099-000002 EP layout error: project_id repeats an earlier row",
            "2099-000003 MP layout error: permit_number repeats an earlier row",
            "2099-000003 MP derived error: permit_number ends in MP but permittype is PP",
        ])

    def test_bad_values_are_layout(self) -> None:
        code, out, _ = run(to_csv(rows({
            1: {"total_job_valuation": "49,000", "issue_date": "2021-02-30T00:00:00.000"},
            2: {"applieddate": "2021-09-20", "latitude": "1e3", "permittype": "XX"},
            3: {"permit_number": "TEST-0003 MP", "day_issued": "FRI DAY", "project_id": ""},
            4: {"calendar_year_issued": " 2021", "masterpermitnum": "+99000001"},
            5: {"total_job_valuation": "10", "building_valuation": "1.2.3"},
            6: {"permit_number": "2099-000006 BPX"},
        })))
        self.assertEqual(code, 1)
        self.assertEqual(findings(out), [
            "2099-000001 BP layout error: issue_date is not a date of the form YYYY-MM-DDT00:00:00.000",
            "2099-000001 BP layout error: total_job_valuation is not a decimal",
            "2099-000002 EP layout error: permittype is not one of BP, DS, EP, MP, PP",
            "2099-000002 EP layout error: applieddate is not a date of the form YYYY-MM-DDT00:00:00.000",
            "2099-000002 EP layout error: latitude is not a decimal",
            "row3 layout error: permit_number is not 2 to 12 digits, a hyphen, 6 digits, a space and 2 capital letters",
            "row3 layout error: day_issued is not 1 to 20 letters",
            "row3 layout error: project_id is empty",
            "2099-000004 PP layout error: calendar_year_issued is not a decimal",
            "2099-000004 PP layout error: masterpermitnum is not a decimal",
            "2099-000005 DS layout error: building_valuation is not a decimal",
            "row6 layout error: permit_number is not 2 to 12 digits, a hyphen, 6 digits, a space and 2 capital letters",
        ])
        self.assertNotIn("TEST-0003", out)

    def test_row_length_mismatch(self) -> None:
        data = to_csv(rows()) + b'"1","2"\n'
        code, out, _ = run(data)
        self.assertEqual(code, 1)
        self.assertEqual(findings(out), ["row7 layout error: row has 2 fields but the header has 43"])
        self.assertIn("- layout info: 7 rows; applieddate empty on 0, expiresdate on 0, completed_date on 0",
                      file_infos(out))


class InputTests(unittest.TestCase):
    def test_missing_field_exit_2(self) -> None:
        header = [f for f in FIELDS if f not in ("masterpermitnum", "original_city")]
        code, out, err = run(to_csv(rows(), header))
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, "t.csv: input error: the header lacks masterpermitnum, original_city\n")

    def test_input_errors(self) -> None:
        good = to_csv(rows())
        cases = [
            (b"", "the file is empty"),
            (b"\xff\xfe" + good, "the file is not UTF-8 text"),
            (good.replace(b"TESTVILLE", b"TEST\x00VILLE", 1), "the file contains a NUL character"),
            (good.replace(b"\n", b"," + b"permittype\n", 1), "the header repeats permittype"),
            (good + b'"unterminated\n', "CSV parse error on line 8"),
            (good.replace(b'"TESTVILLE"', b'"TEST"VILLE"', 1), "CSV parse error on line 2"),
        ]
        for data, reason in cases:
            code, out, err = run(data)
            self.assertEqual((code, out, err), (2, "", "t.csv: input error: %s\n" % reason), reason)

    def test_bom_and_extra_columns(self) -> None:
        header = list(FIELDS) + ["street_name", "description", "contractor_company_name"]
        table = rows()
        for r in table:
            r.update({"street_name": "1 TEST ST", "description": "TEST WORK", "contractor_company_name": "TEST CO"})
        code, out, err = run(b"\xef\xbb\xbf" + to_csv(table, header))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(file_infos(out), [line.split(" ", 1)[1] for line in INFO_CLEAN])

    def test_text_never_printed(self) -> None:
        redacted_text = "SECRETTEXT 0100 TEST ST"
        table = rows({1: {"permit_class": redacted_text, "permit_class_mapped": "Commercial", "work_class": redacted_text,
                          "status_current": redacted_text, "jurisdiction": redacted_text, "original_city": redacted_text},
                      2: {"permit_type_desc": redacted_text}, 3: {"day_issued": redacted_text}})
        for data, name in ((to_csv(table), "t.csv"), (to_json(table), "t.json")):
            code, out, err = run(data, name)
            self.assertEqual(code, 1)
            self.assertNotIn("SECRETTEXT", out + err)
            self.assertNotIn("0100", out + err)

    def test_json_rows(self) -> None:
        table: List[Dict[str, object]] = [dict(r) for r in rows()]
        table[0]["latitude"] = 30.25
        table[1]["masterpermitnum"] = None
        table[2]["project_id"] = ["99000003"]
        code, out, err = run(to_json(table), "t.json")
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(findings(out), [
            "2099-000001 BP layout error: latitude is not a text value",
            "2099-000003 MP layout error: project_id is not a text value",
        ])
        self.assertIn("- parents info: 2 trade permits name a parent: 0 missing, 0 not a BP", file_infos(out))

    def test_csv_and_json_agree(self) -> None:
        table = rows({1: {"building_valuation": "0", "electrical_valuation": ""},
                      2: {"masterpermitnum": "99000077", "applieddate": "2021-10-05T00:00:00.000"},
                      4: {"latitude": "", "longitude": "", "expiresdate": ""},
                      5: {"day_issued": "SUNDAY"}})
        code_csv, out_csv, _ = run(to_csv(table))
        code_json, out_json, _ = run(to_json(table), "t.json")
        self.assertEqual(code_csv, code_json)
        self.assertEqual(out_csv.replace("t.csv ", "t.json "), out_json)

    def test_json_input_errors(self) -> None:
        cases = [
            (b"{", "the file is not valid JSON"),
            (b"[" * 150 + b"]" * 150, "the file is not valid JSON"),
            (b'[{"a": ' + b"[" * 150 + b"]" * 150 + b"}]", "the file is not valid JSON"),
            (b"[" * 100000 + b"]" * 100000, "the file is not valid JSON"),
            (b'{"a": 1}', "the top level is not a list"),
            (b'[{"permittype": "BP"}, 7]', "item 2 is not an object"),
            (b'["\x00"]', "the file contains a NUL character"),
            (b'[{"latitude":1e999999999999999999999999999999999}]',
             "a JSON number is outside the supported range"),
            (b'[1e999999999999999999999999999999999999999999]',
             "a JSON number is outside the supported range"),
        ]
        for data, reason in cases:
            code, out, err = run(data, "t.json")
            self.assertEqual((code, out, err), (2, "", "t.json: input error: %s\n" % reason), reason)
        brackets_in_string = rows({1: {"note": "[" * 200 + '"[' * 50}})
        code, _, err = run(to_json(brackets_in_string), "t.json")
        self.assertEqual((code, err), (0, ""))


class CliTests(unittest.TestCase):
    def test_usage_errors(self) -> None:
        cases = [
            ([], "exactly one FILE is required"),
            (["a.csv", "b.csv"], "exactly one FILE is required"),
            (["a.txt"], "FILE must end in .csv or .json"),
            (["--json", "--json", "a.csv"], "--json given twice"),
            (["--no-parents", "--no-parents", "a.csv"], "--no-parents given twice"),
            (["--as-of", "2021-12-31", "--as-of", "2021-12-31", "a.csv"], "--as-of given twice"),
            (["--as-of", "2021-02-30", "a.csv"], "--as-of needs a date YYYY-MM-DD"),
            (["--as-of", "20211231", "a.csv"], "--as-of needs a date YYYY-MM-DD"),
            (["--as-of", "2021/12/31", "a.csv"], "--as-of needs a date YYYY-MM-DD"),
            (["a.csv", "--as-of"], "--as-of needs a date YYYY-MM-DD"),
            (["-", "a.csv"], 'unexpected option "-"'),
            (["--as-of=2021-12-31", "a.csv"], 'unexpected option "--as-of=2021-12-31"'),
        ]
        for argv, reason in cases:
            out, err = io.StringIO(), io.StringIO()
            code = main(argv, out, err, lambda p: io.BytesIO(b""))
            self.assertEqual((code, out.getvalue(), err.getvalue()), (2, "", "error: %s\n%s\n" % (reason, USAGE)),
                             argv)

    def test_unreadable_file(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        code = main(["/nonexistent-dir-for-test/none.csv"], out, err)
        self.assertEqual((code, out.getvalue()), (2, ""))
        self.assertEqual(err.getvalue(), "/nonexistent-dir-for-test/none.csv: input error: cannot read the file\n")
        out, err = io.StringIO(), io.StringIO()
        code = main(["--json", "/nonexistent-dir-for-test/none.csv"], out, err)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out.getvalue())["input_error"],
                         "/nonexistent-dir-for-test/none.csv: input error: cannot read the file")

    def test_json_output(self) -> None:
        code, out, err = run(to_csv(rows({1: {"day_issued": "FRIDAY"}})), extra=["--json", "--as-of", "2022-12-31"])
        self.assertEqual((code, err), (1, ""))
        obj = json.loads(out)
        self.assertEqual(sorted(obj), ["counts", "errors", "file", "findings", "infos", "input_error",
                                       "not_checked", "warnings"])
        self.assertEqual((obj["file"], obj["input_error"], obj["errors"], obj["warnings"], obj["infos"]),
                         ("t.csv", None, 1, 0, 6))
        self.assertEqual(obj["findings"][0], {
            "permit": "2099-000001 BP", "check": "derived", "severity": "error",
            "message": "day_issued is FRIDAY but issue_date is a THURSDAY"})
        self.assertEqual(obj["counts"], {"coordinates": 1, "dates": 1, "derived": 1, "job-valuation-sum": 1,
                                         "layout": 1, "parents": 1, "remodel-sum": 1})
        self.assertEqual(obj["not_checked"], FOOTER)
        self.assertEqual(out, json.dumps(obj, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    unittest.main()
