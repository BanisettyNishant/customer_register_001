import uuid

import wekalp_core


def test_the_app_is_up_and_runs_on_core(anonymous):
    answer = anonymous.get("/api/health").json()
    assert answer["database"] == "ok" and answer["core_version"]


def test_a_refusal_from_core_says_so(client):
    name = f"user_{uuid.uuid4().hex[:8]}"
    assert client.post("/api/users", json={"user_name": name}).status_code == 200
    again = client.post("/api/users", json={"user_name": name})
    assert again.status_code == 400 and again.json()["detail"]
    assert again.json()["from"] == f"Core, users module, {wekalp_core.__version__}"


def test_every_time_goes_to_a_screen_with_its_zone(client):
    """A stored time sent without its zone shows hours off in the browser. Send it with ``settings.utc(...)``."""
    import pathlib
    import re

    import app
    for path in pathlib.Path(app.__file__).parent.glob("*.py"):
        found = re.search(r"\w+_at\.isoformat\(\)", path.read_text(encoding="utf-8"))
        assert not found, f"{path.name} sends {found[0]} without its zone: use settings.utc(...)"
    assert all(one["when"].endswith("+00:00") for one in client.get("/api/audit").json()["records"])
