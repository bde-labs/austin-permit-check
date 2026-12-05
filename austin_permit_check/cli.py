"""Command line: parse arguments, read the file, run the checks, print."""
import datetime
import io
import json
import re
import sys
from typing import IO, Callable, Iterator, List, NamedTuple, Optional, Union

from .model import Report
from .reader import InputError, Row, read_csv, read_json
from .rows import Checker

USAGE = "usage: python3 -B -m austin_permit_check [--json] [--as-of YYYY-MM-DD] [--no-parents] FILE.csv|FILE.json"
FOOTER = ("not checked: street, description, legal description, contractor and applicant columns, "
          "permit statuses, fee schedules, whether any permit or project is sound")
AS_OF_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class Args(NamedTuple):
    as_json: bool
    as_of: Optional[datetime.date]
    parents: bool
    path: str


def show(text: str) -> str:
    return text.encode("utf-8", "backslashreplace").decode("utf-8")


def parse_args(argv: List[str]) -> Union[str, Args]:
    as_json = False
    parents = True
    as_of: Optional[datetime.date] = None
    seen_as_of = False
    files: List[str] = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        i += 1
        if arg == "--json":
            if as_json:
                return "--json given twice"
            as_json = True
        elif arg == "--no-parents":
            if not parents:
                return "--no-parents given twice"
            parents = False
        elif arg == "--as-of":
            if seen_as_of:
                return "--as-of given twice"
            seen_as_of = True
            if i >= len(argv):
                return "--as-of needs a date YYYY-MM-DD"
            as_of = _parse_date(argv[i])
            i += 1
            if as_of is None:
                return "--as-of needs a date YYYY-MM-DD"
        elif arg.startswith("-"):
            return 'unexpected option "%s"' % show(arg)
        else:
            files.append(arg)
    if len(files) != 1:
        return "exactly one FILE is required"
    if not files[0].lower().endswith((".csv", ".json")):
        return "FILE must end in .csv or .json"
    return Args(as_json, as_of, parents, files[0])


def _parse_date(text: str) -> Optional[datetime.date]:
    if not AS_OF_RE.fullmatch(text):
        return None
    try:
        return datetime.date(int(text[0:4]), int(text[5:7]), int(text[8:10]))
    except ValueError:
        return None


def open_binary(path: str) -> IO[bytes]:
    try:
        return open(path, "rb")
    except OSError:
        raise InputError("cannot read the file")


def run(args: Args, opener: Callable[[str], IO[bytes]]) -> Report:
    report = Report()
    checker = Checker(report, args.as_of, args.parents)
    with io.TextIOWrapper(opener(args.path), encoding="utf-8-sig", newline="") as handle:
        rows: Iterator[Row] = read_json(handle) if args.path.lower().endswith(".json") else read_csv(handle)
        try:
            for number, values, problem in rows:
                checker.check_row(number, values, problem)
        except OSError:
            raise InputError("cannot read the file")
    checker.finish()
    return report


def main(argv: List[str], stdout: IO[str], stderr: IO[str],
         opener: Callable[[str], IO[bytes]] = open_binary) -> int:
    parsed = parse_args(argv)
    if isinstance(parsed, str):
        stderr.write("error: %s\n%s\n" % (parsed, USAGE))
        return 2
    name = show(parsed.path)
    try:
        report = run(parsed, opener)
    except InputError as exc:
        line = "%s: input error: %s" % (name, exc)
        stderr.write(line + "\n")
        if parsed.as_json:
            _dump(stdout, name, line, Report())
        return 2
    if parsed.as_json:
        _dump(stdout, name, None, report)
    else:
        for f in report.findings:
            stdout.write("%s %s %s %s: %s\n" % (name, f.permit, f.check_id, f.severity, f.message))
        stdout.write("result errors=%d warnings=%d infos=%d\n"
                     % (report.count("error"), report.count("warning"), report.count("info")))
        stdout.write("counts %s\n" % " ".join("%s=%d" % kv for kv in report.counts().items()))
        stdout.write(FOOTER + "\n")
    return 1 if report.count("error") else 0


def main_cli() -> int:
    return main(sys.argv[1:], sys.stdout, sys.stderr)


def _dump(stdout: IO[str], name: str, input_error: Union[str, None], report: Report) -> None:
    obj = {
        "file": name,
        "input_error": input_error,
        "findings": [{"permit": f.permit, "check": f.check_id, "severity": f.severity, "message": f.message}
                     for f in report.findings],
        "errors": report.count("error"),
        "warnings": report.count("warning"),
        "infos": report.count("info"),
        "counts": report.counts(),
        "not_checked": FOOTER,
    }
    json.dump(obj, stdout, indent=2, sort_keys=True)
    stdout.write("\n")
