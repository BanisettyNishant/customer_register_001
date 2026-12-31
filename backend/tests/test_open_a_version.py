"""The user can open a version, search and filter its rows."""

import pytest
from fastapi.testclient import TestClient

from accounts_help import GOOD, KIRAN, MOBILES, download, load, nobody, numbers, officer, row, rows, viewer  # noqa: F401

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
    assert viewer.get(AT).json()["choices"] == {"branch": ["BR001", "BR002", "BR003"], "account_type": ["Savings", "Current", "Fixed deposit"], "status": ["Active", "Dormant", "Closed"]}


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
