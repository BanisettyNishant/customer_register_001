"""Work that runs in the background. Use ``background`` for every piece of work a user should not wait for."""

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session
from wekalp_core.common import CoreError
from wekalp_core.jobs import cancel_job, finish_job, get_job, list_jobs, start_job, sweep_jobs, take_job
from wekalp_core.users import User

from . import settings
from .access import logged_in

api = APIRouter(prefix="/api")
log = logging.getLogger(__name__)


def background(tasks: BackgroundTasks, user: User, kind: str, title: str, work, item_type: str | None = None, item_id=None,
               details: dict | None = None) -> dict:
    """Puts work on the user's list under **Background work** in the menu and runs it after the answer has gone out.

    ``tasks`` is the endpoint's ``BackgroundTasks`` parameter. ``work(db, job_id)`` does the work on its own database
    session, which is committed for it, and may return a small dictionary as the result (a count, an id). For long work
    call core's ``job_progress(db, job_id, done, total)`` and commit now and then. The endpoint returns what this returns.
    ``details`` is what the app itself wants to remember with the work; core keeps it on the job and no list shows it.
    """
    with Session(settings.engine()) as db:
        job_id = start_job(db, kind, title, user.user_name, item_type, item_id, details)
        db.commit()
    tasks.add_task(_run, job_id, work)
    return {"job": job_id}


def _run(job_id: int, work) -> None:
    with Session(settings.engine()) as db:
        if not take_job(db, job_id):  # cancelled while it waited
            return
        db.commit()
        try:
            result = work(db, job_id)
            finish_job(db, job_id, result if isinstance(result, dict) else None)
        except Exception as error:
            db.rollback()
            log.exception("Background work %s failed", job_id)
            finish_job(db, job_id, message=str(error) if isinstance(error, CoreError) else "It failed. The details are in the log.")
        db.commit()


@api.get("/jobs")
def jobs(user: User = Depends(logged_in)):
    """The user's own background work, newest first."""
    with Session(settings.engine()) as db:
        sweep_jobs(db, settings.core_settings())  # work that died with the app is shown as timed out
        db.commit()
        return {"jobs": [{"id": one.id, "title": one.title, "status": one.status, "message": one.message, "done": one.done,
                          "total": one.total, "result": one.result, "when": settings.utc(one.created_at)}
                         for one in list_jobs(db, user.user_name)]}


@api.post("/jobs/{job_id}/cancel")
def cancel(job_id: int, user: User = Depends(logged_in)):
    with Session(settings.engine()) as db:
        try:
            if get_job(db, job_id).user_name != user.user_name:
                raise HTTPException(404, "This job is not on your list.")
            cancel_job(db, job_id, user.user_name)
        except CoreError as error:
            raise HTTPException(400, str(error))
        db.commit()
    return {"ok": True}
