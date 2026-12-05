"""The row checks: layout, derived columns, dates, values and parent permits."""
import datetime
from decimal import Decimal, localcontext
from typing import Dict, List, Optional, Set, Tuple

from .fields import (
    APPLIED_LATE_DAYS, CENT, COMPLETED_EARLY_DAYS, DATE_RE, DATES, DECIMAL_RE, DECIMALS, FIELDS,
    FLOORS_MAX, LABEL_RE, LAST_DAYS, LAT_BOX, LON_BOX, PERMIT_NUMBER_RE, PERMIT_TYPES,
    REMODEL_TRADES, REQUIRED, SLOW_DAYS, SQFT, TRADE_TYPES, TRADES, UNITS_MAX, WEEKDAYS,
)
from .model import Report

KEYS: Tuple[str, ...] = ("permit_number", "project_id")


class Checker:
    """Feed rows in file order with check_row, then call finish once."""

    def __init__(self, report: Report, as_of: Optional[datetime.date], parents: bool) -> None:
        self.report = report
        self.as_of = as_of
        self.parents = parents
        self.rows = 0
        self.empty: Dict[str, int] = {"applieddate": 0, "expiresdate": 0, "completed_date": 0}
        self.applied_late = 0
        self.applied_late_long = 0
        self.expires_early = 0
        self.completed_early = 0
        self.completed_early_long = 0
        self.job_both = 0
        self.job_differs = 0
        self.job_zero = 0
        self.remodel_both = 0
        self.remodel_differs = 0
        self.no_coordinates = 0
        self.seen: Dict[str, Set[str]] = {"permit_number": set(), "project_id": set()}
        self.bp_projects: Set[str] = set()
        self.masters: List[Tuple[str, str]] = []
        self.descs: Dict[str, str] = {}

    def check_row(self, number: int, values: Optional[Dict[str, Optional[str]]], problem: str) -> None:
        self.rows += 1
        if values is None:
            self.report.add("row%d" % number, "layout", "error", problem)
            return
        permit = values["permit_number"]
        name = permit if permit is not None and PERMIT_NUMBER_RE.fullmatch(permit) else "row%d" % number
        good: Dict[str, str] = {}
        for f in FIELDS:
            problem = _layout_problem(f, values[f])
            if problem:
                self.report.add(name, "layout", "error", problem)
            else:
                good[f] = values[f] or ""
        for f in KEYS:
            if f in good:
                if good[f] in self.seen[f]:
                    self.report.add(name, "layout", "error", "%s repeats an earlier row" % f)
                else:
                    self.seen[f].add(good[f])
        for f in self.empty:
            if good.get(f) == "":
                self.empty[f] += 1
        self._derived(name, good)
        self._dates(name, good)
        self._values(name, good)
        self._remember_parent(name, good)

    def _derived(self, name: str, good: Dict[str, str]) -> None:
        kind = good.get("permittype")
        if kind is not None:
            permit = good.get("permit_number")
            if permit is not None and permit[-2:] != kind:
                self.report.add(name, "derived", "error",
                                "permit_number ends in %s but permittype is %s" % (permit[-2:], kind))
            desc = good.get("permit_type_desc")
            if desc is not None:
                first = self.descs.setdefault(kind, desc)
                if desc != first:
                    self.report.add(name, "derived", "error",
                                    "permit_type_desc differs from the first %s row" % kind)
        cls, mapped = good.get("permit_class"), good.get("permit_class_mapped")
        if cls is not None and mapped is not None:
            expected = "Residential" if cls.startswith("R") else "Commercial"
            if mapped != expected:
                self.report.add(name, "derived", "error",
                                "permit_class_mapped is %s but the permit_class rule gives %s" % (mapped, expected))
        if "issue_date" not in good:
            return
        issue = _date(good["issue_date"])
        assert issue is not None
        day = good.get("day_issued")
        if day is not None and day.upper() != WEEKDAYS[issue.weekday()]:
            self.report.add(name, "derived", "error",
                            "day_issued is %s but issue_date is a %s" % (day, WEEKDAYS[issue.weekday()]))
        fiscal = issue.year + (1 if issue.month >= 10 else 0)
        for f, expected in (("calendar_year_issued", issue.year), ("fiscal_year_issued", fiscal)):
            stated = good.get(f)
            if stated is not None and Decimal(stated) != expected:
                self.report.add(name, "derived", "error",
                                "%s is %s but issue_date gives %d" % (f, stated, expected))
        flag = good.get("issued_in_last_30_days")
        if self.as_of is not None and flag is not None:
            recent = 0 <= (self.as_of - issue).days <= LAST_DAYS
            expected_flag = "Yes" if recent else "No"
            if flag != expected_flag:
                self.report.add(name, "last-30-days", "error",
                                "issued_in_last_30_days is %s but the issue_date gives %s for --as-of %s"
                                % (flag, expected_flag, self.as_of.isoformat()))

    def _dates(self, name: str, good: Dict[str, str]) -> None:
        if good.get("issue_date", "") == "":
            return
        issue = _day(good["issue_date"])
        applied = good.get("applieddate", "")
        if applied != "":
            gap = issue - _day(applied)
            if gap < 0:
                self.applied_late += 1
                if -gap > APPLIED_LATE_DAYS:
                    self.applied_late_long += 1
                self.report.add(name, "applied-after-issue", "warning",
                                "applieddate is %d days after issue_date" % -gap)
            elif gap > SLOW_DAYS:
                self.report.add(name, "slow", "info",
                                "%d days from applieddate to issue_date (more than %d)" % (gap, SLOW_DAYS))
        expires = good.get("expiresdate", "")
        if expires != "" and _day(expires) < issue:
            self.expires_early += 1
            self.report.add(name, "expires-before-issue", "warning",
                            "expiresdate is %d days before issue_date" % (issue - _day(expires)))
        completed = good.get("completed_date", "")
        if completed != "" and _day(completed) < issue:
            gap = issue - _day(completed)
            self.completed_early += 1
            if gap > COMPLETED_EARLY_DAYS:
                self.completed_early_long += 1
            self.report.add(name, "completed-before-issue", "warning",
                            "completed_date is %d days before issue_date" % gap)

    def _values(self, name: str, good: Dict[str, str]) -> None:
        with localcontext() as ctx:
            ctx.prec = 60
            self._sum(name, good, "total_job_valuation", TRADES, "job-valuation-sum")
            self._sum(name, good, "total_valuation_remodel", REMODEL_TRADES, "remodel-sum")
            job, remodel = good.get("total_job_valuation", ""), good.get("total_valuation_remodel", "")
            if job != "" and remodel != "" and Decimal(remodel) > Decimal(job):
                self.report.add(name, "remodel-over-total", "warning",
                                "total_valuation_remodel is %s but total_job_valuation is %s" % (remodel, job))
        for f in SQFT:
            v = good.get(f, "")
            if v != "" and Decimal(v) < 0:
                self.report.add(name, "negative-sqft", "warning", "%s is %s" % (f, v))
        floors = good.get("number_of_floors", "")
        if floors != "" and Decimal(floors) > FLOORS_MAX:
            self.report.add(name, "floors", "info", "number_of_floors is %s (more than %d)" % (floors, FLOORS_MAX))
        units = good.get("housing_units", "")
        if units != "" and Decimal(units) > UNITS_MAX:
            self.report.add(name, "units", "info", "housing_units is %s (more than %d)" % (units, UNITS_MAX))
        lat, lon = good.get("latitude"), good.get("longitude")
        if lat is not None and lon is not None:
            if lat == "" and lon == "":
                self.no_coordinates += 1
            elif lat == "" or lon == "":
                self.report.add(name, "coordinates", "warning", "only one of latitude and longitude is present")
            elif not (LAT_BOX[0] <= Decimal(lat) <= LAT_BOX[1] and LON_BOX[0] <= Decimal(lon) <= LON_BOX[1]):
                self.report.add(name, "coordinates", "warning",
                                "latitude or longitude is outside the Austin box %s to %s, %s to %s"
                                % (LAT_BOX[0], LAT_BOX[1], LON_BOX[0], LON_BOX[1]))

    def _sum(self, name: str, good: Dict[str, str], total: str, parts: Tuple[str, ...], check: str) -> None:
        if good.get(total, "") == "" or any(p not in good for p in parts):
            return
        present = [p for p in parts if good[p] != ""]
        if not present:
            return
        computed = sum((Decimal(good[p]) for p in present), Decimal(0))
        stated = good[total]
        if check == "job-valuation-sum":
            self.job_both += 1
        else:
            self.remodel_both += 1
        if abs(Decimal(stated) - computed) > CENT:
            if check == "job-valuation-sum":
                self.job_differs += 1
                if computed == 0:
                    self.job_zero += 1
            else:
                self.remodel_differs += 1
            self.report.add(name, check, "warning", "%s is %s but %s = %s"
                            % (total, stated, " + ".join(present), format(computed, "f")))

    def _remember_parent(self, name: str, good: Dict[str, str]) -> None:
        if not self.parents:
            return
        kind = good.get("permittype")
        project = good.get("project_id", "")
        if kind == "BP" and project != "":
            self.bp_projects.add(project)
        master = good.get("masterpermitnum", "")
        if kind in TRADE_TYPES and master != "":
            self.masters.append((name, master))

    def finish(self) -> None:
        r = self.report
        r.add("-", "layout", "info", "%d rows; applieddate empty on %d, expiresdate on %d, completed_date on %d"
              % (self.rows, self.empty["applieddate"], self.empty["expiresdate"], self.empty["completed_date"]))
        if self.as_of is None:
            r.add("-", "last-30-days", "info", "issued_in_last_30_days not tested (no --as-of)")
        r.add("-", "dates", "info",
              "applied-after-issue %d (%d by more than %d days), expires-before-issue %d, "
              "completed-before-issue %d (%d by more than %d days)"
              % (self.applied_late, self.applied_late_long, APPLIED_LATE_DAYS, self.expires_early,
                 self.completed_early, self.completed_early_long, COMPLETED_EARLY_DAYS))
        r.add("-", "job-valuation-sum", "info",
              "%d of %d rows with a job value and a trade value differ; %d of them have trade values summing to 0"
              % (self.job_differs, self.job_both, self.job_zero))
        r.add("-", "remodel-sum", "info", "%d of %d rows with a remodel total and a remodel trade value differ"
              % (self.remodel_differs, self.remodel_both))
        r.add("-", "coordinates", "info", "%d rows have no latitude and no longitude" % self.no_coordinates)
        if not self.parents:
            r.add("-", "parents", "info", "parent permits not tested (--no-parents)")
            return
        missing = not_bp = 0
        projects = self.seen["project_id"]
        for name, master in self.masters:
            if master not in projects:
                missing += 1
                r.add(name, "master-missing", "warning", "masterpermitnum is not a project_id in the file")
            elif master not in self.bp_projects:
                not_bp += 1
                r.add(name, "master-not-bp", "warning", "masterpermitnum names a permit that is not a BP")
        r.add("-", "parents", "info", "%d trade permits name a parent: %d missing, %d not a BP"
              % (len(self.masters), missing, not_bp))


def _layout_problem(f: str, v: Optional[str]) -> str:
    if v is None:
        return "%s is not a text value" % f
    if v == "":
        return "%s is empty" % f if f in REQUIRED else ""
    if f == "permit_number":
        return "" if PERMIT_NUMBER_RE.fullmatch(v) else "permit_number is not 2 to 12 digits, a hyphen, 6 digits, a space and 2 capital letters"
    if f == "permittype":
        return "" if v in PERMIT_TYPES else "permittype is not one of " + ", ".join(PERMIT_TYPES)
    if f in ("permit_class_mapped", "day_issued", "issued_in_last_30_days"):
        return "" if LABEL_RE.fullmatch(v) else "%s is not 1 to 20 letters" % f
    if f in DATES:
        if DATE_RE.fullmatch(v) and _date(v) is not None:
            return ""
        return "%s is not a date of the form YYYY-MM-DDT00:00:00.000" % f
    if f in DECIMALS:
        return "" if DECIMAL_RE.fullmatch(v) else "%s is not a decimal" % f
    return ""


def _date(v: str) -> Optional[datetime.date]:
    try:
        return datetime.date(int(v[0:4]), int(v[5:7]), int(v[8:10]))
    except ValueError:
        return None


def _day(v: str) -> int:
    d = _date(v)
    assert d is not None
    return d.toordinal()
