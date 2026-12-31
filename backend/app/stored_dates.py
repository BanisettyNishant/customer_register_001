"""Which stored dates of a table a reading covers: one date, a range, the newest or all. The one place for it: the
Dashboards screen uses it, and every other screen that reads several dates of a table does too. Ready-made."""

import datetime

from fastapi import HTTPException
from wekalp_core.data_dates import dates_with_data
from wekalp_core.definition_versions import definition_on
from wekalp_core.stored_files import list_versions, live_files

from . import settings

NEWEST = "latest"  # written in place of a date: the newest data, or the open end of a range


def day_of(value) -> datetime.date | None:
    """A date as a request writes it. Nothing or "latest" is no date."""
    if value in (None, "", NEWEST) or isinstance(value, datetime.date):
        return value if isinstance(value, datetime.date) else None
    return datetime.date.fromisoformat(str(value))


def dates_of(db, spec: dict, when: dict, newest: int | None = None) -> list[dict]:
    """The stored dates of a table (its line in access.py) that ``when`` asks for, oldest first, each as core's
    ``open_dated`` and ``totals_dated`` take it: ``{"date", "data", "made_from", "label"}``.

    ``{"date": day}``: one date, the latest stored date on or before the day. Without a day: the newest.
    ``{"from": day, "to": day}``: every stored date between the two, both included. An end left out is open, so both
    left out is all dates. ``newest``: keep only that many of the latest ones.
    For every date first the definition version in force on that date, then its live data version, then its files."""
    days = sorted(dates_with_data(db, *spec["item"]))
    if "from" in when or "to" in when:
        first, last = day_of(when.get("from")), day_of(when.get("to"))
        days = [day for day in days if (first is None or day >= first) and (last is None or day <= last)][-(newest or 0):]
    else:
        last = day_of(when.get("date"))
        days = [day for day in days if last is None or day <= last][-1:]
    most = settings.core_settings().limits.read_max_dates
    if len(days) > most:
        raise HTTPException(400, f"These are {len(days)} dates of data. At most {most} can be read in one go. Choose a shorter range of dates.")
    found = []
    for day in days:
        definition = definition_on(db, *spec["definition"], day) if spec.get("definition") else None
        version = [one.version for one in list_versions(db, *spec["item"], day) if one.state == "live"][-1]
        found.append({"date": day, "label": day.isoformat(), "data": live_files(db, *spec["item"], day),
                      "made_from": {"table": spec["title"], "data_date": day.isoformat(), "data_version": version,
                                    "definition_version": definition.version if definition else None}})
    return found
