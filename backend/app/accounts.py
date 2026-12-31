"""The customer accounts: their columns, the checks on a file, and the load of a file as a version of a month.

A month is stored under its last day. All the work with files, checks and versions is core's; this file says what an
account is, what makes a file wrong, and in which order core's steps run.
"""

import calendar
import datetime
import logging

from sqlalchemy import insert, select
from wekalp_core.check_file import check_file
from wekalp_core.common import Column, CoreError
from wekalp_core.data_access import grant_data
from wekalp_core.data_quality import list_rules, run_rules, save_rule
from wekalp_core.definition_versions import definition_on, save_definition
from wekalp_core.encryption import decrypt_columns, encrypt_columns
from wekalp_core.jobs import job_progress
from wekalp_core.read_file import read_file
from wekalp_core.read_stored_data import Filter
from wekalp_core.shape import shape
from wekalp_core.stored_files import list_versions
from wekalp_core.users import ADMIN_ROLE
from wekalp_core.write_versioned import write_versioned

from . import settings
from .tables import loads

log = logging.getLogger(__name__)

TABLE = "accounts"            # the name in DATA of access.py
ITEM = ("source", TABLE)      # how core knows the stored data, its rules and its definition
FOLDER = "sources/accounts"
COLUMNS = [
    Column("Account number", "string", key=True),
    Column("Customer name", "string"),
    Column("Branch code", "string"),
    Column("Account type", "string"),
    Column("Opened on", "date(DD-MM-YYYY)"),
    Column("Balance", "decimal(17,2)"),
    Column("Mobile", "string"),
    Column("Status", "string"),
]
AS_TEXT = [Column(one.name, "string") for one in COLUMNS]  # the rules read a file as it was written, so a bad value can be shown
PERSONAL = {"Mobile": "mobile"}
STEPS = ["Reading the file", "Checking the columns", "Checking every row", "Storing the version"]

# The warning on a dormant account. The rule looks at the file, WARNED at the stored rows: keep them the same.
DORMANT_LIMIT = 1_000_000
WARNED = [Filter("Status", "=", "Dormant"), Filter("Balance", ">", DORMANT_LIMIT)]

WRITTEN_DATE = "cast(try_strptime(\"Opened on\", '%d-%m-%Y') as date)"
# A date cell of Excel arrives as 2026-01-05, or as its day number when the column starts with an empty or a text cell.
CELL_DATE = (f"coalesce({WRITTEN_DATE}, cast(try_strptime(\"Opened on\", '%Y-%m-%d') as date), "
             "date '1899-12-30' + try_cast(\"Opened on\" as integer))")
MONEY = 'try_cast("Balance" as decimal(17,2))'


def rules(opened: str) -> list[dict]:
    """The checks on a file, with the reason the user reads. ``opened``: how the opening date is read in this type of file."""
    def filled(column):
        return {"name": f"{column} is filled", "message": f"{column} is empty", "template": "not_empty", "params": {"column": column}}

    def listed(column, name):
        return {"name": f"{column} is on its list", "message": f"{column} is not on the list of allowed values",
                "template": "in_reference_list", "params": {"column": column, "list": name}}

    def ten_digits(column):
        return {"name": f"{column} is 10 digits", "message": f"{column} is empty or not 10 digits",
                "expression": f"regexp_full_match(coalesce(\"{column}\", ''), '[0-9]{{10}}')"}

    return [
        ten_digits("Account number"),
        {"name": "Account number appears once", "message": "Account number appears more than once",
         "template": "unique", "params": {"columns": ["Account number"]}},
        filled("Account type"), listed("Account type", "account_type"),
        filled("Status"), listed("Status", "account_status"),
        {"name": "Opened on is a date", "message": "Opened on is not a date written as dd-mm-yyyy",
         "expression": f'"Opened on" is null or {opened} is not null'},
        {"name": "Opened on is not in the future", "message": "Opened on is in the future",
         "expression": f"coalesce({opened} <= current_date, true)"},
        {"name": "Balance is an amount", "message": "Balance is not an amount with at most two decimals",
         "expression": f'"Balance" is null or coalesce({MONEY} = try_cast("Balance" as decimal(38,10)), false)'},
        {"name": "Balance is not negative", "message": "Balance is negative", "expression": f"coalesce({MONEY} >= 0, true)"},
        ten_digits("Mobile"),
        {"name": "Dormant with a high balance", "message": "Dormant account with a balance above 10,00,000", "severity": "warning",
         "expression": f"not coalesce(\"Status\" = 'Dormant' and {MONEY} > {DORMANT_LIMIT}, false)"},
    ]


RULES = {"csv": rules(WRITTEN_DATE), "xlsx": rules(CELL_DATE)}  # the stage of core's rules is the type of the file


def starting_data(db) -> None:
    """The columns, the checks and who sees the accounts at the start. A second run adds nothing twice."""
    if definition_on(db, *ITEM, datetime.date.today()) is None:
        save_definition(db, *ITEM, {"columns": [{"name": one.name, "datatype": one.datatype} for one in COLUMNS]}, "2000-01-01", created_by="setup")
    for stage, checks in RULES.items():
        there = {one.name for one in list_rules(db, *ITEM, stage=stage)}
        for check in checks:
            if check["name"] not in there:
                save_rule(db, *ITEM, stage=stage, updated_by="setup", columns=AS_TEXT, **check)
    grant_data(db, TABLE, role=ADMIN_ROLE, masked=list(PERSONAL), granted_by="setup")
    grant_data(db, TABLE, role="data_officer", masked=list(PERSONAL), granted_by="setup")
    grant_data(db, TABLE, role="viewer", masked=list(PERSONAL), granted_by="setup")


def last_day(month: str) -> datetime.date:
    """"2026-12" -> 31 December 2026, the date the month is stored under."""
    year, number = int(month[:4]), int(month[5:])
    return datetime.date(year, number, calendar.monthrange(year, number)[1])


def protect(table):
    return encrypt_columns(table, PERSONAL, settings.core_settings())


def readable(table):
    """The step before a read or a download: core masks the mobile after it, by the user's data access."""
    return decrypt_columns(table, PERSONAL, settings.core_settings())


class FileRefused(CoreError):
    """The file broke a check. The message is what the user reads on the list of background work."""


def refuse(db, load: dict, reasons: list[dict], **found) -> None:
    """Keeps why the file was refused, for the screen, and ends the work as failed. Nothing of the file was stored."""
    db.execute(insert(loads).values(**load, reasons=reasons, **found))
    db.commit()
    raise FileRefused("The file was refused and nothing of it was kept. " + ". ".join(one["reason"] for one in reasons) + ".")


def load_file(db, job_id: int, path: str, file_name: str, day: datetime.date, user_name: str) -> dict:
    """Checks a file and stores it as a new version of the month. A file that breaks a check is refused as a whole."""
    core = settings.core_settings()
    load = {"job_id": job_id, "data_date": day, "file_name": file_name}

    def step(done: int) -> None:
        job_progress(db, job_id, done, len(STEPS))
        db.commit()

    step(0)
    report = check_file(path, core, COLUMNS)
    step(1)
    if report.missing_columns:
        refuse(db, load, [{"reason": f"The column {name} is missing", "rows": None} for name in report.missing_columns])
    table = shape(read_file(path, core, mode="text").table, AS_TEXT).table
    row_count = table.row_count()
    if not row_count:
        refuse(db, load, [{"reason": "The file has no rows", "rows": None}])

    step(2)
    stage = "xlsx" if path.lower().endswith(".xlsx") else "csv"
    run = run_rules(table, core, db, *ITEM, day, FOLDER, stage, run_by=user_name, protect=protect, bad_rows=True)
    broken = [one for one in run.results if one.status != "passed" and one.severity == "error"]
    for one in broken:
        if one.status == "error":
            log.error("The check '%s' could not run: %s", one.name, one.detail)
    if broken:
        refuse(db, load, [{"reason": one.message if one.status == "failed" else f"The check '{one.name}' could not run", "rows": one.failed_rows}
                          for one in broken], row_count=row_count, bad_path=run.bad_path, bad_rows=run.bad_rows)

    step(3)
    read = read_file(path, core, columns=COLUMNS)
    if read.errors:  # the rules above find these with their rows; this is the net below them, so no value is ever lost silently
        refuse(db, load, [{"reason": f"{one.column} has values that cannot be read, for example {one.examples[0]}", "rows": one.count}
                          for one in read.errors], row_count=row_count)
    written = write_versioned(protect(shape(read.table, COLUMNS).table), core, db, *ITEM, day, FOLDER, created_by=user_name,
                              definition_id=definition_on(db, *ITEM, day).id)
    warnings = sum(one.failed_rows for one in run.results if one.severity == "warning")
    db.execute(insert(loads).values(**load, version=written.version, row_count=written.row_count, warnings=warnings))
    job_progress(db, job_id, len(STEPS), len(STEPS))
    return {"month": day.strftime("%Y-%m"), "version": written.version, "rows": written.row_count, "warnings": warnings,
            "left_out": report.undeclared_columns}


def versions(db, day: datetime.date | None = None) -> list[dict]:
    """The versions of one month, or of all, newest first, each with its warnings."""
    kept = db.execute(select(loads.c.data_date, loads.c.version, loads.c.file_name, loads.c.warnings)
                      .where(loads.c.version.is_not(None)).order_by(loads.c.job_id)).all()
    found = []
    for one in reversed(list_versions(db, *ITEM, day)):
        files = [load for load in kept if (load.data_date, load.version) == (one.data_date, one.version)]
        found.append({"month": one.data_date.strftime("%Y-%m"), "version": one.version, "rows": one.row_count, "files": one.files,
                      "file_names": [load.file_name for load in files], "warnings": sum(load.warnings for load in files),
                      "by": one.created_by, "when": settings.utc(one.created_at), "deleted": one.state == "removed"})
    return sorted(found, key=lambda one: (one["month"], one["version"]), reverse=True)


def months(db) -> list[dict]:
    """Every month with its latest version that is not deleted, newest month first."""
    found = {}
    for one in versions(db):
        month = found.setdefault(one["month"], {"month": one["month"], "versions": 0, "latest": None})
        month["versions"] += 1
        if month["latest"] is None and not one["deleted"]:
            month["latest"] = one
    return list(found.values())
