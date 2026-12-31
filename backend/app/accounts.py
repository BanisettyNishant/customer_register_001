"""The customer accounts: their columns, the checks on a file, and the load of a file as a version of a month.

A month is stored under its last day. All the work with files, checks and versions is core's; this file says what an
account is, what makes a file wrong, and in which order core's steps run.
"""

import dataclasses
import datetime
import itertools
import logging

from sqlalchemy import insert, select
from wekalp_core.audit import record
from wekalp_core.check_file import check_file
from wekalp_core.common import Column, CoreError
from wekalp_core.compare_versions import compare_versions
from wekalp_core.data_access import grant_data
from wekalp_core.data_quality import list_rules, run_rules, save_rule
from wekalp_core.definition_versions import definition_on, save_definition
from wekalp_core.encryption import decrypt_columns, encrypt_columns
from wekalp_core.files import delete_file
from wekalp_core.jobs import ENDED, job_progress, list_jobs, sweep_jobs
from wekalp_core.match_lists import match_lists
from wekalp_core.read_file import read_file
from wekalp_core.read_stored_data import Filter, read_batches, read_stored_data
from wekalp_core.shape import shape
from wekalp_core.stored_files import file_history, list_versions, live_files, remove_version
from wekalp_core.users import ADMIN_ROLE
from wekalp_core.write_versioned import restore_version, write_versioned

from . import settings
from .tables import deletions, loads

log = logging.getLogger(__name__)

TABLE = "accounts"            # the name in DATA of access.py
ITEM = ("source", TABLE)      # how core knows the stored data, its rules and its definition
FOLDER = "sources/accounts"
KEY = "Account number"
JOB = "account_load"  # the kind of a load on core's list of background work; its details hold the path of the sent file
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
FOUND = "Found in the version"  # beside each row of a late file: whether the version has the account already
PERSONAL = {"Mobile": "mobile"}
STEPS = ["Reading the file", "Checking the columns", "Checking every row", "Storing the version"]

# The warnings, each with the stored rows behind it. The rules look at the file, these filters at the stored rows: keep them the same.
DORMANT_LIMIT = 1_000_000
MAY_BE_EMPTY = ["Customer name", "Branch code", "Opened on", "Balance"]  # an empty one is accepted, with a warning
WARNED = {"Dormant with a balance above 10,00,000": [Filter("Status", "=", "Dormant"), Filter("Balance", ">", DORMANT_LIMIT)]}
WARNED |= {f"{name} is empty": [Filter(name, "is_empty", None)] for name in MAY_BE_EMPTY}

def exact_date(pattern: str, form: str) -> str:
    """The opening date when it is written in full as ``pattern``, else nothing: the engine alone also takes 5-1-2020 and 05-01-20."""
    return f"case when regexp_full_match(\"Opened on\", '{pattern}') then cast(try_strptime(\"Opened on\", '{form}') as date) end"


WRITTEN_DATE = exact_date("[0-9]{2}-[0-9]{2}-[0-9]{4}", "%d-%m-%Y")
# A date cell of Excel arrives as 2026-01-05, or as its day number when the column starts with an empty or a text cell.
CELL_DATE = (f"coalesce({WRITTEN_DATE}, {exact_date('[0-9]{4}-[0-9]{2}-[0-9]{2}', '%Y-%m-%d')}, "
             "date '1899-12-30' + try_cast(\"Opened on\" as integer))")
MONEY = 'try_cast("Balance" as decimal(17,2))'


def rules(opened: str) -> list[dict]:
    """The checks on a file, with the reason the user reads. ``opened``: how the opening date is read in this type of file."""
    def filled(column, **more):
        return {"name": f"{column} is filled", "message": f"{column} is empty", "template": "not_empty", "params": {"column": column}, **more}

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
        *(filled(column, severity="warning") for column in MAY_BE_EMPTY),
        {"name": "Dormant with a high balance", "message": "Dormant account with a balance above 10,00,000", "severity": "warning",
         "expression": f"not coalesce(\"Status\" = 'Dormant' and {MONEY} > {DORMANT_LIMIT}, false)"},
    ]


LATE = {"name": "Account number is not in the version yet", "message": "Account number is already in the version",
        "expression": f"coalesce(\"{FOUND}\" <> 'matched', true)"}
# The stage of core's rules is the type of the file, and whether its rows are added to a version that exists.
RULES = {"csv": rules(WRITTEN_DATE), "xlsx": rules(CELL_DATE)}
RULES |= {f"{stage}_late": [*checks, LATE] for stage, checks in RULES.items()}


def starting_data(db) -> None:
    """The columns, the checks and who sees the accounts at the start. A second run adds nothing twice."""
    if definition_on(db, *ITEM, datetime.date.today()) is None:
        save_definition(db, *ITEM, {"columns": [{"name": one.name, "datatype": one.datatype} for one in COLUMNS]}, "2000-01-01", created_by="setup")
    for stage, checks in RULES.items():
        there = {one.name: one for one in list_rules(db, *ITEM, stage=stage)}
        for check in checks:  # no screen changes a check, so one whose condition is new in the code is brought up to date
            old = there.get(check["name"])
            if old is None or old.expression != check.get("expression"):
                save_rule(db, *ITEM, stage=stage, updated_by="setup", columns=[*AS_TEXT, Column(FOUND, "string")],
                          rule_id=old.id if old else None, is_active=old.is_active if old else True, **check)
    grant_data(db, TABLE, role=ADMIN_ROLE, masked=list(PERSONAL), granted_by="setup")
    grant_data(db, TABLE, role="data_officer", masked=list(PERSONAL), granted_by="setup")
    grant_data(db, TABLE, role="viewer", masked=list(PERSONAL), granted_by="setup")


def protect(table):
    return encrypt_columns(table, PERSONAL, settings.core_settings())


def readable(table):
    """The step before a read or a download: core masks the mobile after it, by the user's data access."""
    return decrypt_columns(table, PERSONAL, settings.core_settings())


class AccountsError(CoreError):
    """Something the user asked for that cannot be done. The message is for the user."""


class FileRefused(AccountsError):
    """The file broke a check. The message is what the user reads on the list of background work."""


def refuse(db, load: dict, reasons: list[dict], **found) -> None:
    """Keeps why the file was refused, for the screen, and ends the work as failed. Nothing of the file was stored."""
    db.execute(insert(loads).values(**load, reasons=reasons, **found))
    db.commit()
    raise FileRefused("The file was refused and nothing of it was kept. " + ". ".join(one["reason"] for one in reasons) + ".")


def latest(db, day: datetime.date) -> int | None:
    """The number of the newest version of a month that is not deleted."""
    return max((one.version for one in list_versions(db, *ITEM, day) if one.state != "removed"), default=None)


def remove_upload(path: str) -> None:
    """Removes a file a user sent from the storage. A failure stops nothing: the timer tries again."""
    try:
        delete_file(settings.core_settings(), path)
    except (CoreError, OSError):
        log.exception("An uploaded file could not be removed")


def remove_old_uploads(db) -> None:
    """The work of the timer: removes the file of every load that has ended, also of one that was cancelled or cut off."""
    sweep_jobs(db, settings.core_settings())
    for one in list_jobs(db, kind=JOB, statuses=tuple(ENDED), limit=1000):  # the newest; removing a file that is gone does nothing
        if (one.details or {}).get("path"):
            remove_upload(one.details["path"])


def load_file(db, job_id: int, path: str, *what, **more) -> dict:
    """Checks and stores a file, see ``check_and_store``. The file itself is removed in every case: it holds the mobiles in full."""
    try:
        return check_and_store(db, job_id, path, *what, **more)
    finally:
        remove_upload(path)


def check_and_store(db, job_id: int, path: str, file_name: str, day: datetime.date, user_name: str, late: bool = False) -> dict:
    """Checks a file and stores it as a new version of the month or, when it is ``late``, adds its rows to the latest version.
    A file that breaks a check is refused as a whole, and the version it was for stays as it was."""
    core = settings.core_settings()
    load = {"job_id": job_id, "data_date": day, "file_name": file_name}

    def step(done: int) -> None:
        job_progress(db, job_id, done, len(STEPS))
        db.commit()

    version = latest(db, day) if late else None
    if late and version is None:
        raise AccountsError("This month has no version to add the rows to. Load the file as a new version.")
    there = live_files(db, *ITEM, day, version=version) if late else []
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
    if late:
        stage += "_late"
        found = match_lists(table, there, [{"left": KEY, "right": KEY}], core, one_to_one=False).left
        table = found.select([f'"{one.name}"' for one in AS_TEXT] + [f'match_status as "{FOUND}"'])
    run = run_rules(table, core, db, *ITEM, day, FOLDER, stage, run_by=user_name, protect=protect, bad_rows=True)
    broken = [one for one in run.results if one.status != "passed" and one.severity == "error"]
    for one in broken:
        if one.status == "error":
            log.error("The check '%s' could not run: %s", one.name, one.detail)
    if broken:
        refuse(db, load, [{"reason": one.message if one.status == "failed" else f"The check '{one.name}' could not run", "rows": one.failed_rows}
                          for one in broken], bad_path=run.bad_path, bad_rows=run.bad_rows)

    step(3)
    read = read_file(path, core, columns=COLUMNS)
    if read.errors:  # the rules above find these with their rows; this is the net below them, so no value is ever lost silently
        refuse(db, load, [{"reason": f"{one.column} has values that cannot be read, for example {one.examples[0]}", "rows": one.count}
                          for one in read.errors])
    blank = {"Customer name", "Branch code"}  # of only spaces: the warnings count it as empty, so it is stored as empty
    stored = shape(read.table, COLUMNS).table
    stored = stored.select([f'nullif(trim("{one.name}"), \'\') as "{one.name}"' if one.name in blank else f'"{one.name}"' for one in COLUMNS])
    written = write_versioned(protect(stored), core, db, *ITEM, day, FOLDER, created_by=user_name,
                              definition_id=definition_on(db, *ITEM, day).id, append=late, version=version)
    if late and (len(live_files(db, *ITEM, day, version=version)) != len(there) + 1 or latest(db, day) != version):
        db.rollback()  # another file came in between: this one was not checked against its rows
        raise AccountsError("The version was changed while the file was being checked. Nothing was added. Load the file again.")
    warnings = sum(one.failed_rows for one in run.results if one.severity == "warning")
    db.execute(insert(loads).values(**load, version=written.version, warnings=warnings))
    job_progress(db, job_id, len(STEPS), len(STEPS))
    return {"month": day.strftime("%Y-%m"), "version": written.version, "rows": written.row_count, "warnings": warnings, "late": late,
            "left_out": report.undeclared_columns}


def versions(db, day: datetime.date | None = None) -> list[dict]:
    """The versions of one month, or of all, newest first, each with its warnings."""
    kept = db.execute(select(loads.c.data_date, loads.c.version, loads.c.file_name, loads.c.warnings)
                      .where(loads.c.version.is_not(None)).order_by(loads.c.job_id)).all()
    why = {(one.data_date, one.version): one.reason for one in db.execute(select(deletions).order_by(deletions.c.id))}  # the last one counts
    by = {(one.data_date, one.version): one.created_by for one in file_history(db, *ITEM, day) if one.action == "removed"}
    found = []
    for one in reversed(list_versions(db, *ITEM, day)):
        key, deleted = (one.data_date, one.version), one.state == "removed"
        files = [load for load in kept if (load.data_date, load.version) == key]
        found.append({"month": one.data_date.strftime("%Y-%m"), "version": one.version, "rows": one.row_count, "files": one.files,
                      "file_names": [load.file_name for load in files], "warnings": sum(load.warnings for load in files),
                      "by": one.created_by, "when": settings.utc(one.created_at), "deleted": deleted,
                      "reason": why.get(key) if deleted else None, "deleted_by": by.get(key) if deleted else None})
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


def delete(db, day: datetime.date, version: int, reason: str, user_name: str) -> None:
    """Takes a version out of use. Nothing is lost: it stays on the list and can be restored."""
    if version not in [one.version for one in list_versions(db, *ITEM, day) if one.state != "removed"]:
        raise AccountsError("There is no such version, or it is deleted already.")
    remove_version(db, *ITEM, day, version, removed_by=user_name)
    db.execute(insert(deletions).values(data_date=day, version=version, reason=reason))
    record(db, user_name, "delete_reason", *ITEM, {"data_date": day.isoformat(), "version": version, "reason": reason})


def restore(db, day: datetime.date, version: int, user_name: str) -> None:
    """Brings a deleted version back under its own number."""
    restore_version(settings.core_settings(), db, *ITEM, day, version, FOLDER, created_by=user_name)


def seen_in_full(paths: list[str], access, names=None) -> list[str]:
    """The columns this user sees in full. Core refuses to filter or sort on one that is hidden or masked, so it is asked."""
    def look(filters=None):
        read_stored_data(paths, settings.core_settings(), filters=filters, page_size=1, with_total=False, through=readable, access=access)

    def works(name):
        try:
            look([Filter(name, "is_empty", None)])
            return True
        except CoreError:
            return False
    look()  # a failure of the storage or the engine shows here and is not taken for a column the user may not see
    return [name for name in names or [one.name for one in COLUMNS] if name not in PERSONAL and works(name)]


def rows_by_account(paths: list[str], wanted: set[str], access) -> dict[str, dict]:
    """The rows of these accounts as the user may see them. A few are asked for by number, many are picked while reading."""
    few = [Filter(KEY, "in", sorted(wanted))] if len(wanted) <= 2000 else None
    return {row[KEY]: row for rows in read_batches(paths, settings.core_settings(), filters=few, through=readable, access=access)
            for row in rows if row[KEY] in wanted} if wanted else {}


def compare(before: list[str], after: list[str], access, limit: int, together: int | None = None) -> dict:
    """What changed between two versions: how many accounts, and the first ``limit`` of each kind, or ``together`` of all kinds.

    Core compares the mobile as it is stored, encrypted, so a change is found also when the last four digits stay. What
    it hands back of the mobile is not readable, so the values shown are read again, masked as this user may see them."""
    if not all(seen_in_full(paths, access, [KEY]) for paths in (before, after)):
        raise AccountsError("A comparison needs the account number, and your access does not show it in full.")
    result = compare_versions(before, after, settings.core_settings(), keys=[KEY], example_limit=limit, access=access)
    added, removed = [row[KEY] for row in result.added], [row[KEY] for row in result.removed]
    changed = {one["key"][KEY]: list(one["changes"]) for one in result.changed}
    if together:
        added = added[:together]
        removed = removed[:together - len(added)]
        changed = dict(itertools.islice(changed.items(), together - len(added) - len(removed)))
    result = dataclasses.replace(result, added=[], removed=[], changed=[])  # not needed any more, and large for a large comparison
    old = rows_by_account(before, {*removed, *changed}, access)
    new = rows_by_account(after, {*added, *changed}, access)
    return {"counts": {"added": result.added_count, "removed": result.removed_count, "changed": result.changed_count, "unchanged": result.unchanged_count},
            "columns": [one.name for one in COLUMNS if one.name in result.compared_columns],
            "added": [new[key] for key in added], "removed": [old[key] for key in removed],
            "changed": [{"old": old[key], "new": new[key], "columns": columns} for key, columns in changed.items()]}


def comparison_rows(found: dict) -> tuple[list[dict], list[str]]:
    """A comparison as the rows and the columns of one sheet: every value of before beside the one of after."""
    values = [name for name in found["columns"] if name != KEY]

    def line(kind, old, new, changed=()):
        sides = {f"{name} {side}": row.get(name) for name in values for side, row in (("before", old), ("after", new))}
        return {"Change": kind, KEY: (new or old)[KEY], "What changed": ", ".join(changed), **sides}
    rows = []
    for kind in ("added", "removed", "changed"):
        kept = found.pop(kind)[::-1]
        while kept:  # one at a time, so a large comparison is not in memory twice
            one = kept.pop()
            rows.append(line("Added", {}, one) if kind == "added" else line("Removed", one, {}) if kind == "removed"
                        else line("Changed", one["old"], one["new"], one["columns"]))
    return rows, ["Change", KEY, "What changed", *(f"{name} {side}" for name in values for side in ("before", "after"))]


def whole_mobile(db, paths: list[str], account: str, access, user_name: str, where: dict) -> str:
    """The full mobile of one account, for a user who sees this row. The look is written to the audit trail."""
    if not (rows_by_account(paths, {account}, access).get(account) or {}).get("Mobile"):
        raise AccountsError("There is no mobile to show for this account.")
    mobile = rows_by_account(paths, {account}, None)[account]["Mobile"]
    record(db, user_name, "show_mobile", "account", account, where)
    return mobile
