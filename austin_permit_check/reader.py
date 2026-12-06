"""Read rows from a Socrata CSV or JSON file as dicts of the 43 fields."""
import csv
import json
import re
from decimal import Decimal, DecimalException
from typing import IO, Dict, Iterator, List, Optional, Tuple

from .fields import FIELDS

# A row is (row number, values). values is None when the row has the wrong
# number of CSV fields; a value is None when a JSON value is not text.
Row = Tuple[int, Optional[Dict[str, Optional[str]]], str]

CSV_FIELD_LIMIT = 16 * 1024 * 1024
MAX_JSON_DEPTH = 100
_JSON_TOKEN_RE = re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*(?:"|\\?$)|[\[\]{}]', re.DOTALL)


def _check_json_depth(text: str, limit: int = MAX_JSON_DEPTH) -> None:
    """Reject excessively nested JSON deterministically across Python versions."""
    depth = 0
    for match in _JSON_TOKEN_RE.finditer(text):
        token = match.group(0)
        if token in ("[", "{"):
            depth += 1
            if depth > limit:
                raise InputError("the file is not valid JSON")
        elif token in ("]", "}"):
            if depth > 0:
                depth -= 1


class InputError(Exception):
    """The file cannot be read as a permit table. str() is the reason."""


def _lines(handle: IO[str]) -> Iterator[str]:
    try:
        for line in handle:
            if "\x00" in line:
                raise InputError("the file contains a NUL character")
            yield line
    except UnicodeDecodeError:
        raise InputError("the file is not UTF-8 text")


def read_csv(handle: IO[str]) -> Iterator[Row]:
    """Yield (row number, values or None, problem) for each CSV data row. Blank lines are skipped."""
    csv.field_size_limit(CSV_FIELD_LIMIT)
    reader = csv.reader(_lines(handle), strict=True)
    try:
        header = next(reader, None)
        if header is None:
            raise InputError("the file is empty")
        missing = [f for f in FIELDS if f not in header]
        if missing:
            raise InputError("the header lacks " + ", ".join(missing))
        for f in FIELDS:
            if header.count(f) > 1:
                raise InputError("the header repeats " + f)
        where = [header.index(f) for f in FIELDS]
        number = 0
        for cells in reader:
            if not cells:
                continue
            number += 1
            if len(cells) != len(header):
                yield number, None, "row has %d fields but the header has %d" % (len(cells), len(header))
                continue
            yield number, {f: cells[i] for f, i in zip(FIELDS, where)}, ""
    except csv.Error:
        raise InputError("CSV parse error on line %d" % reader.line_num)


def read_json(handle: IO[str]) -> Iterator[Row]:
    """Yield (row number, values, "") for each object in a JSON array."""
    text = _read_all(handle)
    _check_json_depth(text)
    try:
        data = json.loads(text, parse_int=Decimal, parse_float=Decimal)
    except DecimalException:
        raise InputError("a JSON number is outside the supported range")
    except (ValueError, RecursionError):
        raise InputError("the file is not valid JSON")
    if not isinstance(data, list):
        raise InputError("the top level is not a list")
    for i, item in enumerate(data):
        if not isinstance(item, dict):
            raise InputError("item %d is not an object" % (i + 1))
    for i, item in enumerate(data):
        values: Dict[str, Optional[str]] = {}
        for f in FIELDS:
            v = item.get(f)
            if v is None:
                values[f] = ""
            elif isinstance(v, str):
                values[f] = v
            else:
                values[f] = None
        yield i + 1, values, ""


def _read_all(handle: IO[str]) -> str:
    parts: List[str] = list(_lines(handle))
    return "".join(parts)
