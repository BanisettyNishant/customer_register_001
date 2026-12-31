import uuid

import pytest

from app import access


def test_the_holidays_screen_is_hidden_until_it_is_switched_on(client):
    if access.CALENDARS:  # this app switched the calendars on: then the screen is there
        assert client.get("/api/me").json()["screens"]["holidays"] == "Holidays"
        return
    assert "holidays" not in client.get("/api/me").json()["screens"]
    assert client.get("/api/calendars").status_code == 403


@pytest.fixture
def switched_on():
    if access.CALENDARS:
        yield
        return
    access.SCREENS["holidays"] = "Holidays"  # what CALENDARS = True does
    access.set_up()
    yield
    del access.SCREENS["holidays"]


def test_calendar_and_special_days(client, anonymous, switched_on):
    name = f"cal {uuid.uuid4().hex[:8]}"
    assert anonymous.get("/api/calendars").status_code == 401
    assert client.get("/api/me").json()["screens"]["holidays"] == "Holidays"
    assert client.post("/api/calendars", json={"name": name}).json()["weekend_days"] == [6, 7]
    assert client.post("/api/calendars", json={"name": name}).status_code == 400  # the name is taken
    assert name in [one["name"] for one in client.get("/api/calendars").json()["calendars"]]

    days = f"/api/calendars/{name}/days"
    assert client.put(days, json={"day": "2026-01-26", "label": "Republic Day"}).status_code == 200
    assert client.put(days, json={"day": "2026-01-24", "kind": "festival"}).status_code == 400
    assert client.get(days, params={"year": 2026}).json()["days"] == [{"day": "2026-01-26", "kind": "holiday", "label": "Republic Day"}]
    assert client.get(days, params={"year": 2027}).json()["days"] == []
    assert client.delete(f"{days}/2026-01-26").json() == {"removed": True}

    seen = client.get("/api/audit", params={"action": "calendar_day_set"}).json()["records"]
    assert seen and seen[0]["who"] == "administrator" and seen[0]["item_id"] == name
