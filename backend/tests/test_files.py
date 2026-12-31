import io

import pytest
from fastapi import HTTPException, UploadFile
from wekalp_core.download import download_rows

from app import send, settings


def test_an_upload_lands_in_the_storage_and_a_wrong_type_is_refused(client):
    path = send.receive(UploadFile(io.BytesIO(b"name,amount\nA,1\n"), filename="Sales March.csv"))
    assert path.startswith(settings.core_settings().storage.upload_folder) and path.endswith(".csv")
    with pytest.raises(HTTPException) as refused:
        send.receive(UploadFile(io.BytesIO(b"hello"), filename="run.exe"))
    assert refused.value.status_code == 400


def test_a_download_shows_on_the_users_own_list_and_is_fetched_by_its_id(client, anonymous):
    me = type("Someone", (), {"user_name": "administrator"})()
    rows = [{"name": "A", "amount": 1}, {"name": "B", "amount": 2}]
    made = send.tracked(me, "Sales of March", lambda db: download_rows(
        rows, ["name", "amount"], settings.core_settings(), "csv", db=db, downloaded_by="administrator"))
    listed = client.get("/api/downloads").json()["downloads"][0]
    assert listed["id"] == made["id"] and (listed["title"], listed["status"], listed["rows"]) == ("Sales of March", "ready", 2)
    assert b"A,1" in client.get(f"/api/downloads/{made['id']}/file").content

    def fails(db):
        raise ValueError("no")
    with pytest.raises(ValueError):
        send.tracked(me, "Broken", fails)
    assert client.get("/api/downloads").json()["downloads"][0]["status"] == "failed"
    anonymous.post("/api/logout")
    assert anonymous.get("/api/downloads").status_code == 401


def test_the_tests_never_use_the_apps_own_storage(monkeypatch, tmp_path):
    """Also when a storage folder is set in .env, a test run has its own folder, and only that one is emptied."""
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path / "real-data"))
    settings.core_settings.cache_clear()
    try:
        assert settings.core_settings().storage.root.endswith(f"real-data/{settings.database_name()}")
    finally:
        monkeypatch.undo()
        settings.core_settings.cache_clear()


def test_the_history_of_a_definition_shows_its_versions_and_never_the_content(client, anonymous):
    from sqlalchemy.orm import Session
    from wekalp_core.definition_versions import save_definition
    with Session(settings.engine()) as db:
        save_definition(db, "rates", "interest", {"rate": "7.5"}, "2026-01-01", created_by="administrator")
        save_definition(db, "rates", "interest", {"rate": "8.0"}, "2026-04-01", "Raised in April", "administrator")
        db.commit()
    answer = client.get("/api/definitions/rates/interest/history")
    assert [(one["version"], one["effective_date"], one["note"], one["by"]) for one in answer.json()["versions"]] == [
        (2, "2026-04-01", "Raised in April", "administrator"), (1, "2026-01-01", None, "administrator")]
    assert "rate" not in answer.text and client.get("/api/definitions/rates/none/history").json() == {"versions": []}
    assert anonymous.get("/api/definitions/rates/interest/history").status_code == 401
