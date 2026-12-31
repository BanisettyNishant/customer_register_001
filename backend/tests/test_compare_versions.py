"""The user can compare two versions."""

import pytest

from accounts_help import ASHA, GOOD, KIRAN, MEENA, RAVI, load, nobody, officer, viewer  # noqa: F401


def compare(who, *of):
    return who.get("/api/accounts/compare/" + "/".join(map(str, of)))


@pytest.fixture(scope="module", autouse=True)
def loaded(officer):
    load(officer, "2018-01", GOOD)
    load(officer, "2018-01", [ASHA.replace("1500.50", "1600.00").replace("Active", "Closed"), RAVI, KIRAN])
    load(officer, "2018-02", GOOD)


@pytest.mark.case("unit", 18)
def test_two_versions_of_one_month(viewer):
    """Compare two versions of a month: one account is new, one is gone, one has another balance and status, one is the same.

    Each is counted once. The changed account shows the old and the new balance and status side by side."""
    found = compare(viewer, "2018-01", 1, "2018-01", 2).json()
    assert found["counts"] == {"added": 1, "removed": 1, "changed": 1, "unchanged": 1}
    assert (found["added"][0]["Account number"], found["removed"][0]["Account number"]) == ("3334567890", "2234567890")
    one, = found["changed"]
    assert sorted(one["columns"]) == ["Balance", "Status"]
    assert [(one[side]["Balance"], one[side]["Status"]) for side in ("old", "new")] == [(1500.5, "Active"), (1600.0, "Closed")]


@pytest.mark.case("unit", 18)
def test_versions_of_two_months(viewer):
    """Compare a version of January 2018 with one of February 2018, and then the other way round.

    What was added one way is removed the other way."""
    there, back = compare(viewer, "2018-01", 2, "2018-02", 1).json(), compare(viewer, "2018-02", 1, "2018-01", 2).json()
    assert there["added"] == back["removed"] and there["added"][0]["Account number"] == "2234567890" and there["removed"] == back["added"]


@pytest.mark.case("edge", 18)
def test_a_changed_mobile_and_an_empty_value(officer, viewer):
    """Compare versions in which only the first digits of a mobile changed, and one in which a customer name became empty.

    Both accounts are found as changed. The mobile still shows only its last four digits, the empty name shows as empty."""
    load(officer, "2018-03", [ASHA.replace("9876543210", "1116543210"), RAVI.replace("Ravi Shah", ""), MEENA])
    found = compare(viewer, "2018-02", 1, "2018-03", 1)
    first, second = found.json()["changed"]
    assert (first["columns"], first["old"]["Mobile"], first["new"]["Mobile"]) == (["Mobile"], "XXXXXX3210", "XXXXXX3210")
    assert (second["columns"], second["old"]["Customer name"], second["new"]["Customer name"]) == (["Customer name"], "Ravi Shah", None)


@pytest.mark.case("edge", 18)
def test_the_same_content_the_same_version_and_a_deleted_one(officer, viewer, nobody):
    """Compare two versions with the same content, a version with itself, a deleted version, a version that does not exist, and compare
    without being logged in.

    The same content shows no difference. The others are refused with a message."""
    assert compare(viewer, "2018-01", 1, "2018-02", 1).json()["counts"] == {"added": 0, "removed": 0, "changed": 0, "unchanged": 3}
    assert compare(viewer, "2018-01", 1, "2018-01", 1).json()["detail"] == "Choose two different versions."
    load(officer, "2018-04", GOOD)
    officer.post("/api/accounts/months/2018-04/versions/1/delete", json={"reason": "Wrong file"})
    assert "deleted" in compare(viewer, "2018-04", 1, "2018-01", 1).json()["detail"]
    assert "2018-04" not in [one["month"] for one in viewer.get("/api/accounts/versions").json()["versions"]]
    assert (compare(viewer, "2018-01", 1, "2018-01", 9).status_code, compare(nobody, "2018-01", 1, "2018-02", 1).status_code) == (404, 401)
