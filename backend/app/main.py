"""The web service. Every address starts with /api."""

import asyncio
import contextlib
import logging
import os

import wekalp_core
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session
from wekalp_core.common import CoreError
from wekalp_core.definition_versions import list_definitions
from wekalp_core.users import User

from . import access, lists_api, notify, settings, timers
from .access import logged_in
from .accounts_api import api as accounts_api
from .calendars_api import api as calendars_api
from .dashboards_api import api as dashboards_api
from .explorer_api import api as explorer_api
from .jobs import api as jobs_api
from .notify import api as notify_api
from .prepare import run_starting_data
from .send import api as downloads_api
from .users_api import api as users_api


@contextlib.asynccontextmanager
async def start(app: FastAPI):
    access.set_up()  # a screen, action or starting role added to access.py since the last start is taken in here
    lists_api.set_up()  # and a list or a value added to LISTS in access.py
    notify.set_up()  # and an event added to notify.py
    run_starting_data()  # and the app's own starting data, as at setup: a rule or a first data access added since
    timers.set_up()  # and a timer added to timers.py, after the starting data: a working-day timer needs its calendar
    clock = None if os.environ.get("APP_ENV") == "test" else asyncio.create_task(timers.ticking())  # tests call timers.tick() themselves
    yield
    if clock:
        clock.cancel()


app = FastAPI(title=settings.solution_name(), lifespan=start)
log = logging.getLogger("app")


@app.exception_handler(CoreError)  # a core error no endpoint caught
@app.exception_handler(HTTPException)  # a refusal an endpoint made, out of a core error or by itself
async def refused(request: Request, error: Exception) -> JSONResponse:
    """The answer for a refusal: the message as before and, when core raised it, where it came from
    (``Core, download module, 0.1.0``) under ``from``, also written to the log. A refusal without it is the app's own."""
    core = error if isinstance(error, CoreError) else error.__context__ if isinstance(error.__context__, CoreError) else None
    answer = {"detail": error.detail if isinstance(error, HTTPException) else str(error)}
    if core:
        answer["from"] = core.origin
        if getattr(error, "status_code", 400) != 401:  # not logged in is normal on every page load
            log.warning("%s: %s", core.origin, core)
    return JSONResponse(answer, getattr(error, "status_code", 400), headers=getattr(error, "headers", None))


app.include_router(accounts_api)  # the Customer accounts screen
app.include_router(downloads_api)  # the list of downloads in the menu
app.include_router(jobs_api)  # the list of background work in the menu
app.include_router(notify_api)  # the bell in the menu, shown when notify.py names an event
app.include_router(users_api)  # login and the Users screen
app.include_router(calendars_api)  # the Holidays screen, shown when CALENDARS in access.py is on
app.include_router(lists_api.api)  # the Lists screen, shown when LISTS in access.py names a list
app.include_router(dashboards_api)  # the Dashboards screen, shown when DASHBOARDS in access.py names a table
app.include_router(explorer_api)  # the Data explorer screen, shown when EXPLORER in access.py names a table


@app.get("/api/definitions/{kind}/{name}/history")
def definition_history(kind: str, name: str, user: User = Depends(logged_in)):
    """The versions of one definition for the ``DefinitionHistory`` part: number, effective date, who and when. Never the content."""
    with Session(settings.engine()) as db:
        return {"versions": [{"version": one.version, "effective_date": one.effective_date.isoformat(), "note": one.note,
                              "by": one.created_by, "when": settings.utc(one.created_at)}
                             for one in reversed(list_definitions(db, kind, name))]}


@app.get("/api/health")
def health():
    """Says the app is up, can reach its database, and which core it runs on."""
    with settings.engine().connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"solution": settings.solution_name(), "core_version": wekalp_core.__version__, "database": "ok"}
