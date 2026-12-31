"""The one place that reads the settings. Everything else asks here."""

import datetime
import functools
import json
import os
import pathlib

from dotenv import load_dotenv
from sqlalchemy import create_engine
from wekalp_core.settings import CoreSettings, EncryptionSettings, EngineSettings, LoginSettings, StorageSettings

TOP = pathlib.Path(__file__).parents[2]
load_dotenv(TOP / ".env")


def project() -> dict:
    return json.loads((TOP / "project.json").read_text())


def solution_name() -> str:
    return project()["name"]


def database_name() -> str:
    """<solution>_dev, or <solution>_test while the tests run."""
    return f"{solution_name()}_{'test' if os.environ.get('APP_ENV') == 'test' else 'dev'}"


def database_url() -> str:
    server = os.environ.get("DATABASE_URL", "").strip().rstrip("/")
    if server:
        return f"{server}/{database_name()}"
    (TOP / "data").mkdir(exist_ok=True)
    return f"sqlite:///{(TOP / 'data' / (database_name() + '.db')).as_posix()}"  # one machine only


@functools.cache
def engine():
    return create_engine(database_url())


@functools.cache
def core_settings() -> CoreSettings:
    """What core's components take as ``settings``."""
    env = lambda name: os.environ.get(name, "").strip() or None
    root = env("STORAGE_ROOT") or str(TOP / "data" / "storage" / database_name())
    if not root.rstrip("/\\").endswith("_test") and os.environ.get("APP_ENV") == "test":
        root = f"{root.rstrip('/')}/{database_name()}"  # the tests never share a storage folder with the app, whatever .env says
    return CoreSettings(
        storage=StorageSettings(kind=env("STORAGE_KIND") or "local", root=root, bucket=env("STORAGE_BUCKET"),
                                region=env("STORAGE_REGION"), access_key=env("STORAGE_ACCESS_KEY"),
                                secret_key=env("STORAGE_SECRET_KEY")),
        encryption=EncryptionSettings(key_source="direct", key=env("ENCRYPTION_KEY")),
        login=LoginSettings(secret_key=env("LOGIN_SECRET_KEY")),
        engine=EngineSettings(memory_limit="2GB"),  # what one load, download or query may hold in memory; more goes to temporary files
    )


def utc(when: datetime.datetime) -> str:
    """A stored time for a screen, with its zone, so the screen shows it in the viewer's own time. Stored times are UTC.
    Every time that goes to a screen goes through here: without the zone the browser shows it hours off."""
    return (when if when.tzinfo else when.replace(tzinfo=datetime.timezone.utc)).isoformat()
