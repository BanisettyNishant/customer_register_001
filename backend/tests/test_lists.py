import uuid

import pytest
from fastapi.testclient import TestClient

from app import access, lists_api
from app.main import app

LIST = "starter_test_list"


def test_the_lists_screen_is_hidden_until_the_app_names_a_list(client, monkeypatch):
    if access.LISTS:  # this app has lists: then the screen is there
        assert client.get("/api/me").json()["screens"]["lists"] == "Lists"
        return
    assert "lists" not in client.get("/api/me").json()["screens"]
    # and its addresses are closed, also to an admin
    assert client.get("/api/lists").status_code == 403 and client.get(f"/api/lists/{LIST}").status_code == 403
    assert client.post(f"/api/lists/{LIST}", json={"code": "A", "label": "A"}).status_code == 403
    assert client.put(f"/api/lists/{LIST}/A", json={"active": False}).status_code == 403


@pytest.fixture
def one_list(monkeypatch):
    """The app names one more list, as a line in LISTS of access.py does."""
    monkeypatch.setattr(access, "LISTS", {**access.LISTS, LIST: {"ATM": "Cash machine", "CARD": "Card"}})
    monkeypatch.setitem(access.SCREENS, "lists", "Lists")
    access.set_up()
    lists_api.set_up()


def test_values_of_a_list_are_added_changed_and_switched(client, one_list):
    address = f"/api/lists/{LIST}"
    assert client.get("/api/me").json()["screens"]["lists"] == "Lists" and LIST in client.get("/api/lists").json()["lists"]
    code = f"C{uuid.uuid4().hex[:8]}"
    assert client.post(address, json={"code": code, "label": "New"}).json()["active"] is True
    assert client.post(address, json={"code": code, "label": "Again"}).status_code == 400  # the code is taken
    assert client.post("/api/lists/no_such_list", json={"code": "A", "label": "A"}).status_code == 404  # the screen makes no list
    assert client.put(f"{address}/{code}", json={"label": "Renamed", "active": False}).json()["active"] is False
    values = {one["code"]: one for one in client.get(address).json()["values"]}
    assert values["ATM"] == {"code": "ATM", "label": "Cash machine", "order": 1, "active": True}
    assert (values[code]["label"], values[code]["active"]) == ("Renamed", False)  # switched off, never deleted
    assert client.put(f"{address}/{code}", json={"active": True}).json()["active"] is True
    assert client.put(f"{address}/NOPE", json={"label": "x"}).status_code == 400

    seen = client.get("/api/audit", params={"action": "list_value_off"}).json()["records"]
    assert seen and seen[0]["who"] == "administrator" and seen[0]["item_id"] == LIST


def test_the_lists_are_closed_to_nobody_logged_in_and_to_a_role_without_the_screen(client, anonymous, one_list):
    name, role = f"user_{uuid.uuid4().hex[:8]}", f"role_{uuid.uuid4().hex[:8]}"
    client.put("/api/roles", json={"name": role, "screens": []})
    temporary = client.post("/api/users", json={"user_name": name, "roles": [role]}).json()["temporary_password"]
    person = TestClient(app)
    person.post("/api/login", json={"user_name": name, "password": temporary})
    assert person.post("/api/change-password", json={"old_password": temporary, "new_password": "my-own-secret"}).status_code == 200
    for who, refusal in ((anonymous, 401), (person, 403)):
        assert who.get("/api/lists").status_code == refusal and who.get(f"/api/lists/{LIST}").status_code == refusal
        assert who.post(f"/api/lists/{LIST}", json={"code": "X", "label": "X"}).status_code == refusal
        assert who.put(f"/api/lists/{LIST}/ATM", json={"active": False}).status_code == refusal
    assert client.get(f"/api/lists/{LIST}").json()["values"][0]["active"] is True  # nothing was changed

    client.put("/api/roles", json={"name": role, "screens": ["lists"]})
    assert person.get(f"/api/lists/{LIST}").status_code == 200  # the role now holds the screen
