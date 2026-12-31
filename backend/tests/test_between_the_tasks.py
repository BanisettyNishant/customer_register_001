"""The flows that pass through several tasks, from the first step to the last."""

import pytest

from accounts_help import ASHA, KIRAN, MEENA, RAVI, download, load, months, numbers, officer, reasons, row, versions, viewer  # noqa: F401


@pytest.mark.case("integration", 1, 3, 6, 8, 12, 13)
def test_a_month_from_the_first_file_to_the_late_branch(officer, viewer):
    """Load a file with a mistake, load it corrected, add the file of a late branch, and look at the month as a Viewer.

    The refused file left nothing. The month shows version 1 with the rows and warnings of both files, and the late account is found by search."""
    assert reasons(load(officer, "2016-01", [ASHA, row(Mobile="12")])) == {"Mobile is empty or not 10 digits": 1}
    load(officer, "2016-01", [ASHA, RAVI])
    load(officer, "2016-01", [KIRAN, row(Account_number="4444444444", Customer_name="")], late=True)
    latest = months(viewer)["2016-01"]["latest"]
    assert (latest["version"], latest["rows"], latest["warnings"], latest["files"]) == (1, 4, 2, 2) and numbers(viewer, "2016-01", search="33345") == ["3334567890"]


@pytest.mark.case("integration", 1, 14, 15, 18, 19)
def test_a_wrong_version_is_found_deleted_and_restored(officer, viewer, tmp_path):
    """Load a wrong second version, find the difference by comparing, delete it, restore it, and download the comparison.

    While it is deleted it cannot be compared and version 1 is the latest. After the restore the comparison is the same as before."""
    load(officer, "2016-02", [ASHA, RAVI, MEENA])
    load(officer, "2016-02", [ASHA, RAVI.replace("2500000.00", "2.00")])
    look = "/api/accounts/compare/2016-02/1/2016-02/2"
    before = viewer.get(look).json()
    assert before["counts"] == {"added": 0, "removed": 1, "changed": 1, "unchanged": 1}
    officer.post("/api/accounts/months/2016-02/versions/2/delete", json={"reason": "Balances of another month"})
    assert viewer.get(look).status_code == 400 and months(viewer)["2016-02"]["latest"]["version"] == 1
    officer.post("/api/accounts/months/2016-02/versions/2/restore")
    assert viewer.get(look).json() == before and months(viewer)["2016-02"]["latest"]["version"] == 2
    assert sorted(one["Change"] for one in download(viewer, f"{look}/download", tmp_path)) == ["Changed", "Removed"]


@pytest.mark.case("integration", 9, 12, 16, 17)
def test_a_mobile_from_a_late_file_is_protected_and_shown_on_record(client, officer, viewer):
    """Add a late branch's account, look at it as a Viewer, and show its full mobile as a Data officer.

    The Viewer sees the last four digits only. The Data officer gets the full number, and the Audit list has the look."""
    load(officer, "2016-03", [ASHA])
    load(officer, "2016-03", [KIRAN], late=True)
    at = "/api/accounts/months/2016-03/versions/1"
    assert viewer.get(f"{at}/rows", params={"search": "3334567890"}).json()["rows"][0]["Mobile"] == "XXXXXX0001"
    assert officer.post(f"{at}/mobile", json={"account": "3334567890"}).json()["mobile"] == "9000000001"
    look = client.get("/api/audit", params={"action": "show_mobile"}).json()["records"][0]
    assert (look["who"], look["item_id"], look["details"]["month"]) == ("data_officer_one", "3334567890", "2016-03")
