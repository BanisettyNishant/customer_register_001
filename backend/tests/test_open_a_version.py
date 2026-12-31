"""The user can open a version, search and filter its rows."""

import pathlib

import pytest
from fastapi.testclient import TestClient

from sqlalchemy.orm import Session
from wekalp_core.stored_files import live_files

from accounts_help import GOOD, KIRAN, MOBILES, download, limited, load, months, nobody, numbers, officer, row, rows, viewer  # noqa: F401
from app import accounts, accounts_api, settings

AT = "/api/accounts/months/2022-05/versions/1"


@pytest.fixture(scope="module", autouse=True)
def loaded(officer):
    load(officer, "2022-05", [*GOOD, KIRAN])


@pytest.mark.case("unit", 8)
def test_search_and_filters(viewer):
    """Search for a part of an account number, then filter on branch, account type and status, alone and together.

    Each time exactly the accounts that fit are shown, and the branches to choose from are those in the data."""
    assert numbers(viewer, "2022-05", search="001234") == ["0012345678"] and numbers(viewer, "2022-05", branch="BR002") == ["1234567890", "2234567890"]
    assert numbers(viewer, "2022-05", account_type="Savings") == ["0012345678", "3334567890"] and numbers(viewer, "2022-05", status="Dormant") == ["1234567890", "2234567890"]
    assert numbers(viewer, "2022-05", branch="BR002", account_type="Current", status="Dormant", search="123") == ["1234567890"]
    choices = viewer.get(AT).json()["choices"]
    assert (choices["branch"], choices["account_type"][:3], choices["status"]) == (["BR001", "BR002", "BR003"], ["Savings", "Current", "Fixed deposit"], ["Active", "Dormant", "Closed"])


@pytest.mark.case("unit", 8)
def test_page_by_page(viewer):
    """Open 120 accounts in pages of 50.

    There are three pages with 50, 50 and 20 accounts, and no account is on two pages."""
    pages = [numbers(viewer, "2022-06", page=page, page_size=50) for page in (1, 2, 3)]
    assert [len(one) for one in pages] == [50, 50, 20] and len({number for one in pages for number in one}) == 120
    assert rows(viewer, "2022-06")["total"] == 120


@pytest.fixture(scope="module", autouse=True)
def many(officer):
    load(officer, "2022-06", [row(Account_number=f"{7000000000 + place}") for place in range(120)])


@pytest.mark.case("edge", 8)
def test_a_search_that_finds_nothing_and_odd_signs(viewer, nobody):
    """Search for an account that is not there, for signs such as a quote and a per cent sign, open a page after the last, a version that
    does not exist, and a version without being logged in.

    The list is empty, nothing breaks, and the version that does not exist and the missing login are refused."""
    for asked in ({"search": "9999999999"}, {"search": "' or 1=1 --"}, {"search": "%"}, {"page": 99}):
        assert numbers(viewer, "2022-05", **asked) == [], asked
    assert viewer.get("/api/accounts/months/2022-05/versions/9/rows").status_code == 404 and nobody.get(f"{AT}/rows").status_code == 401


@pytest.mark.case("unit", 9)
def test_no_screen_and_no_download_holds_a_whole_mobile(client, officer, viewer, tmp_path):
    """Go through the rows of a version, a comparison, a refused file, the Audit list and every download, as an administrator, a Data
    officer and a Viewer.

    Everywhere only the last four digits of a mobile are readable."""
    refused = load(officer, "2022-07", [*GOOD, GOOD[0]])
    load(officer, "2022-08", [GOOD[0].replace("9876543210", "9876540000")])
    compared = "/api/accounts/compare/2022-05/1/2022-08/1"
    for who in (client, officer, viewer):
        shown = who.get(f"{AT}/rows").text + who.get(compared).text + who.get("/api/accounts/work").text + who.get("/api/audit").text
        shown += str(download(who, f"{AT}/download", tmp_path)) + str(download(who, f"{compared}/download", tmp_path))
        assert "XXXXXX3210" in shown and not [one for one in [*MOBILES, "9876540000"] if one in shown]
    made = officer.post(f"/api/accounts/work/{refused['id']}/failing-rows").json()["id"]
    assert b"PK" == officer.get(f"/api/downloads/{made}/file").content[:2] and viewer.get(f"/api/downloads/{made}/file").status_code == 404


@pytest.mark.case("unit", 11)
def test_the_number_behind_the_orange_outline(viewer):
    """Open a version with 1 warning and a version with none.

    The Warnings box shows 1 and 0."""
    assert (viewer.get(AT).json()["warnings"], viewer.get("/api/accounts/months/2022-06/versions/1").json()["warnings"]) == (1, 0)


@pytest.mark.case("unit", 11)
@pytest.mark.skip("A colour cannot be tried by an automatic check. The two pictures of this requirement show it.")
def test_the_orange_outline():
    """Look at the Warnings box of a version with warnings and of a version without.

    With warnings the box has an orange outline, without it looks like the other boxes."""


@pytest.mark.case("unit", 26)
def test_a_role_without_the_account_type_and_with_a_masked_name(client, tmp_path):
    """Open a version as a user who may not see the account type and sees the customer name masked, then search, filter and download.

    The rows open without the account type and with masked names. The account type and the name are not offered for a filter, the rest works."""
    who = limited(client, "no_type", columns=["Account number", "Branch code", "Opened on", "Balance", "Status"], masked=["Customer name", "Mobile"])
    found = rows(who, "2022-05")["rows"]
    assert len(found) == 4 and "Account type" not in found[0] and "Asha Rao" not in str(found) and found[0]["Mobile"] == "XXXXXX3210"
    about = who.get(AT).json()
    assert about["in_full"] == ["Account number", "Branch code", "Opened on", "Balance", "Status"] and about["warned"][0]["rows"] == 1
    assert numbers(who, "2022-05", search="001234", branch="BR001", status="Active") == ["0012345678"]
    assert who.get(f"{AT}/rows", params={"account_type": "Savings"}).status_code == 400
    got = download(who, f"{AT}/download", tmp_path)
    assert len(got) == 4 and "Account type" not in got[0] and "Asha Rao" not in str(got)


@pytest.mark.case("edge", 26)
@pytest.mark.parametrize("masked", [["Account number", "Status", "Mobile"], ["Mobile"]], ids=["masked", "hidden"])
def test_a_role_that_does_not_see_the_account_number(client, masked):
    """Open a version of 120 accounts in pages as a user for whom the account number and the status are masked, and as one for whom they
    are hidden. Then try to compare.

    All 120 rows open over three pages, the warnings on the status are not offered, and the comparison is refused in plain words."""
    who = limited(client, "number_masked" if len(masked) > 1 else "number_hidden",
                  columns=["Customer name", "Branch code", "Account type", "Opened on", "Balance"], masked=masked)
    pages = [rows(who, "2022-06", page=page, page_size=50) for page in (1, 2, 3)]
    assert [len(one["rows"]) for one in pages] == [50, 50, 20] and "7000000000" not in str(pages)
    about = who.get(AT).json()
    assert "Account number" not in about["in_full"] and about["warned"] == [] and about["choices"]["branch"] == ["BR001", "BR002", "BR003"]
    said = who.get("/api/accounts/compare/2022-05/1/2022-06/1")
    assert said.status_code == 400 and "needs the account number" in said.json()["detail"]


@pytest.mark.case("edge", 26)
def test_a_role_that_sees_one_branch(client):
    """Open a version as a user who may see only the accounts of branch BR002.

    Only the two accounts of that branch are shown, and only that branch can be chosen. The top of the version counts 2 rows and 1 warning,
    while the list of months still shows the 4 rows of the whole version."""
    who = limited(client, "one_branch", rows=[("Branch code", "=", "BR002")], masked=["Mobile"])
    assert numbers(who, "2022-05") == ["1234567890", "2234567890"] and who.get(AT).json()["choices"]["branch"] == ["BR002"]
    about = who.get(AT).json()
    assert (about["rows"], about["warnings"], months(who)["2022-05"]["latest"]["rows"]) == (2, 1, 4)


@pytest.mark.case("edge", 26)
def test_a_warning_the_user_may_not_see_is_not_counted(client):
    """Open a version with one dormant account above 10,00,000 as a user who may see only branch BR001, and as one who does not see the status.

    The first sees 1 row, the second all 4. Neither is told of a warning."""
    for name, grant, seen in (("branch_one", {"rows": [("Branch code", "=", "BR001")]}, 1), ("no_status", {"columns": ["Account number", "Balance"]}, 4)):
        about = limited(client, name, masked=["Mobile"], **grant).get(AT).json()
        assert (about["rows"], about["warnings"], about["warned"]) == (seen, 0, []), name


@pytest.mark.case("edge", 8)
def test_a_failure_of_the_storage_is_shown(officer, viewer, caplog):
    """Take the stored file of a version away, as if the storage had failed, then open the version, its rows and a comparison with it.

    Each time the user is told that something failed, and it is written down. Nobody is told that there are no warnings or that their access
    is the reason."""
    load(officer, "2022-09", GOOD)
    with Session(settings.engine()) as db:
        [path] = live_files(db, *accounts.ITEM, accounts_api.day_of("2022-09"), version=1)
    (pathlib.Path(settings.core_settings().storage.root) / path).unlink()
    at = "/api/accounts/months/2022-09/versions/1"
    for asked in (at, f"{at}/rows", "/api/accounts/compare/2022-05/1/2022-09/1"):
        caplog.clear()
        said = viewer.get(asked)
        assert said.status_code >= 400 and "access" not in said.json()["detail"] and caplog.records, asked
