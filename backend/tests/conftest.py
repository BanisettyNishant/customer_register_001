"""The tests run on their own database and storage folder (<solution>_test), never on what the screens show."""

import os

os.environ["APP_ENV"] = "test"  # before the app is imported

import json
import shutil

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import MetaData

from app import settings
from app.main import app
from app.prepare import create_database, prepare


ADMIN, PASSWORD = "administrator", "test-password-1"


def pytest_configure(config):
    config.addinivalue_line("markers", "case(type, *rows): a test case of the test document, see TESTING.md")


def pytest_collection_modifyitems(items):
    """The type, the requirement rows and the words of a test case travel with its result, for the test document."""
    for item in items:
        for mark in item.iter_markers("case"):
            item.user_properties.append(("case", json.dumps([mark.args[0], mark.args[1:], item.function.__doc__ or ""])))


@pytest.fixture(scope="session")
def anonymous():
    """Nobody is logged in. Every test run starts from an empty test database and an empty test storage folder."""
    storage = settings.core_settings().storage
    assert settings.database_name().endswith("_test") and storage.root.rstrip("/\\").endswith("_test"), "not the test database and test storage: nothing is emptied"
    create_database()
    old = MetaData()
    old.reflect(settings.engine())
    old.drop_all(settings.engine())
    if storage.kind == "local":
        shutil.rmtree(storage.root, ignore_errors=True)
    prepare()
    return TestClient(app)


@pytest.fixture(scope="session")
def client(anonymous):
    """Logged in as an admin, who starts with every screen and action."""
    from sqlalchemy.orm import Session
    from wekalp_core import users

    with Session(settings.engine()) as db:
        if ADMIN not in [user.user_name for user in users.list_users(db)]:
            made = users.create_user(db, settings.core_settings(), ADMIN, PASSWORD, must_change_password=False)
            users.assign_role(db, made.id, users.ADMIN_ROLE)
            db.commit()
    logged_in = TestClient(app)
    assert logged_in.post("/api/login", json={"user_name": ADMIN, "password": PASSWORD}).status_code == 200
    return logged_in
