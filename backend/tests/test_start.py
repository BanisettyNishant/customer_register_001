"""The app's start takes in what the code gained since setup, and never brings back what an administrator took away."""

import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from wekalp_core.data_access import grant_data, list_grants

from app import access, main, prepare, settings

TABLE, ROLE, LATER = "starter_start_table", "starter_start_role", "starter_later_role"  # names no app uses


def start():
    with TestClient(main.app):  # runs the app's real start-up, as `python flywheel.py run` does
        pass


# The ways an app writes the first data access in its starting data. Each must be right as written.
def every_role_that_has_none(db, table, roles):
    granted = {grant.role for grant in list_grants(db, table)}
    for role in roles:
        if role not in granted:
            grant_data(db, table, role=role, masked=["branch"], granted_by="setup")


def a_table_that_has_none(db, table, roles):
    if list_grants(db, table):
        return
    for role in roles:
        grant_data(db, table, role=role, rows=[("branch", "=", "Pune")], granted_by="setup")


def plainly(db, table, roles):
    for role in roles:
        grant_data(db, table, role=role, granted_by="setup")


@pytest.mark.parametrize("written", [every_role_that_has_none, a_table_that_has_none, plainly])
def test_what_the_code_gained_after_setup_works_and_what_an_admin_took_away_stays_away(client, monkeypatch, written):
    table, role, later = (f"{name}_{written.__name__}" for name in (TABLE, ROLE, LATER))
    roles = [role]
    # After setup the code gains a table with limited data, a role, and starting data that gives the role its access.
    monkeypatch.setitem(access.DATA, table, {"title": "Loans", "columns": ["loan", "branch"]})
    monkeypatch.setitem(access.ROLES, role, {"description": "Sees loans", "screens": ["users"]})
    monkeypatch.setattr(prepare, "starting_data", lambda db: written(db, table, roles))

    def grants():
        seen = client.get("/api/users").json()
        return [one for one in seen["grants"] if one["table_name"] == table]

    assert grants() == [] and role not in [one["name"] for one in client.get("/api/users").json()["roles"]]  # not there yet
    start()
    (first,) = grants()
    assert first["role"] == role and role in [one["name"] for one in client.get("/api/users").json()["roles"]]
    start()
    assert grants() == [first]  # a second start adds nothing twice
    # An administrator takes the access away on the Users screen: the table has no grant left, and none comes back.
    assert client.delete(f"/api/data-grants/{first['id']}").status_code == 200
    start()
    assert grants() == []
    # What the administrator gives instead stays as given.
    assert client.post("/api/data-grants", json={"table": table, "role": role, "columns": ["loan"]}).status_code == 200
    start()
    (own,) = grants()
    assert own["columns"] == ["loan"] and own["rows"] is None and own["masked"] is None
    # A role the code names later gets its first access to the same table, unless the app's own condition leaves it out.
    monkeypatch.setitem(access.ROLES, later, {"description": "Sees loans too", "screens": []})
    roles.append(later)
    start()
    assert [one["role"] for one in grants()] == ([role] if written is a_table_that_has_none else [role, later])
    # The last grant is taken away. Written the second way, the table is now empty and the app gives again: only the
    # later role gets something, its first access. The first role had its one time.
    assert client.delete(f"/api/data-grants/{grants()[-1]['id']}").status_code == 200
    start()
    assert [one["role"] for one in grants()] == ([later] if written is a_table_that_has_none else [role])


def test_the_apps_own_starting_data_brings_back_no_access_an_admin_took_away(client):
    """Runs the starting data the app really has: every data access is taken away, the app starts, none is back."""
    start()
    with Session(settings.engine()) as db:
        before = list_grants(db)
    try:
        for one in before:
            assert client.delete(f"/api/data-grants/{one.id}").status_code == 200
        start()
        assert client.get("/api/users").json()["grants"] == []
    finally:  # the other tests get the access back
        with Session(settings.engine()) as db:
            for one in before:
                grant_data(db, one.table_name, one.role, one.user_name, one.columns, one.rows, one.created_by, one.masked)
            db.commit()


def test_a_mistake_in_the_starting_data_stops_the_start_and_says_where(client, monkeypatch, caplog):
    def starting_data(db):
        grant_data(db, TABLE, role="admin", granted_by="setup")  # saved by nobody: the start is given up as a whole
        grant_data(db, TABLE, role="a_role_that_does_not_exist", granted_by="setup")
    monkeypatch.setattr(prepare, "starting_data", starting_data)
    with caplog.at_level(logging.ERROR, logger="app"), pytest.raises(Exception, match="There is no role"):
        start()
    assert "starting_data in backend/app/prepare.py failed. DataAccessError: There is no role 'a_role_that_does_not_exist'." in caplog.text
    assert TABLE not in [one["table_name"] for one in client.get("/api/users").json()["grants"]]
