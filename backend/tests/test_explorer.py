import dataclasses
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from wekalp_core.common import Column
from wekalp_core.data_access import grant_data, list_grants
from wekalp_core.definition_versions import save_definition
from wekalp_core.read_file import read_rows
from wekalp_core.users import ADMIN_ROLE, create_role
from wekalp_core.write_versioned import write_versioned

from app import access, settings
from app.main import app

ORDERS, SHOPS = "starter_test_orders", "starter_test_shops"
TABLES = {ORDERS: ([Column("shop", "string"), Column("product", "string"), Column("amount", "decimal(18,2)"), Column("margin", "decimal(18,2)")],
                   {"2026-03-30": [("S1", "Tea", 1, 1)],  # an older day: the screen reads the newest
                    "2026-03-31": [("S1", "Tea", 150, 15), ("S1", "Coffee", 50, 5), ("S2", "Coffee", 250, 25)]}),
          SHOPS: ([Column("shop", "string"), Column("city", "string")], {"2026-03-31": [("S1", "Pune"), ("S2", "Kochi")]})}
VIEWER_ROLE = "starter_test_shop_one"  # sees the rows of shop S1 of the orders, without the margin; the shops are open to all
JOIN = f"SELECT s.city, sum(o.amount) AS amount FROM {ORDERS} o JOIN {SHOPS} s USING (shop) GROUP BY s.city ORDER BY s.city"


def test_the_data_explorer_is_hidden_until_the_app_names_a_table(client):
    if access.EXPLORER:  # this app has a data explorer: then the screen is there
        assert client.get("/api/me").json()["screens"]["explorer"] == "Data explorer"
        return
    assert "explorer" not in client.get("/api/me").json()["screens"]
    # and its addresses are closed, also to an admin
    assert client.get("/api/explorer").status_code == 403
    assert client.post("/api/explorer/run", json={"sql": "SELECT 1"}).status_code == 403
    assert client.post("/api/explorer/download", json={"sql": "SELECT 1"}).status_code == 403


@pytest.fixture
def tables(monkeypatch):
    """The app opens two tables to the explorer, as lines in EXPLORER and DATA of access.py do. One of them is limited."""
    named = {name: {"title": name.split("_")[-1].title(), "item": ("source", name), "definition": ("source", name)} for name in TABLES}
    monkeypatch.setattr(access, "EXPLORER", {**access.EXPLORER, **named})
    monkeypatch.setattr(access, "DATA", {**access.DATA, ORDERS: {"title": "Orders", "columns": [one.name for one in TABLES[ORDERS][0]]}})
    monkeypatch.setitem(access.SCREENS, "explorer", "Data explorer")
    access.set_up()
    with Session(settings.engine()) as db:
        if list_grants(db, ORDERS):
            return
        core = settings.core_settings()
        for name, (columns, days) in TABLES.items():
            definition = save_definition(db, "source", name, {"columns": [one.name for one in columns]}, "2026-01-01")
            for day, rows in days.items():
                table = read_rows([dict(zip([one.name for one in columns], row)) for row in rows], core, columns).table
                write_versioned(table, core, db, "source", name, day, f"data/{name}", definition_id=definition.id)
        grant_data(db, ORDERS, role=ADMIN_ROLE)
        create_role(db, VIEWER_ROLE)
        grant_data(db, ORDERS, role=VIEWER_ROLE, columns=["shop", "product", "amount"], rows=[("shop", "=", "S1")])
        db.commit()


def person(client, role: str) -> TestClient:
    """A new user with this role, logged in. The role may open the Data explorer."""
    name = f"user_{uuid.uuid4().hex[:8]}"
    client.put("/api/roles", json={"name": role, "screens": ["explorer"]})
    temporary = client.post("/api/users", json={"user_name": name, "roles": [role]}).json()["temporary_password"]
    logged_in = TestClient(app)
    logged_in.post("/api/login", json={"user_name": name, "password": temporary})
    assert logged_in.post("/api/change-password", json={"old_password": temporary, "new_password": "my-own-secret"}).status_code == 200
    return logged_in


def run(who, sql: str, offset: int = 0):
    return who.post("/api/explorer/run", json={"sql": sql, "offset": offset})


def test_a_join_runs_on_the_newest_data_and_says_what_it_is_made_from(client, tables):
    listed = {one["name"]: one for one in client.get("/api/explorer").json()["tables"]}
    assert listed[SHOPS]["columns"] == [{"name": "shop", "type": "VARCHAR"}, {"name": "city", "type": "VARCHAR"}]
    assert listed[ORDERS]["columns"][2] == {"name": "amount", "type": "DECIMAL(18,2)"} and listed[ORDERS]["table"] == "Orders"
    answer = run(client, JOIN).json()
    assert (answer["columns"], answer["types"], answer["more"]) == (["city", "amount"], ["VARCHAR", "DECIMAL(38,2)"], False)
    assert answer["rows"] == [{"city": "Kochi", "amount": "250.00"}, {"city": "Pune", "amount": "200.00"}]
    made = {one["name"]: one for one in answer["made_from"]}
    assert made[ORDERS] == {"name": ORDERS, "table": "Orders", "data_date": "2026-03-31", "data_version": 1, "definition_version": 1}
    # the screen asks for the next rows from where it stands
    assert run(client, f"SELECT product FROM {ORDERS} ORDER BY amount", offset=2).json()["rows"] == [{"product": "Coffee"}]


def test_a_refused_query_comes_back_as_core_says_it(client, tables):
    for sql, said in ((f"DELETE FROM {ORDERS}", "Only a query that reads (SELECT) can be run."),
                      ("SELECT * FROM core_users", f"The query reads from 'core_users', which is not one of its tables: {ORDERS}, {SHOPS}."),
                      (f"SELECT * FROM read_parquet('data/{ORDERS}/x.parquet')", f"read_parquet(...) cannot be used as a table. A query reads only its tables: {ORDERS}, {SHOPS}."),
                      (f"SELECT nope FROM {SHOPS}", 'Binder Error: Referenced column "nope" not found in FROM clause!')):
        answer = run(client, sql)
        assert answer.status_code == 400 and answer.json()["detail"] == said, answer.json()
        assert answer.json()["from"].startswith("Core, query module")
    assert client.post("/api/explorer/download", json={"sql": f"DROP TABLE {ORDERS}"}).status_code == 400


def test_a_user_sees_only_own_rows_and_columns_whatever_the_query(client, tables):
    viewer = person(client, VIEWER_ROLE)
    listed = {one["name"]: [column["name"] for column in one["columns"]] for one in viewer.get("/api/explorer").json()["tables"]}
    assert listed == {ORDERS: ["shop", "product", "amount"], SHOPS: ["shop", "city"]}  # the margin is hidden
    assert run(viewer, JOIN).json()["rows"] == [{"city": "Pune", "amount": "200.00"}]
    assert run(viewer, f"SELECT count(*) AS n FROM {ORDERS} WHERE shop = 'S2' OR true").json()["rows"] == [{"n": 2}]
    hidden = run(viewer, f"SELECT margin FROM {ORDERS}")
    assert hidden.status_code == 400 and "not found" in hidden.json()["detail"]
    # a role without any access to the limited table: that table is not there for it, the open one is
    stranger = person(client, f"role_{uuid.uuid4().hex[:8]}")
    assert [one["name"] for one in stranger.get("/api/explorer").json()["tables"]] == [SHOPS]
    refused = run(stranger, f"SELECT * FROM {ORDERS}")
    assert refused.status_code == 400 and "not one of its tables" in refused.json()["detail"]
    assert run(stranger, f"SELECT count(*) AS n FROM {SHOPS}").json()["rows"] == [{"n": 2}]
    # and a role that may not open the screen gets nothing
    client.put("/api/roles", json={"name": VIEWER_ROLE, "screens": []})
    assert viewer.get("/api/explorer").status_code == 403 and run(viewer, JOIN).status_code == 403
    client.put("/api/roles", json={"name": VIEWER_ROLE, "screens": ["explorer"]})


def test_the_rows_of_a_query_can_be_downloaded(client, tables):
    made = client.post("/api/explorer/download", json={"sql": JOIN})
    assert made.status_code == 200
    file = client.get(f"/api/downloads/{made.json()['id']}/file")
    assert file.status_code == 200 and file.text.lstrip("\ufeff").splitlines() == ["city,amount", "Kochi,250.00", "Pune,200.00"]


CARDS, CARDS_ROLE = "starter_test_cards", "starter_test_cards_north"  # sees the North rows, the mobile only masked


@pytest.fixture
def cards(client, tables, monkeypatch):
    """A table of three dates. The mobile is in the data, and in the definition, only from February on."""
    monkeypatch.setattr(access, "EXPLORER", {**access.EXPLORER, CARDS: {"title": "Cards", "item": ("source", CARDS), "definition": ("source", CARDS)}})
    monkeypatch.setattr(access, "DATA", {**access.DATA, CARDS: {"title": "Cards", "columns": ["region", "amount", "mobile"]}})
    old, new = [Column("region", "string"), Column("amount", "integer")], [Column("region", "string"), Column("amount", "integer"), Column("mobile", "string")]
    with Session(settings.engine()) as db:
        if not list_grants(db, CARDS):
            core = settings.core_settings()
            # a definition names its columns as texts or as entries with a name: both are read
            for start, columns, content, days in (("2026-01-01", old, ["region", "amount"], ["2026-01-31"]),
                                                  ("2026-02-01", new, [{"name": "region"}, {"name": "amount"}, {"name": "mobile"}], ["2026-02-28", "2026-03-31"])):
                definition = save_definition(db, "source", CARDS, {"columns": content}, start)
                for day in days:
                    rows = [{"region": region, "amount": int(day[5:7]), "mobile": "9876543210"} for region in ("North", "South")]
                    rows = [{one.name: row[one.name] for one in columns} for row in rows]
                    write_versioned(read_rows(rows, core, columns).table, core, db, "source", CARDS, day, f"data/{CARDS}", definition_id=definition.id)
            grant_data(db, CARDS, role=ADMIN_ROLE)
            create_role(db, CARDS_ROLE)
            grant_data(db, CARDS, role=CARDS_ROLE, rows=[("region", "=", "North")], masked=["mobile"])
            db.commit()


ALL, SPRING = {"dated": True}, {"dated": True, "first": "2026-02-01", "last": "2026-03-31"}


def ask(who, sql: str, dates: dict, offset: int = 0):
    return who.post("/api/explorer/run", json={"sql": sql, "offset": offset, **dates})


def test_a_range_and_all_dates_are_read_as_one_table_with_the_date_of_each_row(client, cards):
    by_month = f"SELECT month(wekalp_date) AS month, sum(amount) AS amount FROM {CARDS} GROUP BY 1 ORDER BY 1"
    every = ask(client, by_month, ALL).json()
    assert [(row["month"], int(row["amount"])) for row in every["rows"]] == [(1, 2), (2, 4), (3, 6)]
    assert every["notes"] == {CARDS: ["mobile is not in the data of 1 of these 3 dates (the first is 2026-01-31). It is empty there."]}
    made = next(one for one in every["made_from"] if one["name"] == CARDS)
    assert [(one["data_date"], one["data_version"], one["definition_version"]) for one in made["dates"]] == [("2026-01-31", 1, 1), ("2026-02-28", 1, 2), ("2026-03-31", 1, 2)]
    assert [row["month"] for row in ask(client, by_month, SPRING).json()["rows"]] == [2, 3]
    assert ask(client, by_month, {**ALL, "last": "2026-02-28"}, offset=1).json()["rows"][0]["month"] == 2  # an open end, and the next rows
    # the list beside the query shows the date column with the same dates, and the newest date has neither
    listed = lambda dates: {one["name"]: one for one in client.get("/api/explorer", params=dates).json()["tables"]}
    assert "wekalp_date" in [one["name"] for one in listed(SPRING)[CARDS]["columns"]] and len(listed(SPRING)[CARDS]["dates"]) == 2
    newest = listed({})[CARDS]
    assert [one["name"] for one in newest["columns"]] == ["region", "amount", "mobile"] and newest["data_date"] == "2026-03-31" and "dates" not in newest
    assert run(client, f"SELECT DISTINCT amount FROM {CARDS}").json()["rows"] == [{"amount": 3}]
    assert run(client, by_month).status_code == 400  # wekalp_date is there only with several dates


def test_the_row_limit_and_the_mask_hold_on_every_date_and_an_older_date_stays_readable(client, cards):
    viewer = person(client, CARDS_ROLE)
    rows = ask(viewer, f"SELECT * FROM {CARDS} ORDER BY wekalp_date", ALL).json()["rows"]
    assert [(row["region"], row["amount"], row["mobile"]) for row in rows] == [("North", 1, None), ("North", 2, "XXXXXX3210"), ("North", 3, "XXXXXX3210")]
    assert ask(viewer, f"SELECT count(*) AS n FROM {CARDS} WHERE mobile = '9876543210'", ALL).json()["rows"] == [{"n": 0}]
    january = ask(viewer, f"SELECT * FROM {CARDS}", {**ALL, "last": "2026-01-31"})  # from before the masked column existed
    assert january.status_code == 200 and [(row["region"], row["amount"]) for row in january.json()["rows"]] == [("North", 1)]


def test_a_table_that_cannot_be_read_says_why_and_the_others_still_work(client, cards, monkeypatch):
    listed = lambda who, dates: {one["name"]: one for one in who.get("/api/explorer", params=dates).json()["tables"]}
    january = {**ALL, "last": "2026-01-31"}
    assert listed(client, january)[SHOPS]["message"] == "Shops has no data between these dates." and listed(client, january)[CARDS]["columns"]
    refused = ask(client, f"SELECT * FROM {SHOPS.upper()}", january)
    assert refused.status_code == 400 and refused.json()["detail"] == "Shops has no data between these dates."
    assert ask(client, f"SELECT count(*) AS n FROM {CARDS}", january).json()["rows"] == [{"n": 2}]
    # a saved access with a wrong column name closes that table only
    role = f"role_{uuid.uuid4().hex[:8]}"
    with Session(settings.engine()) as db:
        create_role(db, role)
        grant_data(db, CARDS, role=role, masked=["mobil"])
        db.commit()
    viewer = person(client, role)
    seen = listed(viewer, {})
    assert seen[CARDS]["columns"] == [] and "'mobil', which the data does not have" in seen[CARDS]["message"] and seen[SHOPS]["columns"]
    assert "'mobil'" in run(viewer, f"SELECT * FROM {CARDS}").json()["detail"] and run(viewer, f"SELECT * FROM {SHOPS}").status_code == 200
    # and on the dashboards: the other table can be chosen and totalled, this one says why not
    monkeypatch.setattr(access, "DASHBOARDS", {name: access.EXPLORER[name] for name in (CARDS, SHOPS)})
    monkeypatch.setitem(access.SCREENS, "dashboards", "Dashboards")
    access.set_up()
    client.put("/api/roles", json={"name": role, "screens": ["explorer", "dashboards"]})
    card = lambda table: viewer.post("/api/dashboards/preview", json={"kind": "totals", "query": {"table": table, "request": {"group_by": [], "values": [[None, "count"]]}}}).json()
    assert viewer.get("/api/dashboards/choices").status_code == 200 and card(SHOPS)["state"] == "ok"
    assert card(CARDS)["state"] == "error" and "'mobil'" in card(CARDS)["reason"]
    # more dates than can be read in one go
    few = dataclasses.replace(settings.core_settings(), limits=dataclasses.replace(settings.core_settings().limits, read_max_dates=2))
    monkeypatch.setattr(settings, "core_settings", lambda: few)
    assert "3 dates of data. At most 2" in listed(client, ALL)[CARDS]["message"] and listed(client, ALL)[SHOPS]["columns"]
    many = ask(client, f"SELECT * FROM {CARDS}", ALL)
    assert many.status_code == 400 and "Choose a shorter range of dates." in many.json()["detail"]
    assert ask(client, f"SELECT * FROM {SHOPS}", ALL).status_code == 200


def test_a_download_reads_the_same_dates_and_is_named_after_its_tables_and_dates(client, cards):
    def fetched(sql, dates):
        made = client.post("/api/explorer/download", json={"sql": sql, **dates}).json()
        file, title = client.get(f"/api/downloads/{made['id']}/file"), client.get("/api/downloads").json()["downloads"][0]["title"]
        assert title in file.headers["content-disposition"].replace("%20", " ")
        return title, file.text.lstrip("\ufeff").splitlines()
    title, lines = fetched(f"SELECT wekalp_date, sum(amount) * 1000000 AS amount FROM {CARDS} GROUP BY 1 ORDER BY 1", SPRING)
    assert (title, lines) == (f"{CARDS} 2026-02-01 to 2026-03-31.csv", ["wekalp_date,amount", "2026-02-28,4000000", "2026-03-31,6000000"])
    assert fetched(f"SELECT count(*) AS n FROM {CARDS}", ALL) == (f"{CARDS} 2026-01-31 to 2026-03-31.csv", ["n", "6"])
    assert fetched(JOIN, {})[0] == f"{ORDERS} and {SHOPS} 2026-03-31.csv"
    assert fetched("SELECT 1 AS one", {}) == ("Data explorer.csv", ["one", "1"])


def test_a_column_the_definition_does_not_name_is_hidden_from_a_user_with_a_mask(client, cards, monkeypatch):
    viewer = person(client, CARDS_ROLE)
    monkeypatch.setattr(access, "known_columns", lambda db, table: ["region", "mobile"])  # the amount came without a new definition
    found = run(viewer, f"SELECT * FROM {CARDS}").json()
    assert found["columns"] == ["region", "mobile"] and found["notes"] == {CARDS: ["1 column of this data is not in the table's definition and is not shown to you."]}
    everything = run(client, f"SELECT * FROM {CARDS}").json()  # no mask: as before
    assert everything["columns"] == ["region", "amount", "mobile"] and everything["notes"] == {}
    monkeypatch.setattr(access, "known_columns", lambda db, table: ["region", "amount", "mobile", "phone"])
    with Session(settings.engine()) as db:
        role = f"role_{uuid.uuid4().hex[:8]}"
        create_role(db, role)
        grant_data(db, CARDS, role=role, masked=["phone"])  # the definition knows it, the data simply lacks it
        db.commit()
    assert run(person(client, role), f"SELECT * FROM {CARDS}").status_code == 200
