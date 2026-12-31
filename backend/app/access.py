"""Who is logged in, and which screens there are. Login and the Users screen are ready: do not rebuild them.

Every screen of the app has a line in ``SCREENS``. An endpoint of a screen takes ``user = Depends(allowed("<screen>"))``:
it then answers only to a logged-in user whose role may open that screen. The admin role starts with every screen and
action; an administrator may untick them on the Users screen, except the Users screen itself.
"""

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session
from wekalp_core.common import CoreError
from wekalp_core.data_access import access_of
from wekalp_core.definition_versions import list_definitions
from wekalp_core.users import LoginError, PasswordChangeNeeded, User, current_user, may_do, may_open, set_up_access

from . import settings

COOKIE = "login"

# name -> the title in the menu. Add one line for every new screen.
SCREENS = {
    "accounts": "Customer accounts",
    "users": "Users",
    "audit": "Audit",
}

# The ready Holidays screen (calendars, holidays, half days). Set to True when the app works with business dates
# or working-day deadlines. It then shows under Admin, open to the admin and to the roles it is granted to.
CALENDARS = False
if CALENDARS:
    SCREENS["holidays"] = "Holidays"

# The app's reference lists: the values of a dropdown or of a "must be one of these" check that an administrator may
# change later. List name -> code and label, in the order to show: "channel": {"ATM": "Cash machine", "CARD": "Card"}.
# As soon as one list is named here, the ready Lists screen shows under Admin: the admin adds a value, changes a label
# and switches a value off or on. A list or value added here later is taken in at the next start; what the admin changed stays.
LISTS: dict[str, dict[str, str]] = {
    "account_type": {"Savings": "Savings", "Current": "Current", "Fixed deposit": "Fixed deposit"},
    "account_status": {"Active": "Active", "Dormant": "Dormant", "Closed": "Closed"},
}
if LISTS:
    SCREENS["lists"] = "Lists"

# The tables a dashboard card may total: table name -> its title, how core knows its stored data (the item type and id
# given to write_versioned) and, when it has one, its definition (kind and name):
# "sales": {"title": "Sales", "item": ("source", "sales"), "definition": ("source", "sales")}.
# As soon as one table is named here, the ready Dashboards screen shows: every user who may open it builds own pages
# of figures and charts by clicking, and shares a page with roles. A table that is also named in DATA below shows each
# viewer only the columns and rows that viewer may see.
DASHBOARDS: dict[str, dict] = {}
if DASHBOARDS:
    SCREENS["dashboards"] = "Dashboards"

# The tables a user may query on the ready Data explorer screen: the name the user types in a query (letters, digits
# and _) -> its title, its stored data and its definition, as in DASHBOARDS:
# "sales": {"title": "Sales", "item": ("source", "sales"), "definition": ("source", "sales")}.
# As soon as one table is named here, the screen shows: a user who may open it writes a query over these tables and
# sees the rows of their newest data, of a range of dates or of all dates. The query can only read. A table that is
# also named in DATA shows each user only the columns and rows that user may see.
EXPLORER: dict[str, dict] = {}
if EXPLORER:
    SCREENS["explorer"] = "Data explorer"

# Optional. What a user does inside a screen that not every role may do: name -> the words on the Users screen,
# for example "delete_version": "Delete a version". An admin ticks the actions of each role on the Users screen.
ACTIONS: dict[str, str] = {
    "load": "Load a file",
    "delete_version": "Delete a version",
    "restore_version": "Restore a deleted version",
    "show_mobile": "Show a full mobile number",
}

# Optional. The roles the app starts with, for example
# "checker": {"description": "Approves claims", "screens": ["claims"], "actions": ["approve"]}.
# They are created at setup. Afterwards an administrator changes them on the Users screen, and that is kept.
ROLES: dict[str, dict] = {
    "data_officer": {"description": "Loads the monthly account files and looks after the versions", "screens": ["accounts", "audit"], "actions": ["load", "delete_version", "restore_version", "show_mobile"]},
    "viewer": {"description": "Looks at the accounts, compares and downloads, changes nothing", "screens": ["accounts"], "actions": []},
}

# Optional. The tables of data of which not every role may see every column or row:
# "loans": {"title": "Loans", "columns": ["loan", "branch", "amount", "salary"]}.
# An administrator then says on the Users screen, under Data access, which role sees which columns and rows.
# A table named here is limited from the start: until a role or user is given access, nobody sees its data.
# When the app keeps a definition of the table and does not name it in DASHBOARDS or EXPLORER, add it here in the same way:
# "definition": ("source", "loans"). Without one, data from before a masked column existed is closed to whoever has that mask.
# So give the starting roles their access in ``starting_data`` of prepare.py (core's ``grant_data``).
# Every read and download of such a table passes ``access=data_access(user, "loans")`` to core.
DATA: dict[str, dict] = {
    "accounts": {"title": "Customer accounts", "definition": ("source", "accounts"),
                 "columns": ["Account number", "Customer name", "Branch code", "Account type", "Opened on", "Balance", "Mobile", "Status"]},
}

ADMIN_KEEPS = ["users"]  # what can never be taken from the admin role

# Optional. The display name of a thing the app stores, by the id the app gives core: "loan_accounts" -> "Loan Accounts".
# The Audit screen then shows the display name in place of the technical one.
TITLES: dict[str, str] = {"accounts": "Customer accounts"}


def set_up() -> None:
    """Tells core the screens, actions and starting roles above. Runs at setup and at every start: it only adds what is new."""
    with Session(settings.engine()) as db:
        set_up_access(db, SCREENS, ACTIONS, ROLES, admin_keeps=ADMIN_KEEPS)
        db.commit()


def logged_in(request: Request, for_password_change: bool = False) -> User:
    """The user behind the request. Refuses with 401 when nobody is logged in."""
    try:
        with Session(settings.engine()) as db:
            return current_user(db, settings.core_settings(), request.cookies.get(COOKIE), for_password_change)
    except PasswordChangeNeeded as error:
        raise HTTPException(403, str(error))
    except LoginError as error:
        raise HTTPException(401, str(error))


def screens_of(user: User) -> dict:
    """The screens this user may open: name -> title."""
    with Session(settings.engine()) as db:
        return {name: title for name, title in SCREENS.items() if may_open(db, user, name)}


def actions_of(user: User) -> list[str]:
    """The actions this user may do."""
    with Session(settings.engine()) as db:
        return [name for name in ACTIONS if may_do(db, user, name)]


def known_columns(db, table: str) -> list[str]:
    """The columns of a table in all versions of its definition, ``{"columns": [...]}`` with names or with a ``name`` in
    each. Core tells by them a masked column that an older date does not have from one that has another name there, and
    hides a stored column that is not among them from a user with a mask. Empty when the app keeps no definition: core
    then refuses data without the masked column, so nothing shows by mistake."""
    kept = next((spec[table]["definition"] for spec in (DATA, DASHBOARDS, EXPLORER) if spec.get(table, {}).get("definition")), None)
    columns = [column for one in (list_definitions(db, *kept) if kept else []) if isinstance(one.content, dict)
               for column in one.content.get("columns") or []]
    return [name for name in dict.fromkeys(one.get("name") if isinstance(one, dict) else one for one in columns) if name]


def data_access(user: User, table: str):
    """What this user may see of a table of ``DATA``, for the ``access=`` of core's reads and downloads. Refuses with 403
    when the user may see nothing of it."""
    try:
        with Session(settings.engine()) as db:
            access = access_of(db, user, table, known_columns(db, table))
    except CoreError as error:
        raise HTTPException(403, str(error))
    if access is None:  # a table named in DATA is limited from the start: no grant yet means nobody sees it
        raise HTTPException(403, f"You have no access to the data of {DATA.get(table, {}).get('title', table)}.")
    return access


def allowed(screen: str | list[str], action: str | None = None):
    """For ``Depends``: the logged-in user, when one of the user's roles may open this screen.

    For a page that several screens open, give the list of those screens: one of them is enough.
    With ``action``: the user's role must also be allowed that action. Never compare role names in the code.
    """
    screens = [screen] if isinstance(screen, str) else screen

    def check(request: Request) -> User:
        user = logged_in(request)
        with Session(settings.engine()) as db:
            if not any(name in SCREENS and may_open(db, user, name) for name in screens):
                raise HTTPException(403, "You do not have access to this screen.")
            if action and not (action in ACTIONS and may_do(db, user, action)):
                raise HTTPException(403, f"Your role is not allowed to: {ACTIONS.get(action, action).lower()}.")
        return user
    return check
