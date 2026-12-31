"""The Dashboards screen: pages of cards, each card one figure or chart of stored data. Ready-made, on core's
``dashboards`` and ``totals`` modules.

It shows only when ``DASHBOARDS`` in access.py names a table. A card is worked out again every time it is shown, for the
user who looks at it: a shared page shows each viewer only the data that viewer may see.
"""

import dataclasses
import datetime
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from wekalp_core import dashboards as core
from wekalp_core.common import CoreError
from wekalp_core.data_access import DataAccessError
from wekalp_core.read_stored_data import read_stored_data
from wekalp_core.totals import totals, totals_dated, totals_over
from wekalp_core.users import list_roles

from . import access, settings, stored_dates
from .access import allowed
from .users_api import change

api = APIRouter(prefix="/api/dashboards")
may = Depends(allowed("dashboards"))
log = logging.getLogger("app")
LATEST = stored_dates.NEWEST  # the business date of a page that follows the newest data
VALUES = 200  # the values of a column the card window offers for a filter


class NewPage(BaseModel):
    title: str


class PageChange(BaseModel):
    title: str | None = None
    is_default: bool | None = None
    shared_with: list[str] | None = None  # role names; an empty list ends the sharing


class Card(BaseModel):
    title: str
    kind: str
    query: dict
    show_as: str
    size: str = "md"
    compare: bool = False
    trend: bool = False


class CardChange(BaseModel):
    title: str | None = None
    kind: str | None = None
    query: dict | None = None
    show_as: str | None = None
    size: str | None = None
    compare: bool | None = None
    trend: bool | None = None


class Layout(BaseModel):
    positions: dict[str, dict]  # card id -> x, y, w, h


class Preview(BaseModel):
    kind: str
    query: dict
    business_date: datetime.date | None = None


def checked(kind: str, query: dict) -> dict:
    """What a card must have for this screen to work it out, as the words to store with it."""
    good = {"totals": isinstance(query.get("request"), dict), "trend": "figure" in query}.get(kind)
    if not good or query.get("table") not in access.DASHBOARDS:
        raise HTTPException(400, "This card cannot be worked out. Choose a table and what to total.")
    return {"kind": kind, "query": query, "parameters": ["business_date"]}


def reach(user, table: str):
    """What the user may see of the table. A table that is not named in DATA is open to everyone."""
    return access.data_access(user, table) if table in access.DATA else None


def nothing(value, column, filters) -> bool:
    """A figure made from no row at all. A count that a filter brought to 0 is an answer, and is shown as 0."""
    return value is None or (value == 0 and column is None and not filters)


def unseen(see, column) -> bool:
    """True when the user may not see this column, or only masked: a card cannot use it."""
    name, grants = str(column).lower(), [([one.lower() for one in given] if given else None, {one.lower() for one in masked})
                                         for given, _, masked in (see.grants if see else ())]
    return bool(grants) and (any(name in masked for _, masked in grants) or all(given is not None and name not in given for given, _ in grants))


def refusal(see, query: dict, said: str) -> str:
    """Why a card is not shown: in plain words when it uses a column this user may not see, otherwise as core says it."""
    asked = query.get("request") or {"values": [[query.get("column")]], "filters": query.get("filters")}
    used = [name for part in ("group_by", "values", "filters") for one in asked.get(part) or [] for name in ([one] if isinstance(one, str) else one[:1])]
    return "This card uses a column you may not see." if any(name and unseen(see, name) for name in used) else said


def shown(user, kind: str, query: dict, values: dict) -> dict:
    """One card worked out for this user: state ok, empty, refused or error, with the reason. It never fails the page.

    A card reads one date (``date``: the latest data on or before it) or a range (``from`` and ``to``: every date of
    data between them). Its filters and its order are part of its request, in the words of core's totals."""
    see = None
    try:
        query = core.fill(query, values)
        checked(kind, query)
        spec, see, ranged = access.DASHBOARDS[query["table"]], reach(user, query["table"]), "from" in query or "to" in query
        with Session(settings.engine()) as db:
            if kind == "trend":  # one figure for the date found and the dates before it
                dates = stored_dates.dates_of(db, spec, {"to": query.get("date")}, newest=int(query.get("points", 1)))
            else:
                dates = stored_dates.dates_of(db, spec, query)
        if not dates:
            return {"state": "empty", "reason": "There is no data between these dates." if ranged else
                    "There is no data on or before this date." if stored_dates.day_of(query.get("date")) else "There is no data yet."}
        if kind == "trend":
            found = totals_over(dates, query.get("column"), query["figure"], settings.core_settings(), filters=query.get("filters"), access=see)
            last = found[-1]
            if last["note"]:  # the column is not there, or not for this user
                return {"state": "error", "reason": refusal(see, query, last["note"])}
            if nothing(last["value"], query.get("column"), query.get("filters")):
                return {"state": "empty", "reason": "There is nothing to show for this date.", "made_from": last["made_from"]}
            return {"state": "ok", "result": {"points": found}, "made_from": last["made_from"]}
        if ranged:
            found = totals_dated(dates, settings=settings.core_settings(), access=see, **query["request"])
            made = {"table": spec["title"], "dates": found.made_from}
        else:
            found = totals(dates[0]["data"], settings=settings.core_settings(), access=see, **query["request"])
            made = dates[0]["made_from"]
        if not any(row["wekalp_level"] for row in found.rows) if found.group_columns else nothing(
                found.rows[0][found.columns[-1]], query["request"]["values"][-1][0], query["request"].get("filters")):
            return {"state": "empty", "reason": "There is nothing to show for " + ("these dates." if ranged else "this date."), "made_from": made}
        return {"state": "ok", "made_from": made, "result": {"columns": found.columns, "group_columns": found.group_columns,
                                                             "rows": found.rows, "group_count": found.group_count, "notes": found.notes}}
    except DataAccessError as error:
        return {"state": "refused", "reason": str(error)}
    except HTTPException as error:
        return {"state": "refused" if error.status_code == 403 else "error", "reason": error.detail}
    except CoreError as error:
        log.warning("%s: %s", error.origin, error)
        return {"state": "error", "reason": refusal(see, query, str(error))}
    except (KeyError, TypeError, ValueError) as error:  # a query this screen did not make
        log.warning("A dashboard card could not be read: %r", error)
        return {"state": "error", "reason": "This card cannot be worked out. Remove it and add it again."}


def view(page: core.Page) -> dict:
    return dataclasses.asdict(page)


@api.get("")
def pages(user=may):
    """The pages the user may open: the user's own first, then the pages shared with one of the user's roles."""
    return {"pages": change(lambda db: [view(one) for one in core.list_pages(db, user.user_name, user.roles)])}


@api.post("")
def new_page(new: NewPage, user=may):
    return change(lambda db: view(core.create_page(db, settings.core_settings(), user.user_name, new.title, {"business_date": LATEST})))


@api.put("/{page_id}")
def change_page(page_id: int, new: PageChange, user=may):
    """Renames the page, makes it the user's first page, or shares it with roles. What is left out stays as it is."""
    def work(db):
        page = core.edit_page(db, settings.core_settings(), page_id, user.user_name, new.title, is_default=new.is_default)
        return view(page if new.shared_with is None else core.share_page(db, page_id, user.user_name, new.shared_with))
    return change(work)


@api.delete("/{page_id}")
def remove_page(page_id: int, user=may):
    return change(lambda db: core.remove_page(db, page_id, user.user_name))


@api.post("/{page_id}/cards")
def add_card(page_id: int, card: Card, user=may):
    return change(lambda db: core.add_card(db, settings.core_settings(), page_id, user.user_name, card.title, show_as=card.show_as,
                                           size=card.size, compare=card.compare, trend=card.trend, **checked(card.kind, card.query)))


@api.put("/{page_id}/cards/{card_id}")
def change_card(page_id: int, card_id: str, new: CardChange, user=may):
    def work(db):
        changes = new.model_dump(exclude_none=True)
        if "query" in changes or "kind" in changes:
            old = next((one for one in core.get_page(db, page_id, user.user_name, user.roles).cards if one["id"] == card_id), {})
            changes.update(checked(changes.get("kind", old.get("kind")), changes.get("query", old.get("query", {}))))
        return core.change_card(db, settings.core_settings(), page_id, user.user_name, card_id, **changes)
    return change(work)


@api.delete("/{page_id}/cards/{card_id}")
def remove_card(page_id: int, card_id: str, user=may):
    return change(lambda db: core.remove_card(db, page_id, user.user_name, card_id))


@api.put("/{page_id}/layout")
def move_cards(page_id: int, layout: Layout, user=may):
    """Saves where the cards sit after the user moved them, all in one go."""
    return change(lambda db: view(core.move_cards(db, page_id, user.user_name, layout.positions)))


@api.get("/{page_id}/cards/{card_id}")
def show_card(page_id: int, card_id: str, business_date: datetime.date | None = None, user=may):
    """One card worked out for the user who looks at it. ``business_date``: the date picked on the screen; without it
    the page's own, which starts as the newest data."""
    page = change(lambda db: core.get_page(db, page_id, user.user_name, user.roles))
    card = next((one for one in page.cards if one["id"] == card_id), None)
    if card is None:
        raise HTTPException(404, "This card is not there any more.")
    values = {**page.parameters, **({"business_date": business_date.isoformat()} if business_date else {})}
    return shown(user, card["kind"], card["query"], values)


@api.post("/preview")
def preview(new: Preview, user=may):
    """A card that is not saved yet, worked out for the popup that adds it."""
    return shown(user, new.kind, new.query, {"business_date": new.business_date.isoformat() if new.business_date else LATEST})


@api.get("/choices")
def choices(user=may):
    """What the popups offer: the tables this user may see, and the roles a page can be shared with."""
    def seen(table: str) -> bool:
        try:
            reach(user, table)
        except HTTPException:
            return False
        return True
    return {"tables": [{"name": name, "title": spec["title"]} for name, spec in access.DASHBOARDS.items() if seen(name)],
            "roles": change(lambda db: [role["name"] for role in list_roles(db)])}


def newest(user, table: str) -> tuple:
    """The newest data of a table and what this user may see of it. The card window takes its choices from there."""
    if table not in access.DASHBOARDS:
        raise HTTPException(404, "There is no such table.")
    see = reach(user, table)
    found = change(lambda db: stored_dates.dates_of(db, access.DASHBOARDS[table], {}))
    return (found[0]["data"] if found else None), see


@api.get("/choices/{table}")
def columns(table: str, user=may):
    """The columns of a table this user may use in a card, each as a number, a date or a text, read from its newest
    data. A column that is hidden or masked for the user is not among them: a card cannot total, group or filter by it."""
    paths, see = newest(user, table)
    if not paths:
        return {"columns": []}
    data = read_stored_data(paths, settings.core_settings(), page_size=50, with_total=False, decimals_as_numbers=True, access=see)
    return {"columns": [{"name": name, "type": kind_of([row[name] for row in data.rows])} for name in data.columns if not unseen(see, name)]}


@api.get("/values/{table}")
def values_of(table: str, column: str, user=may):
    """The values of a column to pick from for a filter, from the newest data as this user may see it. ``more``: there
    are more than the ones given."""
    paths, see = newest(user, table)
    if not paths:
        return {"values": [], "more": False}
    try:
        found = totals(paths, [column], [[None, "count"]], settings.core_settings(), subtotals=False, access=see,
                       order={"by": column, "direction": "up", "first": VALUES + 1})
    except CoreError as error:
        raise HTTPException(400, str(error))
    values = [row[column] for row in found.rows if row[column] is not None]
    return {"values": values[:VALUES], "more": len(values) > VALUES}


def kind_of(values: list) -> str:
    """Number, date or text, by the first filled value. Core does not give the types of stored columns to an app."""
    value = next((one for one in values if one is not None), None)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return "number"
    try:
        datetime.date.fromisoformat(value)
    except (TypeError, ValueError):
        return "text"
    return "date"
