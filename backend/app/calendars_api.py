"""The Holidays screen: calendars and their special days. Ready-made, on core's ``calendars`` component.

It shows only when ``CALENDARS`` in access.py is switched on. For working-day questions in the app's own code use
``working_days(db, "<calendar name>")`` from ``wekalp_core.calendars``.
"""

import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from wekalp_core import calendars as core

from .access import allowed
from .users_api import change

api = APIRouter(prefix="/api/calendars")
may = Depends(allowed("holidays"))


class NewCalendar(BaseModel):
    name: str
    weekend_days: list[int] = [6, 7]
    description: str | None = None


class Day(BaseModel):
    day: datetime.date
    kind: str = "holiday"
    label: str | None = None


@api.get("")
def calendars(user=may):
    return {"calendars": change(lambda db: [vars(one) for one in core.list_calendars(db)])}


@api.post("")
def add_calendar(new: NewCalendar, user=may):
    return change(lambda db: vars(core.create_calendar(db, new.name, new.weekend_days, new.description, user.user_name)))


@api.get("/{name}/days")
def days(name: str, year: int, user=may):
    return {"days": change(lambda db: [vars(one) for one in core.list_days(db, name, year)])}


@api.put("/{name}/days")
def set_day(name: str, day: Day, user=may):
    return change(lambda db: vars(core.set_day(db, name, day.day, day.kind, day.label or None, user.user_name)))


@api.delete("/{name}/days/{day}")
def remove_day(name: str, day: datetime.date, user=may):
    return {"removed": change(lambda db: core.remove_day(db, name, day, user.user_name))}
