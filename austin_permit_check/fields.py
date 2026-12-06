"""The 43 fields the checker reads, their kinds, and the patterns they must match."""
import re
from decimal import Decimal
from typing import Tuple

FIELDS: Tuple[str, ...] = (
    "permittype", "permit_type_desc", "permit_number", "permit_class_mapped",
    "permit_class", "work_class", "applieddate", "issue_date", "day_issued",
    "calendar_year_issued", "fiscal_year_issued", "issued_in_last_30_days",
    "status_current", "statusdate", "expiresdate", "completed_date",
    "total_existing_bldg_sqft", "remodel_repair_sqft", "total_new_add_sqft",
    "total_valuation_remodel", "total_job_valuation", "number_of_floors", "housing_units",
    "building_valuation", "building_valuation_remodel",
    "electrical_valuation", "electrical_valuation_remodel",
    "mechanical_valuation", "mechanical_valuation_remodel",
    "plumbing_valuation", "plumbing_valuation_remodel",
    "medgas_valuation", "medgas_valuation_remodel",
    "council_district", "jurisdiction", "project_id", "masterpermitnum",
    "latitude", "longitude", "original_zip", "total_lot_sq_ft",
    "original_state", "original_city",
)

# Text fields: required in a CSV header. Only permit_number, permittype,
# permit_class_mapped, day_issued and issued_in_last_30_days are printed, and
# only after they matched their pattern below.
TEXTS: Tuple[str, ...] = (
    "permittype", "permit_type_desc", "permit_number", "permit_class_mapped", "permit_class",
    "work_class", "day_issued", "issued_in_last_30_days", "status_current", "jurisdiction",
    "original_state", "original_city",
)
DATES: Tuple[str, ...] = ("applieddate", "issue_date", "statusdate", "expiresdate", "completed_date")
# Every field that is not a text or a date holds a decimal or is empty.
DECIMALS: Tuple[str, ...] = tuple(f for f in FIELDS if f not in TEXTS + DATES)
# These may never be empty.
REQUIRED: Tuple[str, ...] = (
    "permittype", "permit_type_desc", "permit_number", "permit_class_mapped", "issue_date",
    "day_issued", "calendar_year_issued", "fiscal_year_issued", "issued_in_last_30_days",
    "project_id",
)

TRADES: Tuple[str, ...] = (
    "building_valuation", "electrical_valuation", "mechanical_valuation",
    "plumbing_valuation", "medgas_valuation",
)
REMODEL_TRADES: Tuple[str, ...] = tuple(f + "_remodel" for f in TRADES)
SQFT: Tuple[str, ...] = ("total_existing_bldg_sqft", "remodel_repair_sqft", "total_new_add_sqft")

PERMIT_TYPES: Tuple[str, ...] = ("BP", "DS", "EP", "MP", "PP")
TRADE_TYPES: Tuple[str, ...] = ("EP", "MP", "PP")
WEEKDAYS: Tuple[str, ...] = ("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY")

# Printable text: a permit number, a class label, a weekday word.
# Measured shapes: 9999-999999 AA (all but 6 rows), 99-999999 AA (4), 999999999999-999999 AA (2).
PERMIT_NUMBER_RE = re.compile(r"[0-9]{2,12}-[0-9]{6} [A-Z]{2}")
LABEL_RE = re.compile(r"[A-Za-z]{1,20}")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T00:00:00\.000")
DECIMAL_RE = re.compile(r"-?[0-9]{1,12}(\.[0-9]{1,20})?")

SLOW_DAYS = 3650
APPLIED_LATE_DAYS = 365
COMPLETED_EARLY_DAYS = 30
LAST_DAYS = 30
FLOORS_MAX = 120
UNITS_MAX = 50000
CENT = Decimal("0.005")
LAT_BOX = (Decimal("29.8"), Decimal("30.9"))
LON_BOX = (Decimal("-98.3"), Decimal("-97.2"))
