"""The Lists screen: the app's reference lists and their values. Ready-made, on core's ``reference_lists`` module.

It shows only when ``LISTS`` in access.py names a list. In the app's own code ask core: ``list_values(db, "<list>")`` for
a dropdown, ``is_on_list`` and ``label_of``, all from ``wekalp_core.reference_lists``; give them the business date to
get the list as it was on that date.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from wekalp_core import reference_lists as core

from . import access, settings
from .access import allowed
from .users_api import change

api = APIRouter(prefix="/api/lists")
may = Depends(allowed("lists"))


class NewValue(BaseModel):
    code: str
    label: str
    order: int | None = None


class ValueChange(BaseModel):
    label: str | None = None
    order: int | None = None
    active: bool | None = None


def set_up() -> None:
    """Tells core the lists of ``LISTS`` in access.py. Runs at setup and at every start: it only adds what is missing."""
    with Session(settings.engine()) as db:
        core.set_up_lists(db, settings.core_settings(), access.LISTS)
        db.commit()


def known(db, name: str) -> str:
    if name not in core.list_names(db):
        raise HTTPException(404, f"There is no list named {name}.")
    return name


@api.get("")
def lists(user=may):
    return {"lists": change(core.list_names)}


@api.get("/{name}")
def values(name: str, user=may):
    return {"values": change(lambda db: [vars(one) for one in core.list_values(db, known(db, name), active_only=False)])}


@api.post("/{name}")
def add_value(name: str, new: NewValue, user=may):
    return change(lambda db: vars(core.add_value(db, settings.core_settings(), known(db, name), new.code, new.label, new.order,
                                                 added_by=user.user_name)))


@api.put("/{name}/{code:path}")
def change_value(name: str, code: str, new: ValueChange, user=may):
    """Changes the label or the order, and switches the value off or on. What is left out stays as it is."""
    def work(db):
        value = core.edit_value(db, settings.core_settings(), name, code, new.label, new.order, user.user_name)
        return vars(value if new.active is None else core.switch_value(db, name, code, new.active, by=user.user_name))
    return change(work)
