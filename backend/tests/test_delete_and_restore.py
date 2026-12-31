"""The user can delete a version and restore it."""

import pytest

from accounts_help import ASHA, GOOD, MEENA, RAVI, load, months, nobody, numbers, officer, versions, viewer  # noqa: F401


def delete(who, month, version, reason="Wrong branch file"):
    return who.post(f"/api/accounts/months/{month}/versions/{version}/delete", json={"reason": reason})


def restore(who, month, version):
    return who.post(f"/api/accounts/months/{month}/versions/{version}/restore")


@pytest.mark.case("unit", 14)
def test_a_deleted_version_stays_on_the_list(client, officer):
    """Delete version 2 of a month with the reason "Wrong branch file".

    It stays on the list as deleted, with the reason and who deleted it. Version 1 is now the latest. The Audit list shows the deletion."""
    load(officer, "2020-01", GOOD[:1])
    load(officer, "2020-01", GOOD)
    assert delete(officer, "2020-01", 2).status_code == 200
    first, second = versions(officer, "2020-01")
    assert (first["version"], first["deleted"], first["reason"], first["deleted_by"], second["deleted"]) == (2, True, "Wrong branch file", "data_officer_one", False)
    assert months(officer)["2020-01"]["latest"]["version"] == 1
    kept = client.get("/api/audit", params={"action": "delete_reason"}).json()["records"][0]
    assert (kept["who"], kept["details"]["version"], kept["details"]["reason"]) == ("data_officer_one", 2, "Wrong branch file")


@pytest.mark.case("unit", 15)
def test_a_version_comes_back_under_its_number(officer):
    """Restore a deleted version that was made of two files.

    It is version 1 again with all its rows and both files, and nothing says deleted any more."""
    load(officer, "2020-02", [ASHA])
    load(officer, "2020-02", [RAVI, MEENA], late=True)
    delete(officer, "2020-02", 1)
    assert restore(officer, "2020-02", 1).status_code == 200
    only, = versions(officer, "2020-02")
    assert (only["version"], only["rows"], only["files"], only["deleted"], only["reason"]) == (1, 3, 2, False, None) and len(numbers(officer, "2020-02")) == 3
    assert months(officer)["2020-02"]["latest"]["version"] == 1


@pytest.mark.case("edge", 14)
def test_the_reason_must_be_given(officer):
    """Delete a version without a reason, with only spaces, with 500 characters and with 501.

    A reason of 500 characters is taken. The other three are refused, and the version stays."""
    load(officer, "2020-03", GOOD)
    assert [delete(officer, "2020-03", 1, reason).status_code for reason in ("", "   ", "x" * 501)] == [400] * 3 and not versions(officer, "2020-03")[0]["deleted"]
    assert delete(officer, "2020-03", 1, "x" * 500).status_code == 200


@pytest.mark.case("edge", 14)
def test_deleting_the_only_version_and_loading_again(officer):
    """Delete the only version of a month and load a new file for it.

    The month stays on the list without a latest version. The new file becomes version 2, so the number 1 stays with the deleted one."""
    load(officer, "2020-04", GOOD)
    delete(officer, "2020-04", 1)
    assert months(officer)["2020-04"]["latest"] is None
    assert load(officer, "2020-04", GOOD)["result"]["version"] == 2


@pytest.mark.case("edge", 15)
def test_twice_and_a_version_that_does_not_exist(officer):
    """Delete a version two times, restore it two times, and delete a version that does not exist.

    The second time and the missing version are refused with a message. Deleted once more with another reason, the new reason is shown."""
    load(officer, "2020-05", GOOD)
    assert [delete(officer, "2020-05", 1).status_code, delete(officer, "2020-05", 1).status_code] == [200, 400]
    assert [restore(officer, "2020-05", 1).status_code, restore(officer, "2020-05", 1).status_code] == [200, 400]
    assert delete(officer, "2020-05", 7).status_code == 400
    delete(officer, "2020-05", 1, "Second reason")
    assert versions(officer, "2020-05")[0]["reason"] == "Second reason"


@pytest.mark.case("unit", 20)
def test_what_each_role_may_do(officer, viewer):
    """As a Viewer: compare, download, and then try to delete, restore and show a full mobile. As a Data officer: do all of these.

    The Viewer may compare and download and is refused the rest. The Data officer may do everything."""
    load(officer, "2020-06", GOOD)
    load(officer, "2020-07", GOOD[:2])
    at, look = "/api/accounts/months/2020-06/versions/1", "/api/accounts/compare/2020-06/1/2020-07/1"
    tries = lambda who: [who.get(look).status_code, who.post(f"{look}/download").status_code, who.post(f"{at}/download").status_code,
                         who.post(f"{at}/mobile", json={"account": "0012345678"}).status_code, delete(who, "2020-06", 1).status_code, restore(who, "2020-06", 1).status_code]
    assert tries(viewer) == [200, 200, 200, 403, 403, 403] and not versions(viewer, "2020-06")[0]["deleted"]
    assert tries(officer) == [200] * 6


@pytest.mark.case("edge", 20)
def test_nobody_logged_in(nobody):
    """Try to delete and to restore without being logged in.

    Both are refused."""
    assert (delete(nobody, "2020-06", 1).status_code, restore(nobody, "2020-06", 1).status_code) == (401, 401)
