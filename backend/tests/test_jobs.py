from fastapi import BackgroundTasks, Depends
from wekalp_core.jobs import job_progress, start_job
from wekalp_core.users import User

from app import settings
from app.access import logged_in
from app.jobs import background
from app.main import app


@app.post("/api/test-work")
def count_rows(tasks: BackgroundTasks, fail: bool = False, user: User = Depends(logged_in)):
    def work(db, job_id):
        job_progress(db, job_id, 1, 2)
        if fail:
            raise ValueError("secret detail")
        return {"rows": 2}
    return background(tasks, user, "test", "Count the rows", work)


def test_background_work_shows_on_the_users_own_list_with_its_status(client, anonymous):
    done = client.post("/api/test-work").json()["job"]
    failed = client.post("/api/test-work?fail=true").json()["job"]
    listed = {one["id"]: one for one in client.get("/api/jobs").json()["jobs"]}
    assert (listed[done]["status"], listed[done]["result"], listed[done]["title"]) == ("completed", {"rows": 2}, "Count the rows")
    assert listed[failed]["status"] == "failed" and "secret" not in listed[failed]["message"]
    assert anonymous.get("/api/jobs").status_code == 401


def test_waiting_work_can_be_cancelled_by_its_owner_only(client):
    from sqlalchemy.orm import Session
    with Session(settings.engine()) as db:
        mine, other = start_job(db, "test", "Waiting", "administrator"), start_job(db, "test", "Not mine", "someone_else")
        db.commit()
    assert client.post(f"/api/jobs/{other}/cancel").status_code == 404
    assert client.post(f"/api/jobs/{mine}/cancel").status_code == 200
    assert client.post(f"/api/jobs/{mine}/cancel").status_code == 400  # it no longer waits
    assert [one["status"] for one in client.get("/api/jobs").json()["jobs"] if one["id"] == mine] == ["cancelled"]
