import datetime

from fastapi import BackgroundTasks, Depends
from sqlalchemy import update
from sqlalchemy.orm import Session
from wekalp_core.jobs import list_jobs
from wekalp_core.tables.definitions import core_timers
from wekalp_core.users import User

from app import settings, timers
from app.access import logged_in
from app.main import app

NAME = "starter_test_count"  # a name no app uses, so the app's own timers and their runs do not disturb this test


@app.post("/api/test-run-by-hand")
def run_by_hand(tasks: BackgroundTasks, user: User = Depends(logged_in)):
    return timers.by_hand(tasks, user, NAME)


def test_a_due_timer_runs_once_and_a_user_starts_it_by_hand_in_the_background(client, monkeypatch):
    ran = []
    monkeypatch.setattr(timers, "TIMERS", {NAME: {"title": "Count the rows", "every_minutes": 15, "work": lambda db: ran.append(1) or {"rows": 2}}})
    timers.set_up()
    assert timers.tick() == []  # not due yet
    with Session(settings.engine()) as db:  # the app was down and missed many runs
        db.execute(update(core_timers).where(core_timers.c.name == NAME).values(next_due=datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)))
        db.commit()
    assert timers.tick() == [NAME] and timers.tick() == [] and ran == [1]
    job = client.post("/api/test-run-by-hand").json()["job"]
    assert ran == [1, 1] and [one["title"] for one in client.get("/api/jobs").json()["jobs"] if one["id"] == job] == ["Count the rows"]
    with Session(settings.engine()) as db:
        assert [(one.status, one.result, one.user_name) for one in list_jobs(db, kind="timer", item_type="timer", item_id=NAME)] == [
            ("completed", {"rows": 2}, "administrator"), ("completed", {"rows": 2}, None)]
