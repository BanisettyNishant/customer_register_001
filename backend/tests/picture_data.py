"""The data the pictures of the test document show. `python flywheel.py document` runs this file on its own, from an
empty test database, just before it takes the pictures. The normal test run leaves it out, and its result is not counted.
A customer reads these pictures: load what the app would really hold, through the client as a user would. The files in
`samples/`, months of this year, names that look real, enough rows to fill a list. Never the word "test". See TESTING.md."""

import pathlib

SAMPLES = pathlib.Path(__file__).parents[2] / "samples"


def test_picture_data(client):
    """October, November with a corrected file, December, a refused file, a deleted version and a look at a full mobile."""
    def load(month, content, name):
        assert client.post("/api/accounts/load", data={"month": month}, files={"file": (name, content)}).status_code == 200
    november = (SAMPLES / "accounts-november-2026.csv").read_text(encoding="utf-8").splitlines()
    calm = [line for line in november if "Dormant" not in line]
    load("2026-10", "\n".join(calm).encode(), "accounts-october-2026.csv")  # a month without a warning
    load("2026-11", "\n".join(november[:90]).encode(), "accounts-november-2026-draft.csv")
    client.post("/api/accounts/months/2026-11/versions/1/delete", json={"reason": "Branch BR005 was not complete"})
    load("2026-11", (SAMPLES / "accounts-november-2026.csv").read_bytes(), "accounts-november-2026.csv")
    load("2026-12", (SAMPLES / "accounts-december-2026.xlsx").read_bytes(), "accounts-december-2026.xlsx")
    # A file with fields left empty: every kind of warning.
    head, *rest = november
    gaps = [line.split(",") for line in rest[:60]]
    for place, column in ((3, 1), (9, 1), (14, 2), (21, 4), (33, 5)):
        gaps[place][column] = ""
    load("2026-09", "\n".join([head, *(",".join(line) for line in gaps)]).encode(), "accounts-september-2026.csv")
    assert {one["month"]: one["latest"]["version"] for one in client.get("/api/accounts/months").json()["months"]} == {
        "2026-09": 1, "2026-10": 1, "2026-11": 2, "2026-12": 1}
