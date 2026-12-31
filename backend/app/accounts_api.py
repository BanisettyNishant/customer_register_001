"""The Customer accounts screen: load a file, the months and versions, the rows of a version, compare and download."""

import datetime
import pathlib

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from wekalp_core.common import CoreError
from wekalp_core.data_dates import date_for
from wekalp_core.download import download, download_rows
from wekalp_core.jobs import get_job, list_jobs, sweep_jobs
from wekalp_core.read_stored_data import Filter, read_stored_data
from wekalp_core.reference_lists import list_values
from wekalp_core.stored_files import live_files
from wekalp_core.totals import totals
from wekalp_core.users import User

from . import accounts, settings
from .access import allowed, data_access
from .jobs import background
from .send import receive, tracked
from .tables import loads

api = APIRouter(prefix="/api/accounts")
may_look = Depends(allowed("accounts"))
JOB = accounts.JOB
KINDS = {JOB: accounts.STEPS, "account_download": ["Making the file"]}  # the background work of this screen, and its steps
SHOWN = 500  # accounts of each kind a comparison shows; the download has more
IN_A_FILE = 300_000  # accounts a downloaded comparison holds: core takes its rows from memory. A cut is told on the list of work


class Reason(BaseModel):
    reason: str


class Account(BaseModel):
    account: str


def day_of(month: str) -> datetime.date:
    """"2026-12" -> 31 December 2026, the date the month is stored under."""
    try:
        first = datetime.datetime.strptime(month, "%Y-%m").date()
    except ValueError:
        raise HTTPException(400, "Choose a month.")
    return date_for({"unit": "month_end", "count": 0}, first)


def stored_version(db, month: str, version: int, in_use: bool = False) -> tuple[dict, list[str]]:
    """What is known of a version, and its files. ``in_use``: a deleted one is refused."""
    day = day_of(month)
    one = next((one for one in accounts.versions(db, day) if one["version"] == version), None)
    if one is None:
        raise HTTPException(404, "There is no such version.")
    if in_use and one["deleted"]:
        raise HTTPException(400, f"Version {version} of {day:%B %Y} is deleted. Restore it first.")
    return one, live_files(db, *accounts.ITEM, day, version=version)


@api.get("/months")
def months(user: User = may_look):
    with Session(settings.engine()) as db:
        return {"months": accounts.months(db)}


@api.get("/months/{month}")
def month_versions(month: str, user: User = may_look):
    with Session(settings.engine()) as db:
        return {"versions": accounts.versions(db, day_of(month))}


@api.post("/load")
def load(tasks: BackgroundTasks, file: UploadFile, month: str = Form(), late: bool = Form(False),
         user: User = Depends(allowed("accounts", "load"))):
    """Takes the file in and goes on behind: the answer comes at once, the state is on the list of today's work.
    ``late``: its rows are added to the latest version of the month, for a branch that sent late."""
    day = day_of(month)
    with Session(settings.engine()) as db:
        if late and accounts.latest(db, day) is None:
            raise HTTPException(400, f"{day:%B %Y} has no version to add rows to. Load the file as a new version.")
    path = receive(file, ("csv", "xlsx"))
    name = pathlib.PurePath(file.filename).name
    return background(tasks, user, JOB, f"{'Add' if late else 'Load'} {name} {'to' if late else 'for'} {day:%B %Y}",
                      lambda db, job_id: accounts.load_file(db, job_id, path, name, day, user.user_name, late), *accounts.ITEM, details={"path": path})


@api.get("/work")
def work_of_today(user: User = may_look):
    """The user's own loads and downloads of today, newest first: how far each one is, and why a file was refused."""
    with Session(settings.engine()) as db:
        sweep_jobs(db, settings.core_settings())
        db.commit()
        jobs = [one for one in list_jobs(db, user.user_name, limit=200)
                if one.kind in KINDS and datetime.datetime.fromisoformat(settings.utc(one.created_at)).astimezone().date() == datetime.date.today()]
        kept = {one.job_id: one for one in db.execute(select(loads).where(loads.c.job_id.in_([one.id for one in jobs])))}
        return {"work": [{"id": one.id, "kind": one.kind, "title": one.title, "status": one.status, "message": one.message, "result": one.result,
                          "when": settings.utc(one.created_at), "done": one.done or 0, "total": one.total or len(KINDS[one.kind]),
                          "step": KINDS[one.kind][min(one.done or 0, len(KINDS[one.kind]) - 1)],
                          "reasons": kept[one.id].reasons if one.id in kept else None,
                          "bad_rows": kept[one.id].bad_rows if one.id in kept else None} for one in jobs]}


@api.post("/work/{job_id}/failing-rows")
def failing_rows(job_id: int, user: User = may_look):
    """The rows of a refused file that failed, with the reason beside each, as Excel."""
    with Session(settings.engine()) as db:
        try:
            job = get_job(db, job_id)
            mine = (job.user_name, job.kind) == (user.user_name, JOB)
        except CoreError:  # there is no such work
            mine = False
        found = db.execute(select(loads).where(loads.c.job_id == job_id)).first() if mine else None
    if not found or not found.bad_path:
        raise HTTPException(404, "There are no failing rows for this file.")
    names = {"wekalp_row": '"wekalp_row" + 1 as "Row in the file"', "wekalp_faults": '"wekalp_faults" as "Reason"'}  # row 1 is the header

    def with_reason(table):
        table = accounts.readable(table)
        return table.select([names.get(one, '"' + one.replace('"', '""') + '"') for one in table.columns])
    access = data_access(user, accounts.TABLE)
    return tracked(user, f"Failing rows of {found.file_name}", lambda db: download(
        found.bad_path, settings.core_settings(), file_format="xlsx", through=with_reason, access=access,
        file_name=f"Failing rows of {pathlib.PurePath(found.file_name).stem}.xlsx", db=db, downloaded_by=user.user_name,
        item_type=accounts.ITEM[0], item_id=accounts.ITEM[1]))


def count(paths: list[str], access, filters=None) -> int:
    """How many rows this user may see."""
    return read_stored_data(paths, settings.core_settings(), filters=filters, page_size=1, through=accounts.readable, access=access).total_rows


@api.get("/months/{month}/versions/{version}")
def one_version(month: str, version: int, user: User = may_look):
    """A version with the values its filters offer. Its rows and warnings are counted as far as this user may see them."""
    access = data_access(user, accounts.TABLE)
    with Session(settings.engine()) as db:
        one, paths = stored_version(db, month, version)
        full = accounts.seen_in_full(paths, access)  # a search or filter is offered only on these
        branches = totals(paths, ["Branch code"], [[None, "count"]], settings.core_settings(), subtotals=False, access=access).rows if "Branch code" in full else []
        behind = {name: count(paths, access, filters) for name, filters in accounts.WARNED.items() if {one.column for one in filters} <= set(full)}
        seen = {"rows": count(paths, access), "warnings": sum(behind.values())}
        lists = {name: [value.code for value in list_values(db, name, active_only=False)] for name in ("account_type", "account_status")}
    return {**one, **seen, "warned": [{"name": name, "rows": number} for name, number in behind.items() if number], "in_full": full,
            "choices": {"branch": [row["Branch code"] for row in branches if row["Branch code"]],
                        "account_type": lists["account_type"], "status": lists["account_status"]}}


@api.get("/months/{month}/versions/{version}/rows")
def rows(month: str, version: int, page: int = 1, page_size: int = 50, search: str = "", branch: str = "", account_type: str = "",
         status: str = "", warned: str = "", user: User = may_look):
    """One page of a version. ``warned``: only the rows behind this kind of warning."""
    if warned and warned not in accounts.WARNED:
        raise HTTPException(400, "There is no such warning.")
    access = data_access(user, accounts.TABLE)
    filters = [Filter(column, sign, value.strip()) for column, sign, value in (
        ("Account number", "contains", search), ("Branch code", "=", branch), ("Account type", "=", account_type), ("Status", "=", status)) if value.strip()]
    with Session(settings.engine()) as db:
        _, paths = stored_version(db, month, version)
    # Without the account number in full, the other columns together keep the pages in one order.
    order = accounts.seen_in_full(paths, access, [accounts.KEY]) or accounts.seen_in_full(paths, access)
    try:
        found = read_stored_data(paths, settings.core_settings(), filters=filters + accounts.WARNED.get(warned, []), page=page,
                                 page_size=page_size, sort=[(name, "asc") for name in order], through=accounts.readable, decimals_as_numbers=True, access=access)
    except CoreError as error:
        raise HTTPException(400, str(error))
    kinds = {one.name: one.datatype.split("(")[0] for one in accounts.COLUMNS}
    return {"columns": [{"name": name, "kind": kinds.get(name, "string")} for name in found.columns], "rows": found.rows, "total": found.total_rows}


def changed(work):
    """Runs a change and saves it. A refusal becomes a message for the screen."""
    with Session(settings.engine()) as db:
        try:
            answer = work(db)
        except CoreError as error:
            raise HTTPException(400, str(error))
        db.commit()
        return answer


@api.post("/months/{month}/versions/{version}/delete")
def delete_version(month: str, version: int, body: Reason, user: User = Depends(allowed("accounts", "delete_version"))):
    reason = body.reason.strip()
    if not 1 <= len(reason) <= 500:
        raise HTTPException(400, "Give a reason, at most 500 characters.")
    changed(lambda db: accounts.delete(db, day_of(month), version, reason, user.user_name))
    return {"ok": True}


@api.post("/months/{month}/versions/{version}/restore")
def restore_version(month: str, version: int, user: User = Depends(allowed("accounts", "restore_version"))):
    changed(lambda db: accounts.restore(db, day_of(month), version, user.user_name))
    return {"ok": True}


@api.post("/months/{month}/versions/{version}/mobile")
def show_mobile(month: str, version: int, body: Account, user: User = Depends(allowed("accounts", "show_mobile"))):
    """The full mobile of one account. Written down with who, when and which account before it is shown."""
    access = data_access(user, accounts.TABLE)

    def work(db):
        _, paths = stored_version(db, month, version)
        return accounts.whole_mobile(db, paths, body.account, access, user.user_name, {"month": month, "version": version})
    return {"mobile": changed(work)}


def two_versions(db, before_month: str, before: int, after_month: str, after: int) -> tuple[list[str], list[str]]:
    if (before_month, before) == (after_month, after):
        raise HTTPException(400, "Choose two different versions.")
    return stored_version(db, before_month, before, in_use=True)[1], stored_version(db, after_month, after, in_use=True)[1]


@api.get("/versions")
def versions_in_use(user: User = may_look):
    """Every version that is not deleted, of all months, to choose from."""
    with Session(settings.engine()) as db:
        return {"versions": [one for one in accounts.versions(db) if not one["deleted"]]}


@api.get("/compare/{before_month}/{before}/{after_month}/{after}")
def compare(before_month: str, before: int, after_month: str, after: int, user: User = may_look):
    """What changed between two versions: the counts of all, and the first accounts of each kind."""
    access = data_access(user, accounts.TABLE)
    with Session(settings.engine()) as db:
        old, new = two_versions(db, before_month, before, after_month, after)
    try:
        found = accounts.compare(old, new, access, SHOWN)
    except CoreError as error:
        raise HTTPException(400, str(error))
    kinds = {one.name: one.datatype.split("(")[0] for one in accounts.COLUMNS}
    return {**found, "columns": [{"name": name, "kind": kinds[name]} for name in found["columns"]]}


def made_behind(tasks: BackgroundTasks, user: User, title: str, make) -> dict:
    """Makes a download in the background. It is on the user's list of downloads and on the list of today's work.
    ``make(db)`` gives core's result and how many rows there are in all."""
    def work(db, job_id):
        made = {}

        def keep(session):
            made["file"], made["of"] = make(session)
            return made["file"]
        try:
            download_id = tracked(user, title, keep)["id"]
        except HTTPException as error:  # the words are for the user, on the list of work
            raise accounts.AccountsError(error.detail)
        return {"download": download_id, "rows": made["file"].row_count, "of": made["of"]}
    return background(tasks, user, "account_download", f"Download {title}", work, *accounts.ITEM)


@api.post("/months/{month}/versions/{version}/download")
def download_version(month: str, version: int, tasks: BackgroundTasks, user: User = may_look):
    access = data_access(user, accounts.TABLE)
    with Session(settings.engine()) as db:
        _, paths = stored_version(db, month, version, in_use=True)
    title = f"{day_of(month):%B %Y}, version {version}"

    def make(db):
        file = download(paths, settings.core_settings(), file_format="xlsx", through=accounts.readable, access=access, file_name=f"Accounts {title}.xlsx",
                        db=db, downloaded_by=user.user_name, item_type=accounts.ITEM[0], item_id=accounts.ITEM[1])
        return file, file.total_rows
    return made_behind(tasks, user, title, make)


@api.post("/compare/{before_month}/{before}/{after_month}/{after}/download")
def download_comparison(before_month: str, before: int, after_month: str, after: int, tasks: BackgroundTasks, user: User = may_look):
    """The accounts that were added, removed or changed, with the values of before and after side by side."""
    access = data_access(user, accounts.TABLE)
    with Session(settings.engine()) as db:
        old, new = two_versions(db, before_month, before, after_month, after)
    title = f"changes from {day_of(before_month):%B %Y} version {before} to {day_of(after_month):%B %Y} version {after}"

    def make(db):
        core = settings.core_settings()
        found = accounts.compare(old, new, access, IN_A_FILE, together=IN_A_FILE)
        differ = sum(found["counts"][kind] for kind in ("added", "removed", "changed"))
        rows, columns = accounts.comparison_rows(found)
        return download_rows(rows, columns, core, "xlsx", f"Accounts {title}.xlsx", db=db, downloaded_by=user.user_name,
                             item_type=accounts.ITEM[0], item_id=accounts.ITEM[1]), differ
    return made_behind(tasks, user, title, make)
