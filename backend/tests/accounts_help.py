"""What the test cases of the customer accounts share: files, people and the way to a result. Holds no test itself."""

import datetime
import pathlib

import duckdb
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from wekalp_core import users
from wekalp_core.data_access import grant_data, list_grants

from app import settings
from app.main import app

COLUMNS = ["Account number", "Customer name", "Branch code", "Account type", "Opened on", "Balance", "Mobile", "Status"]
HEADER = ",".join(COLUMNS)
ASHA = "0012345678,Asha Rao,BR001,Savings,05-01-2020,1500.50,9876543210,Active"
RAVI = "1234567890,Ravi Shah,BR002,Current,17-08-2021,2500000.00,9811112222,Dormant"  # the one warning
MEENA = "2234567890,Meena Iyer,BR002,Fixed deposit,01-02-2022,1000000.00,9822223333,Dormant"  # exactly 10,00,000: no warning
KIRAN = "3334567890,Kiran Das,BR003,Savings,05-01-2020,1.00,9000000001,Active"
GOOD = [ASHA, RAVI, MEENA]
MOBILES = ["9876543210", "9811112222", "9822223333"]


def row(**other) -> str:
    """A correct line of a file, with some of its values changed: row(Balance="-1")."""
    return ",".join((dict(zip(COLUMNS, KIRAN.split(","))) | {key.replace("_", " "): value for key, value in other.items()}).values())


def written(day: datetime.date) -> str:
    return day.strftime("%d-%m-%Y")


def as_csv(lines, header=HEADER) -> bytes:
    return "\n".join([header, *lines]).encode()


def as_excel(folder, lines, real_dates=False) -> bytes:
    """The same lines as an Excel file. ``real_dates``: the opening date is a date cell, the balance a number cell."""
    path = (folder / "file.xlsx").as_posix()
    cells = ", ".join("(" + ", ".join("'" + value + "'" for value in line.split(",")) + ")" for line in lines)
    names = [f'"{name}"' for name in COLUMNS]
    if real_dates:
        names[4], names[5] = 'cast(strptime("Opened on", \'%d-%m-%Y\') as date) as "Opened on"', 'cast("Balance" as double) as "Balance"'
    with duckdb.connect() as engine:
        engine.execute(f"load excel; copy (select {', '.join(names)} from (values {cells}) as t({', '.join(chr(34) + name + chr(34) for name in COLUMNS)})) "
                       f"to '{path}' (format xlsx, header true)")
    return (folder / "file.xlsx").read_bytes()


def work(who, job: int) -> dict:
    """A line of the list of today's work. In a test the work behind is done when the call returns."""
    return next(one for one in who.get("/api/accounts/work").json()["work"] if one["id"] == job)


def send(who, month, content: bytes, name="accounts.csv", late=False):
    return who.post("/api/accounts/load", data={"month": month, "late": str(late).lower()}, files={"file": (name, content)})


def load(who, month, lines, name="accounts.csv", header=HEADER, late=False) -> dict:
    sent = send(who, month, as_csv(lines, header), name, late)
    assert sent.status_code == 200, sent.text
    return work(who, sent.json()["job"])


def reasons(done: dict) -> dict:
    assert done["status"] == "failed", done
    return {one["reason"]: one["rows"] for one in done["reasons"]}


def months(who) -> dict:
    return {one["month"]: one for one in who.get("/api/accounts/months").json()["months"]}


def versions(who, month) -> list[dict]:
    return who.get(f"/api/accounts/months/{month}").json()["versions"]


def rows(who, month, version=1, **asked) -> dict:
    answer = who.get(f"/api/accounts/months/{month}/versions/{version}/rows", params=asked)
    assert answer.status_code == 200, answer.text
    return answer.json()


def numbers(who, month, version=1, **asked) -> list[str]:
    return [one["Account number"] for one in rows(who, month, version, **asked)["rows"]]


def excel(who, download_id, folder) -> list[dict]:
    """The rows of a finished download, every cell as text."""
    answer = who.get(f"/api/downloads/{download_id}/file")
    assert answer.status_code == 200, answer.text
    (folder / "download.xlsx").write_bytes(answer.content)
    with duckdb.connect() as engine:
        found = engine.execute(f"load excel; select * from read_xlsx('{(folder / 'download.xlsx').as_posix()}', header = true, all_varchar = true)")
        names = [one[0] for one in found.description]
        return [dict(zip(names, one)) for one in found.fetchall()]


def download(who, path, folder) -> list[dict]:
    """Asks for a download that is made behind and reads its rows."""
    sent = who.post(path)
    assert sent.status_code == 200, sent.text
    done = work(who, sent.json()["job"])
    assert done["status"] == "completed", done
    return excel(who, done["result"]["download"], folder)


def person(name: str, role: str) -> TestClient:
    """A user with one role, logged in."""
    with Session(settings.engine()) as db:
        if name not in [one.user_name for one in users.list_users(db)]:
            users.assign_role(db, users.create_user(db, settings.core_settings(), name, "a-long-password-1", must_change_password=False).id, role)
            db.commit()
    logged_in = TestClient(app)
    assert logged_in.post("/api/login", json={"user_name": name, "password": "a-long-password-1"}).status_code == 200
    return logged_in


@pytest.fixture(scope="module")
def officer(client):
    return person("data_officer_one", "data_officer")


@pytest.fixture(scope="module")
def viewer(client):
    return person("viewer_one", "viewer")


@pytest.fixture
def nobody(client):
    return TestClient(app)


def limited(client, name: str, **grant) -> TestClient:
    """A user whose own role sees the accounts only as ``grant`` says (core's grant_data: columns, masked, rows)."""
    assert client.put("/api/roles", json={"name": name, "screens": ["accounts"]}).status_code == 200
    with Session(settings.engine()) as db:
        if name not in [one.role for one in list_grants(db, "accounts")]:
            grant_data(db, "accounts", role=name, granted_by="administrator", **grant)
            db.commit()
    return person(f"user_of_{name}", name)


def sent_files() -> list:
    """The files users sent that are still in the storage."""
    storage = settings.core_settings().storage
    return [one for one in (pathlib.Path(storage.root) / storage.upload_folder).rglob("*") if one.is_file()]
