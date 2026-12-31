"""The user can add a late branch's rows to the latest version."""

import pytest

from accounts_help import ASHA, GOOD, KIRAN, MEENA, RAVI, as_csv, as_excel, excel, load, nobody, numbers, officer, reasons, row, send, versions, viewer, work  # noqa: F401


@pytest.mark.case("unit", 12)
def test_late_rows_join_the_latest_version(officer, tmp_path):
    """Load a file for a month, then add the rows of a late branch from a CSV file and from an Excel file.

    The version keeps its number 1, has 3 files and all 4 rows, and its warnings are counted together."""
    load(officer, "2021-01", [ASHA])
    done = load(officer, "2021-01", [RAVI, MEENA], "late.csv", late=True)
    assert (done["result"]["version"], done["result"]["rows"], done["result"]["late"]) == (1, 2, True)
    assert work(officer, send(officer, "2021-01", as_excel(tmp_path, [KIRAN], True), "late.xlsx", late=True).json()["job"])["status"] == "completed"
    only, = versions(officer, "2021-01")
    assert (only["version"], only["rows"], only["files"], only["warnings"]) == (1, 4, 3, 1) and len(numbers(officer, "2021-01")) == 4


@pytest.mark.case("unit", 12)
def test_late_rows_go_to_the_newest_version_that_is_not_deleted(officer):
    """Delete version 2 of a month and add late rows.

    They join version 1. The deleted version stays as it was."""
    load(officer, "2021-02", [ASHA])
    load(officer, "2021-02", [ASHA, RAVI])
    officer.post("/api/accounts/months/2021-02/versions/2/delete", json={"reason": "Wrong file"})
    assert load(officer, "2021-02", [MEENA], late=True)["result"]["version"] == 1
    assert [(one["version"], one["rows"]) for one in versions(officer, "2021-02")] == [(2, 2), (1, 2)]


@pytest.mark.case("unit", 13)
def test_an_account_that_is_there_already_refuses_the_late_file(officer, tmp_path):
    """Add a late file with one new account and one that the version has already, then download the failing row.

    Only the late file is refused, with the reason for 1 row. The version keeps its 2 rows and its 1 file."""
    load(officer, "2021-03", [ASHA, RAVI])
    done = load(officer, "2021-03", [KIRAN, RAVI], "late.csv", late=True)
    assert reasons(done) == {"Account number is already in the version": 1}
    found, = excel(officer, officer.post(f"/api/accounts/work/{done['id']}/failing-rows").json()["id"], tmp_path)
    assert (found["Row in the file"], found["Reason"], found["Account number"]) == ("3", "Account number is already in the version", "1234567890")
    only, = versions(officer, "2021-03")
    assert (only["rows"], only["files"]) == (2, 1) and numbers(officer, "2021-03") == ["0012345678", "1234567890"]


@pytest.mark.case("edge", 13)
@pytest.mark.parametrize("wrong, reason", [({"Balance": "-1"}, "Balance is negative"), ({"Mobile": "12"}, "Mobile is empty or not 10 digits"),
                                           ({"Status": "Frozen"}, "Status is not on the list of allowed values")])
def test_a_late_file_with_a_wrong_value(officer, wrong, reason):
    """Add a late file with a negative balance, a short mobile or an unknown status.

    It is refused with the same reason as any other file, and the version stays as it was."""
    before = versions(officer, "2021-04") or load(officer, "2021-04", [ASHA]) and versions(officer, "2021-04")
    assert reasons(load(officer, "2021-04", [row(**wrong)], late=True)) == {reason: 1} and versions(officer, "2021-04") == before


@pytest.mark.case("edge", 13)
def test_the_same_late_file_twice(officer):
    """Add the same late file two times.

    The second time it is refused, because its accounts are in the version already."""
    load(officer, "2021-05", [ASHA])
    load(officer, "2021-05", [RAVI, MEENA], late=True)
    assert reasons(load(officer, "2021-05", [RAVI, MEENA], late=True)) == {"Account number is already in the version": 2}
    assert versions(officer, "2021-05")[0]["rows"] == 3


@pytest.mark.case("edge", 12)
def test_late_rows_without_a_version_or_without_the_right(officer, viewer, nobody):
    """Add late rows to a month that has no version, as a Viewer, and without being logged in.

    All three are refused with a message, and nothing is kept."""
    sent = send(officer, "2021-06", as_csv(GOOD), late=True)
    assert sent.status_code == 400 and "no version" in sent.json()["detail"] and versions(officer, "2021-06") == []
    assert send(viewer, "2021-05", as_csv([KIRAN]), late=True).status_code == 403 and send(nobody, "2021-05", as_csv([KIRAN]), late=True).status_code == 401
