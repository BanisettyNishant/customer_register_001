"""Run by ``python flywheel.py setup``: database, core's tables, the app's tables, storage, the first user. Deletes nothing."""

import logging
import secrets
import sys
import uuid

import wekalp_core
from sqlalchemy import create_engine, text
from wekalp_core.data_access import first_access
from wekalp_core.files import delete_file, put_file
from sqlalchemy.orm import Session
from wekalp_core.tables import create_tables
from wekalp_core.users import ADMIN_ROLE, assign_role, create_user, list_users, reset_password

from . import access, accounts, lists_api, notify, settings, timers
from .tables import app_tables


def create_database() -> None:
    """On a database server: create this app's database if it is not there. A SQLite file creates itself."""
    url = settings.database_url()
    if url.startswith("sqlite"):
        return
    server = create_engine(url.rsplit("/", 1)[0] + "/postgres", isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        name = settings.database_name()
        if not connection.execute(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name}).first():
            connection.execute(text(f'CREATE DATABASE "{name}"'))
    server.dispose()


def first_user() -> None:
    """An app with no users gets its first one: the name given at setup, as admin, with a password made here and shown once."""
    name = settings.project().get("first_user")
    with Session(settings.engine()) as db:
        if not name or list_users(db):
            return
        password = secrets.token_urlsafe(9)  # different for every app, stored nowhere readable
        assign_role(db, create_user(db, settings.core_settings(), name, password).id, ADMIN_ROLE)
        db.commit()
    print(f"First user: {name}, password: {password}. It is shown only this once. The first login asks for a new password.")


def new_first_password() -> None:
    """``python flywheel.py password``: the first password was lost. Makes a new one for the first user and shows it once."""
    name = settings.project().get("first_user")
    with Session(settings.engine()) as db:
        user = next((one for one in list_users(db) if one.user_name == name), None)
        if user is None:
            raise SystemExit(f"There is no user {name}. Run setup first.")
        password = reset_password(db, user.id, "setup")  # in the audit trail; the next login asks for a new one
        db.commit()
    print(f"User: {name}, new password: {password}. It is shown only this once. The next login asks for a new password.")


def starting_data(db: Session) -> None:
    """The app's own starting data, for example its calendar or its fixed lists. Runs at every setup, at every start
    of the app and at the start of the tests, so write it so that a second run adds nothing twice. A first data access
    is given with core's ``grant_data``, without any condition around it: core gives it one time only, so what an
    administrator changed or took away stays. The session is committed for you."""
    accounts.starting_data(db)


def run_starting_data() -> None:
    """Runs ``starting_data`` at setup and at every start of the app. Ready-made: leave it as it is."""
    with Session(settings.engine()) as db, first_access(db):  # one start at a time, and a data access is given once only
        try:
            starting_data(db)
        except Exception as error:
            logging.getLogger("app").error("The app did not start: starting_data in backend/app/prepare.py failed. %s: %s",
                                           type(error).__name__, error)
            raise
        db.commit()


def prepare() -> None:
    create_database()
    version = create_tables(settings.engine())
    app_tables.create_all(settings.engine())
    core = settings.core_settings()
    probe = f"{core.storage.upload_folder}/setup-check-{uuid.uuid4().hex}.txt"
    put_file(core, __file__, probe)  # proves the app can write to its storage
    delete_file(core, probe)
    access.set_up()  # the admin role, the screens, the actions and the starting roles of access.py
    lists_api.set_up()  # the lists of access.py
    notify.set_up()  # the events of notify.py
    first_user()
    run_starting_data()
    timers.set_up()  # the timers of timers.py, after the starting data: a working-day timer needs its calendar
    print(f"{settings.database_name()}: database ready, core's tables at version {version}, storage ready.")


if __name__ == "__main__":
    if sys.argv[1:] == ["password"]:
        new_first_password()
        raise SystemExit
    prepare()
    settings.engine.cache_clear()
    print(f"Solution: {settings.solution_name()}")
    print(f"Core: wekalp-core {wekalp_core.__version__}")
