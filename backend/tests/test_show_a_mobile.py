"""The user can see one full mobile number, on record."""

import pytest

from accounts_help import GOOD, load, nobody, officer, viewer  # noqa: F401

AT = "/api/accounts/months/2019-01/versions/1/mobile"


@pytest.fixture(scope="module", autouse=True)
def loaded(officer):
    load(officer, "2019-01", GOOD)


def looks(who) -> list:
    return [(one["who"], one["item_id"], one["details"]) for one in who.get("/api/audit", params={"action": "show_mobile"}).json()["records"] if one["details"]["month"] == "2019-01"]


@pytest.mark.case("unit", 16)
def test_show_gives_the_mobile_of_one_account(officer):
    """Press Show on the row of one account.

    The full mobile of that account comes, and of no other."""
    answer = officer.post(AT, json={"account": "0012345678"})
    assert answer.json() == {"mobile": "9876543210"}


@pytest.mark.case("unit", 17)
def test_every_look_is_written_down(client, officer):
    """Look at the full mobile of one account two times, then open the Audit list.

    There are two more lines, each with who looked, when, and at which account. The mobile itself is not in the list."""
    before = len(looks(client))
    for _ in range(2):
        officer.post(AT, json={"account": "1234567890"})
    found = looks(client)
    assert len(found) == before + 2 and found[0] == ("data_officer_one", "1234567890", {"month": "2019-01", "version": 1})
    trail = officer.get("/api/audit", params={"action": "show_mobile"})
    assert "9811112222" not in trail.text and all(one["at"] if "at" in one else one["when"] for one in trail.json()["records"])


@pytest.mark.case("edge", 16)
def test_show_without_the_right_or_for_an_unknown_account(client, officer, viewer, nobody):
    """Press Show as a Viewer, without being logged in, and for an account that is not in the version.

    All are refused, and no look is written down, because nothing was shown."""
    before = len(looks(client))
    assert (viewer.post(AT, json={"account": "0012345678"}).status_code, nobody.post(AT, json={"account": "0012345678"}).status_code) == (403, 401)
    assert officer.post(AT, json={"account": "9999999999"}).status_code == officer.post(AT, json={"account": ""}).status_code == 400
    assert len(looks(client)) == before


@pytest.mark.case("unit", 25)
def test_who_may_open_the_audit_list(officer, viewer, nobody):
    """Open the Audit list as a Data officer, as a Viewer, and without being logged in.

    The Data officer sees it. The other two are refused."""
    assert [one.get("/api/audit").status_code for one in (officer, viewer, nobody)] == [200, 403, 401]
