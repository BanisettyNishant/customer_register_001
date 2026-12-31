"""The user can see the months and all versions of a month."""

import pytest

from accounts_help import GOOD, KIRAN, load, months, nobody, officer, versions, viewer  # noqa: F401


@pytest.mark.case("unit", 6)
def test_the_home_page_shows_the_latest_version_of_each_month(officer, viewer):
    """Load two versions for March 2023 and one for April 2023, then look at the months as a Viewer.

    March shows version 2 with its 3 rows and 1 warning, April shows version 1 with 1 row and no warning. The newest month is first."""
    load(officer, "2023-03", GOOD[:1])
    load(officer, "2023-03", GOOD)
    load(officer, "2023-04", [KIRAN])
    found = months(viewer)
    of = lambda month: tuple(found[month]["latest"][name] for name in ("version", "rows", "warnings"))
    assert (of("2023-03"), of("2023-04")) == ((2, 3, 1), (1, 1, 0)) and list(found) == sorted(found, reverse=True)


@pytest.mark.case("unit", 7)
def test_the_versions_of_a_month_newest_first(officer, viewer):
    """Load a file, add a late file to it, load a corrected file and delete that one.

    Version 2 is first and shown as deleted, version 1 has 2 files and 3 rows. Each shows who loaded it and when."""
    load(officer, "2023-05", GOOD[:1], "first.csv")
    load(officer, "2023-05", GOOD[1:], "late.csv", late=True)
    load(officer, "2023-05", GOOD[:2], "corrected.csv")
    officer.post("/api/accounts/months/2023-05/versions/2/delete", json={"reason": "Wrong file"})
    listed = versions(viewer, "2023-05")
    assert [(one["version"], one["rows"], one["files"], one["file_names"], one["by"], one["deleted"]) for one in listed] == [
        (2, 2, 1, ["corrected.csv"], "data_officer_one", True), (1, 3, 2, ["first.csv", "late.csv"], "data_officer_one", False)]
    assert all(one["when"] for one in listed)


@pytest.mark.case("edge", 7)
def test_a_month_without_files_and_nobody_logged_in(viewer, nobody):
    """Look at a month nothing was loaded for, and look at the months without being logged in.

    The month has no versions. Without a login nothing is shown."""
    assert versions(viewer, "2001-01") == []
    assert nobody.get("/api/accounts/months").status_code == nobody.get("/api/accounts/months/2023-05").status_code == 401
