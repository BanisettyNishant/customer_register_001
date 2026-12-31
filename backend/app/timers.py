"""Work that runs by itself at a set time. Name it in ``TIMERS``; the app starts it when it is due."""

import asyncio
import logging
import threading

from fastapi import BackgroundTasks, HTTPException
from sqlalchemy.orm import Session
from wekalp_core import timers
from wekalp_core.calendars import working_days
from wekalp_core.jobs import list_jobs, start_job

from . import accounts, notify, settings
from .jobs import _run

log = logging.getLogger(__name__)

# The app's timers: a title, the times, and ``work(db)``, which does the work on its own database session.
# "renewals": {"title": "Find the renewals that fall due", "daily_at": "02:00", "time_zone": "Asia/Kolkata", "work": find_renewals}
# "close_old": {"title": "Close old complaints", "every_minutes": 15, "working_days_only": True, "work": close_old}
# "month_run": {"title": "Work out the month", "daily_at": "06:00", "time_zone": "Asia/Kolkata", "month_working_day": 3, "work": month_run}
# The work must do no harm when it runs twice. After the app was down, a missed timer runs once.
TIMERS: dict[str, dict] = {
    "old_uploads": {"title": "Remove uploaded files that are no longer needed", "every_minutes": 15, "work": accounts.remove_old_uploads},
}

# The calendar (its name on the Holidays screen) that says what a working day is for ``working_days_only``. None: Monday to Friday.
CALENDAR: str | None = None


def set_up() -> None:
    """Tells core the timers above. Runs at setup and at every start."""
    with Session(settings.engine()) as db:
        rules = {name: {key: value for key, value in one.items() if key != "work"} for name, one in TIMERS.items()}
        timers.set_up_timers(db, rules, working_days(db, CALENDAR))
        db.commit()


def start(name: str, by: str | None = None) -> int:
    """Runs one timer's work now, as a line on the list of background work (kind "timer"). Returns the job's id."""
    with Session(settings.engine()) as db:
        job_id = start_job(db, "timer", TIMERS[name]["title"], by, "timer", name)
        db.commit()
    _run(job_id, lambda db, job_id: TIMERS[name]["work"](db))
    return job_id


def by_hand(tasks: BackgroundTasks, user, name: str) -> dict:
    """A user starts a timer's work now. It runs after the answer has gone out and shows on that user's list under
    **Background work**. ``tasks`` is the endpoint's ``BackgroundTasks`` parameter; the endpoint returns what this returns."""
    with Session(settings.engine()) as db:
        if list_jobs(db, kind="timer", statuses=("queued", "running"), item_type="timer", item_id=name, limit=1):
            raise HTTPException(400, "This work is running already. Wait until it has finished.")
        timers.run_now(db, name, user.user_name)
        job_id = start_job(db, "timer", TIMERS[name]["title"], user.user_name, "timer", name)
        db.commit()
    tasks.add_task(_run, job_id, lambda db, job_id: TIMERS[name]["work"](db))
    return {"job": job_id}


def tick(wait: bool = True) -> list[str]:
    """Starts every timer that is due and gives their names. A timer whose last run still works is left out this time.
    The app calls it once a minute and does not wait for the work; a test calls it itself and waits."""
    with Session(settings.engine()) as db:
        due = [name for name in timers.due_timers(db, working_days(db, CALENDAR))
               if name in TIMERS and not list_jobs(db, kind="timer", statuses=("queued", "running"), item_type="timer", item_id=name, limit=1)]
        db.commit()
    for name in due:  # each on its own thread, so long work never holds up the other timers
        thread = threading.Thread(target=start, args=(name,), daemon=True)
        thread.start()
        if wait:
            thread.join()
    return due


async def ticking() -> None:
    """The app's clock: once a minute, for as long as the app runs, it starts the due timers and sends the waiting emails."""
    while True:
        for work in (lambda: tick(wait=False), notify.send_emails):
            try:
                await asyncio.to_thread(work)
            except Exception:
                log.exception("The app's clock could not do its work")
        await asyncio.sleep(60)
