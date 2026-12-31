"""The user can download a version or a comparison to Excel."""

import pytest

from app import accounts_api
from accounts_help import ASHA, COLUMNS, GOOD, KIRAN, RAVI, download, load, nobody, officer, row, viewer, work  # noqa: F401

VERSION, COMPARED = "/api/accounts/months/2017-01/versions/1/download", "/api/accounts/compare/2017-01/1/2017-02/1/download"


@pytest.fixture(scope="module", autouse=True)
def loaded(officer):
    load(officer, "2017-01", GOOD)
    load(officer, "2017-02", [ASHA.replace("1500.50", "1600.00"), RAVI, KIRAN])


@pytest.mark.case("unit", 19)
def test_a_version_to_excel(viewer, tmp_path):
    """Download a version with 3 accounts as a Viewer and open the Excel file.

    It has the eight columns and all 3 accounts. The zeros at the start of an account number are there, and mobiles show their last four digits."""
    found = download(viewer, VERSION, tmp_path)
    assert list(found[0]) == COLUMNS and [one["Account number"] for one in found] == ["0012345678", "1234567890", "2234567890"]
    assert float(found[0]["Balance"]) == 1500.5 and [one["Mobile"] for one in found] == ["XXXXXX3210", "XXXXXX2222", "XXXXXX3333"]


@pytest.mark.case("unit", 19)
def test_a_comparison_to_excel(viewer, tmp_path):
    """Download the result of a comparison and open the Excel file.

    It has the added, the removed and the changed account, with the balance before and after side by side."""
    found = {one["Change"]: one for one in download(viewer, COMPARED, tmp_path)}
    assert {kind: one["Account number"] for kind, one in found.items()} == {"Added": "3334567890", "Removed": "2234567890", "Changed": "0012345678"}
    changed = found["Changed"]
    assert (changed["What changed"], float(changed["Balance before"]), float(changed["Balance after"])) == ("Balance", 1500.5, 1600.0)


@pytest.mark.case("unit", 19)
def test_a_download_is_on_the_lists(viewer):
    """Download a version and look at today's work and at Downloads in the menu.

    It is on both lists as ready, with its number of rows."""
    done = work(viewer, viewer.post(VERSION).json()["job"])
    assert (done["title"], done["status"], done["result"]["rows"]) == ("Download January 2017, version 1", "completed", 3)
    assert "January 2017, version 1" in viewer.get("/api/downloads").text


@pytest.mark.case("unit", 19)
def test_a_large_download(officer, tmp_path):
    """Download a version with 50,000 accounts.

    The Excel file has all 50,000."""
    load(officer, "2017-03", [row(Account_number=f"{8000000000 + place}") for place in range(50000)])
    assert len(download(officer, "/api/accounts/months/2017-03/versions/1/download", tmp_path)) == 50000


@pytest.mark.case("edge", 19)
def test_a_comparison_without_differences_a_deleted_version_and_nobody(officer, viewer, nobody, tmp_path):
    """Download a comparison of two versions with the same content, a deleted version, someone else's download, and download without
    being logged in.

    The first gives an Excel file without rows. The others are refused."""
    load(officer, "2017-04", GOOD)
    assert download(viewer, "/api/accounts/compare/2017-01/1/2017-04/1/download", tmp_path) == []
    mine = work(officer, officer.post(VERSION).json()["job"])["result"]["download"]
    officer.post("/api/accounts/months/2017-04/versions/1/delete", json={"reason": "Wrong file"})
    assert viewer.post("/api/accounts/months/2017-04/versions/1/download").status_code == 400
    assert (viewer.get(f"/api/downloads/{mine}/file").status_code, nobody.post(VERSION).status_code) == (404, 401)


@pytest.mark.case("edge", 19)
@pytest.mark.parametrize("at_most, kinds", [(1, ["Added"]), (2, ["Added", "Removed"]), (3, ["Added", "Removed", "Changed"])])
def test_a_comparison_larger_than_the_limit(viewer, tmp_path, monkeypatch, at_most, kinds):
    """Download a comparison with 3 different accounts while the limit is set to 1, to 2 and to 3 accounts, in place of 3,00,000.

    The file holds as many accounts as the limit allows, and the list of today's work says how many there are in all."""
    monkeypatch.setattr(accounts_api, "IN_A_FILE", at_most)
    done = work(viewer, viewer.post(COMPARED).json()["job"])
    assert (done["result"]["rows"], done["result"]["of"]) == (at_most, 3)
    assert [one["Change"] for one in download(viewer, COMPARED, tmp_path)] == kinds
