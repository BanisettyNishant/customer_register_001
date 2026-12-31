"""The data the pictures of the test document show. `python flywheel.py document` runs this file on its own, from an
empty test database, just before it takes the pictures. The normal test run leaves it out, and its result is not counted.
A customer reads these pictures: load what the app would really hold, through the client as a user would. The files in
`samples/`, months of this year, names that look real, enough rows to fill a list. Never the word "test". See TESTING.md."""


def test_picture_data(client):
    """Fill this in when the app is tested: upload, enter and approve what the pictures must show."""
