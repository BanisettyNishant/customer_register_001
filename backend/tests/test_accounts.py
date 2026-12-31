"""The quick checks of the customer accounts: one per task, from the first step to the result."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from wekalp_core import users

from app import settings
from app.main import app

HEADER = "Account number,Customer name,Branch code,Account type,Opened on,Balance,Mobile,Status"
GOOD = ["0012345678,Asha Rao,BR001,Savings,05-01-2020,1500.50,9876543210,Active",
        "1234567890,Ravi Shah,BR002,Current,17-08-2021,2500000.00,9811112222,Dormant",
        "2234567890,Meena Iyer,BR002,Fixed deposit,01-02-2022,1000000.00,9822223333,Dormant"]


def load(client, month, lines, name="accounts.csv", header=HEADER):
    """Loads a file and gives its line on the list of today's work. In a test the background work is done when the call returns."""
    sent = client.post("/api/accounts/load", data={"month": month}, files={"file": (name, "\n".join([header, *lines]).encode())})
    assert sent.status_code == 200, sent.text
    return next(one for one in client.get("/api/accounts/work").json()["work"] if one["id"] == sent.json()["job"])


@pytest.fixture(scope="module")
def viewer(client):
    with Session(settings.engine()) as db:
        made = users.create_user(db, settings.core_settings(), "a_viewer", "viewer-password-1", must_change_password=False)
        users.assign_role(db, made.id, "viewer")
        db.commit()
    logged_in = TestClient(app)
    assert logged_in.post("/api/login", json={"user_name": "a_viewer", "password": "viewer-password-1"}).status_code == 200
    return logged_in


def test_a_good_file_becomes_a_version_and_the_month_shows_it(client, viewer):
    done = load(client, "2026-03", GOOD)
    assert (done["status"], done["done"], done["total"]) == ("completed", 4, 4)
    assert done["result"] == {"month": "2026-03", "version": 1, "rows": 3, "warnings": 1, "late": False, "left_out": []}
    assert load(client, "2026-03", GOOD[:2], "corrected.csv")["result"]["version"] == 2
    month = next(one for one in viewer.get("/api/accounts/months").json()["months"] if one["month"] == "2026-03")
    assert (month["versions"], month["latest"]["version"], month["latest"]["rows"], month["latest"]["warnings"]) == (2, 2, 2, 1)
    listed = viewer.get("/api/accounts/months/2026-03").json()["versions"]
    assert [(one["version"], one["rows"], one["files"], one["file_names"], one["by"], one["deleted"]) for one in listed] == [
        (2, 2, 1, ["corrected.csv"], "administrator", False), (1, 3, 1, ["accounts.csv"], "administrator", False)]


def test_a_file_that_breaks_the_checks_is_refused_as_a_whole_with_its_reasons_and_rows(client):
    done = load(client, "2026-04", [GOOD[0], GOOD[0],
                                    "12,B,BR001,Savngs,31-02-2020,-5,98765,Activ",
                                    ",C,BR001,,01-01-2099,1.239,,",
                                    GOOD[1]], "bad.csv")
    assert done["status"] == "failed" and "refused" in done["message"] and done["bad_rows"] == 4
    assert {one["reason"]: one["rows"] for one in done["reasons"]} == {
        "Account number is empty or not 10 digits": 2, "Account number appears more than once": 2, "Account type is empty": 1,
        "Account type is not on the list of allowed values": 1, "Status is empty": 1, "Status is not on the list of allowed values": 1,
        "Opened on is not a date written as dd-mm-yyyy": 1, "Opened on is in the future": 1,
        "Balance is not an amount with at most two decimals": 1, "Balance is negative": 1, "Mobile is empty or not 10 digits": 2}
    assert "2026-04" not in [one["month"] for one in client.get("/api/accounts/months").json()["months"]]
    made = client.post(f"/api/accounts/work/{done['id']}/failing-rows")
    assert made.status_code == 200, made.text
    assert client.get(f"/api/downloads/{made.json()['id']}/file").content[:2] == b"PK"  # an Excel file
    missing = load(client, "2026-04", ["0012345678,Asha"], header="Account number,Customer name")
    assert "The column Mobile is missing" in [one["reason"] for one in missing["reasons"]] and missing["bad_rows"] is None
    assert [one["reason"] for one in load(client, "2026-04", [])["reasons"]] == ["The file has no rows"]


def test_the_rows_of_a_version_can_be_searched_and_filtered_and_never_show_a_whole_mobile(client, viewer):
    load(client, "2026-05", GOOD)
    at = "/api/accounts/months/2026-05/versions/1"
    assert viewer.get(at).json()["choices"]["branch"] == ["BR001", "BR002"]
    answer = viewer.get(f"{at}/rows")
    assert answer.json()["total"] == 3 and answer.json()["rows"][0]["Mobile"] == "XXXXXX3210" and answer.json()["rows"][0]["Balance"] == 1500.5
    assert "9876543210" not in answer.text and "9876543210" not in client.get(f"{at}/rows").text  # nobody sees it whole, the admin neither
    found = lambda **asked: [row["Account number"] for row in viewer.get(f"{at}/rows", params=asked).json()["rows"]]
    assert found(search="001234") == ["0012345678"]
    assert found(branch="BR002", account_type="Current", status="Dormant") == ["1234567890"]
    assert found(warned=True) == ["1234567890"]  # exactly 10,00,000 is not above it
    assert (len(found(page=2, page_size=2)), viewer.get("/api/accounts/months/2026-05/versions/9/rows").status_code) == (1, 404)


def test_a_viewer_loads_nothing_and_nobody_logged_out_sees_anything(viewer):
    sent = viewer.post("/api/accounts/load", data={"month": "2026-06"}, files={"file": ("a.csv", HEADER.encode())})
    assert sent.status_code == 403 and "load" in sent.json()["detail"]
    nobody = TestClient(app)
    assert [nobody.get(f"/api/accounts/{one}").status_code for one in ("months", "months/2026-05", "work", "months/2026-05/versions/1/rows")] == [401] * 4


def late(client, month, lines):
    sent = client.post("/api/accounts/load", data={"month": month, "late": "true"}, files={"file": ("late.csv", "\n".join([HEADER, *lines]).encode())})
    assert sent.status_code == 200, sent.text
    return next(one for one in client.get("/api/accounts/work").json()["work"] if one["id"] == sent.json()["job"])


def test_late_rows_join_the_latest_version_and_an_account_it_has_already_is_refused(client):
    assert client.post("/api/accounts/load", data={"month": "2025-01", "late": "true"}, files={"file": ("a.csv", b"x")}).status_code == 400
    load(client, "2025-01", GOOD[:1])
    done = late(client, "2025-01", GOOD[1:])
    assert (done["status"], done["result"]["version"], done["result"]["rows"], done["result"]["late"]) == ("completed", 1, 2, True)
    again = late(client, "2025-01", [GOOD[1], "3334567890,New One,BR003,Savings,05-01-2020,1.00,9876543210,Active"])
    assert [(one["reason"], one["rows"]) for one in again["reasons"]] == [("Account number is already in the version", 1)] and again["bad_rows"] == 1
    assert client.post(f"/api/accounts/work/{again['id']}/failing-rows").status_code == 200
    only, = client.get("/api/accounts/months/2025-01").json()["versions"]
    assert (only["rows"], only["files"], only["file_names"], only["warnings"]) == (3, 2, ["accounts.csv", "late.csv"], 1)


def test_a_version_is_deleted_with_a_reason_and_restored_under_its_number(client, viewer):
    load(client, "2025-02", GOOD[:1])
    late(client, "2025-02", GOOD[1:2])
    load(client, "2025-02", GOOD)
    at = "/api/accounts/months/2025-02/versions/2"
    assert viewer.post(f"{at}/delete", json={"reason": "x"}).status_code == viewer.post(f"{at}/restore").status_code == 403
    assert client.post(f"{at}/delete", json={"reason": "  "}).status_code == 400
    assert client.post(f"{at}/delete", json={"reason": "Wrong branch file"}).status_code == 200
    assert client.post(f"{at}/delete", json={"reason": "Twice"}).status_code == 400
    month = lambda: next(one for one in client.get("/api/accounts/months").json()["months"] if one["month"] == "2025-02")
    assert month()["latest"]["version"] == 1
    listed = client.get("/api/accounts/months/2025-02").json()["versions"][0]
    assert (listed["version"], listed["deleted"], listed["reason"], listed["deleted_by"]) == (2, True, "Wrong branch file", "administrator")
    assert client.post(f"{at}/download").status_code == 400
    assert late(client, "2025-02", GOOD[2:])["result"]["version"] == 1  # late rows go to the newest one that is not deleted
    assert client.post(f"{at}/restore").status_code == 200 and client.post(f"{at}/restore").status_code == 400
    assert (month()["latest"]["version"], month()["latest"]["rows"]) == (2, 3)
    first = "/api/accounts/months/2025-02/versions/1"  # a version of several files comes back whole
    client.post(f"{first}/delete", json={"reason": "Try"})
    client.post(f"{first}/restore")
    assert client.get(f"{first}/rows").json()["total"] == client.get(first).json()["rows"] == 3 and client.get(first).json()["files"] == 3


def test_a_full_mobile_is_shown_for_one_account_and_the_look_is_on_record(client, viewer):
    load(client, "2025-03", GOOD)
    at = "/api/accounts/months/2025-03/versions/1/mobile"
    assert viewer.post(at, json={"account": "0012345678"}).status_code == 403
    assert client.post(at, json={"account": "0012345678"}).json() == {"mobile": "9876543210"}
    assert client.post(at, json={"account": "9999999999"}).status_code == 400
    look = client.get("/api/audit", params={"action": "show_mobile"}).json()["records"]
    assert [(one["who"], one["item_id"], one["details"]) for one in look] == [("administrator", "0012345678", {"month": "2025-03", "version": 1})]


def test_two_versions_are_compared_and_both_go_to_excel(client, viewer):
    load(client, "2025-04", GOOD)
    load(client, "2025-05", [GOOD[0].replace("1500.50", "1600.00").replace("9876543210", "1116543210"), GOOD[1],
                             "3334567890,New One,BR003,Savings,05-01-2020,1.00,9000000001,Active"])
    at = "/api/accounts/compare/2025-04/1/2025-05/1"
    answer = viewer.get(at)
    found = answer.json()
    assert found["counts"] == {"added": 1, "removed": 1, "changed": 1, "unchanged": 1}
    assert ([one["Account number"] for one in found["added"]], [one["Account number"] for one in found["removed"]]) == (["3334567890"], ["2234567890"])
    one, = found["changed"]
    assert sorted(one["columns"]) == ["Balance", "Mobile"]  # the change is found though the last four digits are the same
    assert (one["old"]["Balance"], one["new"]["Balance"], one["old"]["Mobile"], one["new"]["Mobile"]) == (1500.5, 1600.0, "XXXXXX3210", "XXXXXX3210")
    assert "9876543210" not in answer.text and found["added"][0]["Mobile"] == "XXXXXX0001"
    assert viewer.get("/api/accounts/compare/2025-04/1/2025-04/1").status_code == 400
    for path, rows in ((f"{at}/download", 3), ("/api/accounts/months/2025-04/versions/1/download", 3)):
        job = viewer.post(path).json()["job"]
        done = next(one for one in viewer.get("/api/accounts/work").json()["work"] if one["id"] == job)
        assert (done["status"], done["result"]["rows"]) == ("completed", rows), done
        assert viewer.get(f"/api/downloads/{done['result']['download']}/file").content[:2] == b"PK"
