from sqlalchemy.orm import Session

from app import notify, settings


def test_a_user_finds_the_message_under_the_bell_and_marks_it_read(client, anonymous, monkeypatch):
    monkeypatch.setattr(notify, "EVENTS", {})  # whatever events the app itself has
    assert client.get("/api/notifications").json()["on"] is False  # no event: no bell
    before = len(client.get("/api/notifications").json()["messages"])
    monkeypatch.setattr(notify, "EVENTS", {"starter_test_event": {"title": "The file {name} arrived", "to_users": ["administrator"]}})
    notify.set_up()
    with Session(settings.engine()) as db:
        assert notify.tell(db, "starter_test_event", {"name": "sales.csv"}, "file", 7) == 1
        assert notify.tell(db, "not_an_event") == 0  # never fails the work
        assert notify.tell(db, "starter_test_event", {"name": "other.csv"}, only=[]) == 0  # kept to nobody
        db.commit()
    answer = client.get("/api/notifications").json()
    assert (answer["on"], answer["unread"]) == (True, 1)
    assert len(answer["messages"]) == before + 1 and [(one["title"], one["item_type"], one["item_id"], one["read"]) for one in answer["messages"][:1]] == [
        ("The file sales.csv arrived", "file", "7", False)]
    assert client.post("/api/notifications/read").status_code == 200
    assert client.get("/api/notifications").json()["unread"] == 0
    assert anonymous.get("/api/notifications").status_code == 401
