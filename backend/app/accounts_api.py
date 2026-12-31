"""The Customer accounts screen: load a file, the months, the versions of a month, the rows of a version."""

import datetime
import pathlib

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session
from wekalp_core.common import CoreError
from wekalp_core.download import download
from wekalp_core.jobs import list_jobs, sweep_jobs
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
JOB = "account_load"


def day_of(month: str) -> datetime.date:
    try:
        datetime.datetime.strptime(month, "%Y-%m")
        return accounts.last_day(month)
    except ValueError:
        raise HTTPException(400, "Choose a month.")


def stored_version(db, month: str, version: int) -> tuple[dict, list[str]]:
    """What is known of a version, and its files."""
    day = day_of(month)
    one = next((one for one in accounts.versions(db, day) if one["version"] == version), None)
    if one is None:
        raise HTTPException(404, "There is no such version.")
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
def load(tasks: BackgroundTasks, file: UploadFile, month: str = Form(), user: User = Depends(allowed("accounts", "load"))):
    """Takes the file in and goes on behind: the answer comes at once, the state is on the list of today's work."""
    day = day_of(month)
    path = receive(file, ("csv", "xlsx"))
    name = pathlib.PurePath(file.filename).name
    return background(tasks, user, JOB, f"Load {name} for {day:%B %Y}",
                      lambda db, job_id: accounts.load_file(db, job_id, path, name, day, user.user_name), *accounts.ITEM)


@api.get("/work")
def work_of_today(user: User = may_look):
    """The user's own loads of today, newest first: how far each one is, and why it was refused."""
    with Session(settings.engine()) as db:
        sweep_jobs(db, settings.core_settings())
        db.commit()
        jobs = [one for one in list_jobs(db, user.user_name, kind=JOB)
                if datetime.datetime.fromisoformat(settings.utc(one.created_at)).astimezone().date() == datetime.date.today()]
        kept = {one.job_id: one for one in db.execute(select(loads).where(loads.c.job_id.in_([one.id for one in jobs])))}
        return {"work": [{"id": one.id, "title": one.title, "status": one.status, "message": one.message, "result": one.result,
                          "when": settings.utc(one.created_at), "done": one.done or 0, "total": one.total or len(accounts.STEPS),
                          "step": accounts.STEPS[min(one.done or 0, len(accounts.STEPS) - 1)],
                          "reasons": kept[one.id].reasons if one.id in kept else None,
                          "bad_rows": kept[one.id].bad_rows if one.id in kept else None} for one in jobs]}


@api.post("/work/{job_id}/failing-rows")
def failing_rows(job_id: int, user: User = may_look):
    """The rows of a refused file that failed, with the reason beside each, as Excel."""
    with Session(settings.engine()) as db:
        mine = any(one.id == job_id for one in list_jobs(db, user.user_name, kind=JOB, limit=1000))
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


@api.get("/months/{month}/versions/{version}")
def one_version(month: str, version: int, user: User = may_look):
    """A version with the values its filters offer."""
    access = data_access(user, accounts.TABLE)
    with Session(settings.engine()) as db:
        one, paths = stored_version(db, month, version)
        try:
            branches = totals(paths, ["Branch code"], [[None, "count"]], settings.core_settings(), subtotals=False, access=access).rows
        except CoreError:  # the user's data access hides the branch: no filter on it
            branches = []
        lists = {name: [value.code for value in list_values(db, name, active_only=False)] for name in ("account_type", "account_status")}
    return {**one, "choices": {"branch": [row["Branch code"] for row in branches if row["Branch code"]],
                               "account_type": lists["account_type"], "status": lists["account_status"]}}


@api.get("/months/{month}/versions/{version}/rows")
def rows(month: str, version: int, page: int = 1, page_size: int = 50, search: str = "", branch: str = "", account_type: str = "",
         status: str = "", warned: bool = False, user: User = may_look):
    """One page of a version. ``warned``: only the rows behind its warnings."""
    access = data_access(user, accounts.TABLE)
    filters = [Filter(column, sign, value.strip()) for column, sign, value in (
        ("Account number", "contains", search), ("Branch code", "=", branch), ("Account type", "=", account_type), ("Status", "=", status)) if value.strip()]
    with Session(settings.engine()) as db:
        _, paths = stored_version(db, month, version)
    try:
        found = read_stored_data(paths, settings.core_settings(), filters=filters + (accounts.WARNED if warned else []), page=page,
                                 page_size=page_size, sort=[("Account number", "asc")], through=accounts.readable, decimals_as_numbers=True, access=access)
    except CoreError as error:
        raise HTTPException(400, str(error))
    kinds = {one.name: one.datatype.split("(")[0] for one in accounts.COLUMNS}
    return {"columns": [{"name": name, "kind": kinds.get(name, "string")} for name in found.columns], "rows": found.rows, "total": found.total_rows}
