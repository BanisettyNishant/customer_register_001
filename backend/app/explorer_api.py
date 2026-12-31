"""The Data explorer screen: a user writes a query over the app's tables and sees the rows. Ready-made, on core's
``query`` module.

It shows only when ``EXPLORER`` in access.py names a table. Core checks every query before it runs: it can only read,
and only these tables, each already cut to what the user who asks may see.
"""

import datetime
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from wekalp_core.common import CoreError
from wekalp_core.download import download_rows
from wekalp_core.query import query_columns, run_query

from . import access, settings, stored_dates
from .access import allowed
from .dashboards_api import reach
from .send import tracked
from .users_api import change

api = APIRouter(prefix="/api/explorer")
may = Depends(allowed("explorer"))
PAGE = 200  # rows the screen loads at a time


class Dates(BaseModel):
    """Which data a query reads: the newest date of each table or, with ``dated``, every date from ``first`` to ``last``,
    with the date of each row as the column ``wekalp_date``. An end left out is open, so both left out is all dates."""
    dated: bool = False
    first: datetime.date | None = None
    last: datetime.date | None = None


class Query(Dates):
    sql: str
    offset: int = 0


def opened(user, which: Dates) -> tuple[dict, list[dict], dict]:
    """The tables this user may query: for core, each with the files of the dates asked for and the user's own access; for
    the screen, what each is made from; and the ones that cannot be read for these dates, each with the reason in words.
    A table of which the user may see nothing is left out."""
    def work(db):
        tables, made, closed = {}, [], {}
        for name, spec in access.EXPLORER.items():
            try:
                see = reach(user, name)
            except HTTPException:
                continue
            try:
                dates = stored_dates.dates_of(db, spec, {"from": which.first, "to": which.last} if which.dated else {})
            except HTTPException as error:  # more dates than can be read in one go
                closed[name] = error.detail
                continue
            if not dates:
                closed[name] = f"{spec['title']} has no data {'between these dates' if which.first or which.last else 'yet'}."
                continue
            tables[name] = (dates if which.dated else dates[0]["data"], see)
            made.append({"name": name, **({"table": spec["title"], "dates": [one["made_from"] for one in dates]} if which.dated else dates[0]["made_from"])})
        return tables, made, closed
    return change(work)


def answered(user, query: Query, limit: int | None = None):
    """The query, run by core for this user. A table that has no data for these dates is refused with that reason."""
    named, made, closed = opened(user, query)
    try:
        return run_query(query.sql, named, settings.core_settings(), query.offset, limit, made_from=made)
    except CoreError as error:
        for name, reason in closed.items():
            if f"reads from '{name}'".lower() in str(error).lower():
                raise HTTPException(400, reason)
        raise


def file_name(query: Query, made: list[dict]) -> str:
    """The tables of the query and their date or dates: "sales 2026-10-01 to 2026-12-31.csv"."""
    used = {}
    for one in made:
        if re.search(rf"\b{one['name']}\b", query.sql, re.IGNORECASE):
            days = [each["data_date"] for each in one.get("dates", [one])]
            ends = dict.fromkeys([str(query.first or days[0]), str(query.last or days[-1])] if query.dated else days)
            used.setdefault(" to ".join(ends), []).append(one["name"])
    return (", ".join(f"{' and '.join(names)} {dates}" for dates, names in used.items())[:150].strip() or "Data explorer") + ".csv"


@api.get("")
def tables(which: Dates = Depends(), user=may):
    """The tables with the columns and types this user may see, for the list beside the query and for autofill. One that
    cannot be read comes with a ``message`` in place of its columns, and does not stop the others."""
    named, made, closed = opened(user, which)
    listed = {one["name"]: one for one in made} | {name: {"name": name, "table": access.EXPLORER[name]["title"], "columns": [], "message": reason}
                                                   for name, reason in closed.items()}
    for name, table in named.items():
        try:
            found = query_columns({name: table}, settings.core_settings())[name]
            listed[name]["columns"] = [{"name": column, "type": kind} for column, kind in found.items()]
        except CoreError as error:
            listed[name].update(columns=[], message=str(error))
    return {"tables": [listed[name] for name in access.EXPLORER if name in listed]}


@api.post("/run")
def run(query: Query, user=may):
    """One page of the rows of the query, from ``offset`` on. A query core refuses comes back as its message."""
    found = answered(user, query, PAGE)
    return {"columns": found.columns, "types": found.types, "rows": found.rows, "more": found.more, "made_from": found.made_from, "notes": found.notes}


@api.post("/download")
def download(query: Query, user=may):
    """The rows of the query as a file, up to the page limit of core (10,000 rows)."""
    found = answered(user, query.model_copy(update={"offset": 0}))
    name = file_name(query, found.made_from)
    return tracked(user, name, lambda db: download_rows(found.rows, found.columns, settings.core_settings(), file_name=name, db=db,
                                                        downloaded_by=user.user_name))
