import uuid

from fastapi.testclient import TestClient

from app.main import app


def test_nobody_logged_in_is_refused(anonymous):
    assert anonymous.get("/api/me").status_code == 401
    assert anonymous.get("/api/users").status_code == 401
    wrong = anonymous.post("/api/login", json={"user_name": "nobody", "password": "nothing"})
    assert wrong.status_code == 401 and wrong.json()["detail"] == "Wrong user name or password."


def test_the_admin_sees_every_screen(client):
    """The starter's own screens are there. An app adds its own screens, so only these two are named."""
    from app import access
    me = client.get("/api/me").json()
    assert "admin" in me["roles"] and me["screens"] == access.SCREENS
    assert me["screens"]["users"] == "Users" and me["screens"]["audit"] == "Audit"


def test_a_new_user_changes_the_password_and_sees_only_granted_screens(client):
    name, role = f"user_{uuid.uuid4().hex[:8]}", f"role_{uuid.uuid4().hex[:8]}"
    assert client.put("/api/roles", json={"name": role, "screens": []}).status_code == 200
    temporary = client.post("/api/users", json={"user_name": name, "roles": [role]}).json()["temporary_password"]
    assert client.post("/api/users", json={"user_name": name}).status_code == 400  # the name is taken

    person = TestClient(app)
    assert person.post("/api/login", json={"user_name": name, "password": temporary}).json() == {"must_change_password": True}
    assert person.get("/api/me").json()["screens"] == {} and person.get("/api/users").status_code == 403
    short = person.post("/api/change-password", json={"old_password": temporary, "new_password": "short"})
    assert short.status_code == 400 and "8 characters" in short.json()["detail"]
    assert person.post("/api/change-password", json={"old_password": temporary, "new_password": "my-own-secret"}).status_code == 200
    assert person.get("/api/me").json()["must_change_password"] is False
    assert person.get("/api/users").status_code == 403  # the role may not open Users

    client.put("/api/roles", json={"name": role, "screens": ["users", "no such screen"]})
    assert person.get("/api/me").json()["screens"] == {"users": "Users"} and person.get("/api/users").status_code == 200
    listed = client.get("/api/users").json()
    assert {"name": role, "users": 1, "screens": ["users"], "actions": []} in listed["roles"]
    assert listed["admin_keeps"] == ["users"]
    user_id = next(user["id"] for user in listed["users"] if user["user_name"] == name)

    client.put("/api/roles", json={"name": role, "screens": []})
    assert person.get("/api/users").status_code == 403
    assert client.patch(f"/api/users/{user_id}", json={"roles": [], "is_enabled": False}).status_code == 200
    assert person.get("/api/me").status_code == 401  # a disabled user is out at once
    client.patch(f"/api/users/{user_id}", json={"is_enabled": True})
    again = client.post(f"/api/users/{user_id}/reset").json()["temporary_password"]
    assert person.post("/api/login", json={"user_name": name, "password": again}).json() == {"must_change_password": True}
    person.post("/api/logout")
    assert person.get("/api/me").status_code == 401

    # everything above is in the audit trail, with who did it, and only for those who may open Audit
    assert person.get("/api/audit").status_code == 401
    trail = client.get("/api/audit", params={"who": "administrator", "action": "user_add"}).json()
    assert name in [one["item_id"] for one in trail["records"]] and "administrator" in trail["users"]
    mine = [one["action"] for one in client.get("/api/audit", params={"who": name}).json()["records"]]
    assert {"login", "password_change"} <= set(mine)
    assert client.get("/api/audit", params={"date_to": "2000-01-01"}).json()["records"] == []


def test_an_action_needs_a_role_that_may_do_it(client, anonymous, monkeypatch):
    from fastapi import Depends
    from app import access
    from app.main import app
    monkeypatch.setitem(access.ACTIONS, "lock_date", "Lock a date")
    access.set_up()  # what a start of the app does: the admin role gets the new action ticked

    @app.post("/api/test-lock")
    def lock(user=Depends(access.allowed("users", "lock_date"))):
        return {"by": user.user_name}

    role, name = f"locker_{uuid.uuid4().hex[:6]}", f"lena_{uuid.uuid4().hex[:6]}"
    client.put("/api/roles", json={"name": role, "screens": ["users"]})
    temporary = client.post("/api/users", json={"user_name": name, "roles": [role]}).json()["temporary_password"]
    anonymous.post("/api/login", json={"user_name": name, "password": temporary})
    anonymous.post("/api/change-password", json={"old_password": temporary, "new_password": "my-own-secret"})
    assert client.post("/api/test-lock").json() == {"by": "administrator"}  # the admin role starts with every action
    refused = anonymous.post("/api/test-lock")
    assert refused.status_code == 403 and "lock a date" in refused.json()["detail"]
    client.put("/api/roles", json={"name": role, "actions": ["lock_date", "no such action"]})  # screens stay as they are
    assert anonymous.get("/api/me").json()["actions"] == ["lock_date"] and anonymous.post("/api/test-lock").status_code == 200
    assert client.get("/api/users").json()["actions"]["lock_date"] == "Lock a date"

    # an administrator may take an action from the admin role, and never the Users screen
    mine = [name for name in access.ACTIONS if name != "lock_date"]
    assert client.put("/api/roles", json={"name": "admin", "actions": mine}).status_code == 200
    assert client.post("/api/test-lock").status_code == 403
    assert client.put("/api/roles", json={"name": "admin", "screens": []}).status_code == 400
    assert client.get("/api/users").status_code == 200


def test_data_access_is_granted_per_role_and_limits_what_a_user_sees(client, monkeypatch):
    from sqlalchemy.orm import Session
    from wekalp_core import users as core
    from wekalp_core.common.filters import Filter

    import pytest
    TABLE = "starter_test_table"  # a name no app uses
    from app import access, settings
    monkeypatch.setattr(access, "DATA", {TABLE: {"title": "Loans", "columns": ["loan", "branch", "salary"]}})
    role = f"pune_{uuid.uuid4().hex[:6]}"
    client.put("/api/roles", json={"name": role, "screens": []})
    with Session(settings.engine()) as db:
        admin = next(user for user in core.list_users(db) if user.user_name == "administrator")
    with pytest.raises(Exception) as closed:  # a table named in DATA is limited from the start
        access.data_access(admin, TABLE)
    assert closed.value.status_code == 403
    grant = {"table": TABLE, "role": role, "columns": ["loan", "branch"], "rows": [["branch", "=", "Pune"]], "masked": ["salary"]}
    assert client.post("/api/data-grants", json=grant).status_code == 200
    assert client.post("/api/data-grants", json={**grant, "columns": ["pay"]}).status_code == 400  # not a column of the table
    assert client.post("/api/data-grants", json={**grant, "table": "other"}).status_code == 400
    listed = client.get("/api/users").json()
    assert listed["data"] == access.DATA
    (made,) = [one for one in listed["grants"] if one["role"] == role]
    assert (made["columns"], made["rows"]) == (["branch", "loan"], [["branch", "=", "Pune"]])
    with pytest.raises(Exception) as refused:  # the table has grants now, and the admin role has none
        access.data_access(admin, TABLE)
    assert refused.value.status_code == 403
    with Session(settings.engine()) as db:
        officer = core.assign_role(db, admin.id, role)
        db.rollback()
    assert access.data_access(officer, TABLE).grants == ((("branch", "loan"), (Filter("branch", "=", "Pune"),), ("salary",)),)
    assert client.delete(f"/api/data-grants/{made['id']}").status_code == 200
    with pytest.raises(Exception):  # removing the last grant opens nothing
        access.data_access(admin, TABLE)


def test_a_wrong_column_in_a_data_access_is_refused_and_a_saved_one_is_marked(client, monkeypatch):
    from sqlalchemy.orm import Session
    from wekalp_core.data_access import grant_data
    from wekalp_core.definition_versions import save_definition
    from app import access, settings
    table = f"starter_test_{uuid.uuid4().hex[:6]}"
    monkeypatch.setitem(access.DATA, table, {"title": "Cards", "columns": ["id", "card", "crad"], "definition": ("source", table)})
    grant = lambda **more: client.post("/api/data-grants", json={"table": table, "role": "admin", **more})
    # no definition is saved yet: the columns of DATA are the known ones
    refused = grant(masked=["cards"])
    assert refused.status_code == 400 and refused.json()["detail"] == f"{table} has no column 'cards'. Its columns: id, card, crad."
    with Session(settings.engine()) as db:
        save_definition(db, "source", table, {"columns": ["id", "old_card"]}, "2026-01-01")
        save_definition(db, "source", table, {"columns": ["id", "card"]}, "2026-02-01")
        grant_data(db, table, role="admin", masked=["crad"])  # as an app's starting data gives it: nothing is refused there
        db.commit()
    assert "has no column 'crad'. Its columns: id, old_card, card." in grant(masked=["crad"]).json()["detail"]
    assert grant(masked=["old_card"]).status_code == 200  # a column of an earlier version
    marked = [(one["masked"], one["unmatched"]) for one in client.get("/api/users").json()["grants"] if one["table_name"] == table]
    assert marked == [(["crad"], ["crad"]), (["old_card"], [])]
    for one in client.get("/api/users").json()["grants"]:
        if one["table_name"] == table:
            client.delete(f"/api/data-grants/{one['id']}")
