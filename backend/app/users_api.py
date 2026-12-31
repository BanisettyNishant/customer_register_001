"""Login, the Users screen and the Audit screen. Ready-made: change the look if asked, do not rebuild."""

import datetime
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session
from wekalp_core.audit import list_audit
from wekalp_core.common import CoreError
from wekalp_core import data_access
from wekalp_core import users as core

from . import settings
from . import access
from .access import COOKIE, SCREENS, TITLES, actions_of, allowed, logged_in, screens_of

api = APIRouter(prefix="/api")
admin = Depends(allowed("users"))  # gives the logged-in user, whose name goes into the audit trail


class Login(BaseModel):
    user_name: str
    password: str


class NewPassword(BaseModel):
    old_password: str
    new_password: str


class NewUser(BaseModel):
    user_name: str
    full_name: str | None = None
    roles: list[str] = []


class UserChange(BaseModel):
    full_name: str | None = None
    is_enabled: bool | None = None
    roles: list[str] | None = None


class Role(BaseModel):
    name: str
    screens: list[str] | None = None  # None leaves them as they are
    actions: list[str] | None = None


class DataGrant(BaseModel):
    table: str
    role: str | None = None
    user_name: str | None = None
    columns: list[str] = []  # none: all columns
    rows: list[tuple[str, str, str | list[str] | None]] = []  # (column, sign, value); none: all rows
    masked: list[str] = []  # columns shown with only their last characters readable


def change(action):
    """Runs a change on the database and commits. A refusal of core becomes a message for the screen."""
    with Session(settings.engine()) as db:
        try:
            result = action(db)
        except CoreError as error:
            raise HTTPException(400, str(error))
        db.commit()
        return result


def view(user: core.User) -> dict:
    return {"id": user.id, "user_name": user.user_name, "full_name": user.full_name, "is_enabled": user.is_enabled,
            "roles": list(user.roles), "locked": user.locked_until is not None,
            "must_change_password": user.must_change_password}


def log_in(response: Response, user_name: str, password: str) -> dict:
    with Session(settings.engine()) as db:
        result = core.login(db, settings.core_settings(), user_name, password)
        db.commit()  # also when refused: the wrong tries are counted
    if not result.ok:
        raise HTTPException(401, result.message)
    hours = settings.core_settings().login.login_hours
    response.set_cookie(COOKIE, result.token, max_age=hours * 3600, httponly=True, samesite="lax")
    return {"must_change_password": result.user.must_change_password}


@api.post("/login")
def login(body: Login, response: Response):
    return log_in(response, body.user_name, body.password)


@api.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE)
    return {}


@api.get("/me")
def me(request: Request):
    """Who is logged in and which screens to show. Also answers while the password must be changed."""
    user = logged_in(request, for_password_change=True)
    return {**view(user), "solution": settings.solution_name(),
            "screens": {} if user.must_change_password else screens_of(user),
            "actions": [] if user.must_change_password else actions_of(user)}


@api.post("/change-password")
def change_password(body: NewPassword, request: Request, response: Response):
    user = logged_in(request, for_password_change=True)
    change(lambda db: core.change_password(db, settings.core_settings(), user.id, body.old_password, body.new_password))
    return log_in(response, user.user_name, body.new_password)  # the change ended the old login


@api.get("/users")
def users(by: core.User = admin):
    with Session(settings.engine()) as db:
        columns = {table: access.known_columns(db, table) or spec.get("columns", []) for table, spec in access.DATA.items()}
        screens, actions = core.list_screens(db), core.list_actions(db)
        roles = [{"name": role["name"], "users": role["users"],
                  "screens": [grant["screen"] for grant in screens if grant["role"] == role["name"]],
                  "actions": [grant["action"] for grant in actions if grant["role"] == role["name"]]}
                 for role in core.list_roles(db)]
        return {"users": [view(user) for user in core.list_users(db)], "roles": roles, "screens": SCREENS,
                "actions": access.ACTIONS, "admin_role": core.ADMIN_ROLE, "admin_keeps": access.ADMIN_KEEPS,
                "data": access.DATA, "grants": [vars(one) | {"created_at": None, "unmatched": data_access.unmatched_names([one], columns[one.table_name])}
                                               for one in data_access.list_grants(db) if one.table_name in access.DATA]}


def set_roles(db, user_id: int, roles: list[str], by: str) -> None:
    have = set(next(user for user in core.list_users(db) if user.id == user_id).roles)
    for role in set(roles) - have:
        core.assign_role(db, user_id, role, by)
    for role in have - set(roles):
        core.remove_role(db, user_id, role, by)


@api.post("/users")
def add_user(body: NewUser, by: core.User = admin):
    """A new user with a temporary password, shown once. The first login asks for a new one."""
    temporary = secrets.token_urlsafe(9)

    def action(db):
        user = core.create_user(db, settings.core_settings(), body.user_name, temporary, body.full_name,
                                created_by=by.user_name)
        set_roles(db, user.id, body.roles, by.user_name)
    change(action)
    return {"temporary_password": temporary}


@api.patch("/users/{user_id}")
def edit_user(user_id: int, body: UserChange, by: core.User = admin):
    def action(db):
        core.edit_user(db, user_id, body.full_name, is_enabled=body.is_enabled, updated_by=by.user_name)
        if body.roles is not None:
            set_roles(db, user_id, body.roles, by.user_name)
    change(action)
    return {}


@api.post("/users/{user_id}/reset")
def reset(user_id: int, by: core.User = admin):
    return {"temporary_password": change(lambda db: core.reset_password(db, user_id, by.user_name))}


@api.put("/roles")
def save_role(body: Role, by: core.User = admin):
    """Creates the role if it is new, and sets which screens it may open and, when given, which actions it may do."""
    name = body.name.strip()

    def sync(db, what, wanted, known, grants, grant, remove):
        have = {one[what] for one in grants(db) if one["role"] == name}
        for one in set(wanted) & set(known) - have:
            grant(db, name, one, by.user_name)
        for one in have - set(wanted):
            remove(db, name, one, by.user_name)

    def action(db):
        core.create_role(db, name, created_by=by.user_name)
        if body.screens is not None:
            sync(db, "screen", body.screens, SCREENS, core.list_screens, core.grant_screen, core.remove_screen)
        if body.actions is not None:
            sync(db, "action", body.actions, access.ACTIONS, core.list_actions, core.grant_action, core.remove_action)
    change(action)
    return {}


@api.post("/data-grants")
def add_data_grant(body: DataGrant, by: core.User = admin):
    """Lets a role, or one user, see a table of ``DATA``: the ticked columns (none ticked: all), some of them masked, and the rows that fit the limits."""
    if body.table not in access.DATA:
        raise HTTPException(400, "This table is not known.")
    change(lambda db: data_access.grant_data(db, body.table, body.role, body.user_name, body.columns or None, body.rows or None, by.user_name,
                                             body.masked or None, access.known_columns(db, body.table) or access.DATA[body.table].get("columns")))
    return {}


@api.delete("/data-grants/{grant_id}")
def remove_data_grant(grant_id: int, by: core.User = admin):
    change(lambda db: data_access.remove_grant(db, grant_id, by.user_name))
    return {}


@api.get("/audit", dependencies=[Depends(allowed("audit"))])
def audit(who: str | None = None, action: str | None = None, date_from: datetime.date | None = None,
          date_to: datetime.date | None = None):
    """The newest records of the audit trail that fit the filters. Read only."""
    with Session(settings.engine()) as db:
        records = list_audit(db, who or None, action or None, date_from=date_from, date_to=date_to, limit=200)
        return {"users": [user.user_name for user in core.list_users(db)],
                "records": [{"id": one.id, "when": settings.utc(one.created_at), "who": one.who, "action": one.action,
                             "item_type": one.item_type, "item_id": TITLES.get(one.item_id, one.item_id),
                             "details": one.details} for one in records]}
