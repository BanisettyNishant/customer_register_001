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

SALES, STOCK = "starter_test_sales", "starter_test_stock"
COLUMNS = [Column("region", "string"), Column("product", "string"), Column("amount", "decimal(18,2)"),
           Column("margin", "decimal(18,2)"), Column("sold_on", "date(YYYY-MM-DD)")]
DAYS = {"2026-03-30": [("North", "Tea", 100, 10), ("South", "Tea", 200, 20)],
        "2026-03-31": [("North", "Tea", 150, 15), ("North", "Coffee", 50, 5), ("South", "Coffee", 250, 25)]}
VIEWER_ROLE = "starter_test_north"  # sees the North rows of the sales, without the margin, and nothing of the stock
MASKED_ROLE = "starter_test_masked"  # sees every row of the sales, the product only masked
BAR = {"title": "Sales per region", "kind": "totals", "show_as": "bar",
       "query": {"table": SALES, "date": "{business_date}", "request": {"group_by": ["region"], "values": [["amount", "sum"]]}}}
FIGURE = {"title": "Sales", "kind": "trend", "show_as": "figure", "size": "sm", "compare": True, "trend": True,
          "query": {"table": SALES, "date": "{business_date}", "column": "amount", "figure": "sum", "points": 6}}


def test_the_dashboards_screen_is_hidden_until_the_app_names_a_table(client):
    if access.DASHBOARDS:  # this app has dashboards: then the screen is there
        assert client.get("/api/me").json()["screens"]["dashboards"] == "Dashboards"
        return
    assert "dashboards" not in client.get("/api/me").json()["screens"]
    # and its addresses are closed, also to an admin
    assert client.get("/api/dashboards").status_code == 403 and client.get("/api/dashboards/choices").status_code == 403
    assert client.post("/api/dashboards", json={"title": "Mine"}).status_code == 403
    assert client.get("/api/dashboards/1/cards/abc").status_code == 403
    assert client.post("/api/dashboards/preview", json=BAR).status_code == 403


@pytest.fixture
def tables(monkeypatch):
    """The app names two tables for dashboards, as lines in DASHBOARDS and DATA of access.py do, and holds data for two days."""
    named = {name: {"title": title, "item": ("source", name), "definition": ("source", name)}
             for name, title in ((SALES, "Sales"), (STOCK, "Stock"))}
    monkeypatch.setattr(access, "DASHBOARDS", {**access.DASHBOARDS, **named})
    monkeypatch.setattr(access, "DATA", {**access.DATA, SALES: {"title": "Sales", "columns": [one.name for one in COLUMNS]},
                                         STOCK: {"title": "Stock", "columns": [one.name for one in COLUMNS]}})
    monkeypatch.setitem(access.SCREENS, "dashboards", "Dashboards")
    access.set_up()
    with Session(settings.engine()) as db:
        if list_grants(db, SALES):
            return
        core = settings.core_settings()
        for name in named:
            definition = save_definition(db, "source", name, {"columns": [one.name for one in COLUMNS]}, "2026-01-01")
            for day, rows in DAYS.items():
                table = read_rows([dict(zip(("region", "product", "amount", "margin"), row), sold_on=day) for row in rows], core, COLUMNS).table
                write_versioned(table, core, db, "source", name, day, f"data/{name}", definition_id=definition.id)
            grant_data(db, name, role=ADMIN_ROLE)
        create_role(db, VIEWER_ROLE)
        grant_data(db, SALES, role=VIEWER_ROLE, columns=["region", "product", "amount", "sold_on"], rows=[("region", "=", "North")])
        create_role(db, MASKED_ROLE)
        grant_data(db, SALES, role=MASKED_ROLE, masked=["product"])
        db.commit()


def person(client, role: str) -> tuple[TestClient, str]:
    """A new user with this role, logged in. The role may open the Dashboards screen."""
    name = f"user_{uuid.uuid4().hex[:8]}"
    client.put("/api/roles", json={"name": role, "screens": ["dashboards"]})
    temporary = client.post("/api/users", json={"user_name": name, "roles": [role]}).json()["temporary_password"]
    logged_in = TestClient(app)
    logged_in.post("/api/login", json={"user_name": name, "password": temporary})
    assert logged_in.post("/api/change-password", json={"old_password": temporary, "new_password": "my-own-secret"}).status_code == 200
    return logged_in, name


def sums(answer: dict) -> dict:
    """Region -> the sum of a bar card; the grand total under None."""
    assert answer["state"] == "ok", answer
    return {row["region"]: float(row["sum_amount"]) for row in answer["result"]["rows"]}


def test_an_owner_builds_a_page_of_cards_and_sees_the_figures(client, tables):
    page = client.post("/api/dashboards", json={"title": f"Daily {uuid.uuid4().hex[:6]}"}).json()
    address = f"/api/dashboards/{page['id']}"
    assert (page["can_edit"], page["cards"], page["parameters"]) == (True, [], {"business_date": "latest"})
    bar = client.post(f"{address}/cards", json=BAR).json()
    figure = client.post(f"{address}/cards", json=FIGURE).json()
    assert (bar["parameters"], bar["size"], figure["size"], figure["compare"]) == (["business_date"], "md", "sm", True)

    shown = client.get(f"{address}/cards/{bar['id']}").json()  # the newest data
    assert sums(shown) == {None: 450, "North": 200, "South": 250}
    assert shown["made_from"] == {"table": "Sales", "data_date": "2026-03-31", "data_version": 1, "definition_version": 1}
    points = client.get(f"{address}/cards/{figure['id']}").json()["result"]["points"]
    assert [(one["label"], float(one["value"])) for one in points] == [("2026-03-30", 300), ("2026-03-31", 450)]
    assert (float(points[1]["change"]), float(points[1]["change_pct"])) == (150, 50)

    earlier = client.get(f"{address}/cards/{bar['id']}", params={"business_date": "2026-03-30"}).json()  # the date picked on the screen
    assert sums(earlier) == {None: 300, "North": 100, "South": 200} and earlier["made_from"]["data_date"] == "2026-03-30"
    assert client.get(f"{address}/cards/{bar['id']}", params={"business_date": "2026-03-29"}).json() == {
        "state": "empty", "reason": "There is no data on or before this date."}
    preview = {**BAR, "query": {**BAR["query"], "request": {"group_by": [["sold_on", "month"]], "values": [[None, "count"]]}}}
    assert client.post("/api/dashboards/preview", json=preview).json()["result"]["rows"][0] == {"sold_on_month": "2026-03", "count": 3, "wekalp_level": 1}

    # the cards are moved, one is changed, the page is renamed and made the first page
    spots = {bar["id"]: {"x": 3, "y": 0, "w": 6, "h": 2}, figure["id"]: {"x": 0, "y": 0, "w": 3, "h": 1}}
    assert {card["id"]: card["position"] for card in client.put(f"{address}/layout", json={"positions": spots}).json()["cards"]} == spots
    donut = client.put(f"{address}/cards/{bar['id']}", json={"show_as": "donut", "size": "lg", "title": "By region"}).json()
    assert (donut["show_as"], donut["size"], donut["title"], donut["query"], donut["position"]) == ("donut", "lg", "By region", BAR["query"], spots[bar["id"]])
    changed = client.put(address, json={"title": "Sales today", "is_default": True}).json()
    assert (changed["title"], changed["is_default"]) == ("Sales today", True)
    assert client.get("/api/dashboards").json()["pages"][0]["id"] == page["id"]  # the first page comes first

    # what cannot be worked out is refused when it is saved, and a wrong card never fails the page
    for wrong in ({**BAR, "query": {"table": "no_such_table", "request": {}}}, {**BAR, "kind": "sql"}, {**BAR, "show_as": "pie"}):
        assert client.post(f"{address}/cards", json=wrong).status_code == 400
    assert client.put(f"{address}/cards/{bar['id']}", json={"query": {"table": SALES}}).status_code == 400
    broken = client.post(f"{address}/cards", json={**BAR, "query": {**BAR["query"], "request": {"group_by": ["colour"], "values": [["amount", "sum"]]}}}).json()
    answer = client.get(f"{address}/cards/{broken['id']}").json()
    assert answer["state"] == "error" and "colour" in answer["reason"]
    assert client.get(f"{address}/cards/{figure['id']}").json()["state"] == "ok"

    assert client.delete(f"{address}/cards/{broken['id']}").status_code == 200
    assert client.get(f"{address}/cards/{broken['id']}").status_code == 404
    assert client.delete(address).status_code == 200
    assert page["id"] not in [one["id"] for one in client.get("/api/dashboards").json()["pages"]]


def test_a_shared_page_shows_each_viewer_only_what_that_viewer_may_see(client, anonymous, tables):
    page = client.post("/api/dashboards", json={"title": f"Shared {uuid.uuid4().hex[:6]}"}).json()
    address = f"/api/dashboards/{page['id']}"
    sales = client.post(f"{address}/cards", json=BAR).json()
    stock = client.post(f"{address}/cards", json={**BAR, "title": "Stock", "query": {**BAR["query"], "table": STOCK}}).json()
    margin = client.post(f"{address}/cards", json={**FIGURE, "title": "Margin", "query": {**FIGURE["query"], "column": "margin"}}).json()
    viewer, viewer_name = person(client, VIEWER_ROLE)
    stranger, _ = person(client, f"role_{uuid.uuid4().hex[:8]}")
    assert page["id"] not in [one["id"] for one in viewer.get("/api/dashboards").json()["pages"]]  # not shared yet
    assert viewer.get(f"{address}/cards/{sales['id']}").status_code == 400

    assert client.put(address, json={"shared_with": [VIEWER_ROLE]}).json()["shared_with"] == [VIEWER_ROLE]
    seen = [one for one in viewer.get("/api/dashboards").json()["pages"] if one["id"] == page["id"]]
    assert seen and (seen[0]["can_edit"], seen[0]["owner"], len(seen[0]["cards"])) == (False, "administrator", 3)

    # the same cards, worked out for the viewer: only the North rows, no stock, no margin
    assert sums(client.get(f"{address}/cards/{sales['id']}").json()) == {None: 450, "North": 200, "South": 250}
    assert sums(viewer.get(f"{address}/cards/{sales['id']}").json()) == {None: 200, "North": 200}
    refused = viewer.get(f"{address}/cards/{stock['id']}").json()
    assert refused["state"] == "refused" and "no access" in refused["reason"] and "result" not in refused
    assert client.get(f"{address}/cards/{stock['id']}").json()["state"] == "ok"
    hidden = viewer.get(f"{address}/cards/{margin['id']}").json()
    assert hidden["state"] == "error" and "result" not in hidden  # a hidden column is like a column that is not there
    assert float(client.get(f"{address}/cards/{margin['id']}").json()["result"]["points"][-1]["value"]) == 45

    # the popup offers the viewer only that much
    assert [one["name"] for one in viewer.get("/api/dashboards/choices").json()["tables"] if one["name"] in (SALES, STOCK)] == [SALES]
    assert {SALES, STOCK} <= {one["name"] for one in client.get("/api/dashboards/choices").json()["tables"]}
    assert VIEWER_ROLE in viewer.get("/api/dashboards/choices").json()["roles"]
    assert viewer.get(f"/api/dashboards/choices/{SALES}").json()["columns"] == [
        {"name": "region", "type": "text"}, {"name": "product", "type": "text"}, {"name": "amount", "type": "number"}, {"name": "sold_on", "type": "date"}]
    assert viewer.get(f"/api/dashboards/choices/{STOCK}").status_code == 403
    assert {"name": "margin", "type": "number"} in client.get(f"/api/dashboards/choices/{SALES}").json()["columns"]
    assert viewer.post("/api/dashboards/preview", json={**BAR, "query": {**BAR["query"], "table": STOCK}}).json()["state"] == "refused"

    # a viewer reads only; a stranger does not get in; nobody logged in gets nothing
    for change in (lambda who: who.put(address, json={"title": "Mine now"}), lambda who: who.put(address, json={"shared_with": []}),
                   lambda who: who.delete(address), lambda who: who.post(f"{address}/cards", json=BAR),
                   lambda who: who.put(f"{address}/cards/{sales['id']}", json={"size": "xl"}),
                   lambda who: who.put(f"{address}/layout", json={"positions": {sales["id"]: {"x": 0, "y": 0, "w": 1, "h": 1}}}),
                   lambda who: who.delete(f"{address}/cards/{sales['id']}")):
        assert change(viewer).status_code == 400 and change(stranger).status_code == 400 and change(anonymous).status_code == 401
    assert stranger.get(f"{address}/cards/{sales['id']}").status_code == 400
    assert page["id"] not in [one["id"] for one in stranger.get("/api/dashboards").json()["pages"]]
    assert anonymous.get(f"{address}/cards/{sales['id']}").status_code == 401 and anonymous.get("/api/dashboards").status_code == 401
    unchanged = client.get("/api/dashboards").json()["pages"]
    assert [(one["title"], len(one["cards"])) for one in unchanged if one["id"] == page["id"]] == [(page["title"], 3)]

    # the viewer's own page is the viewer's own; a role without the screen is kept out
    own = viewer.post("/api/dashboards", json={"title": "My view"}).json()
    assert (own["owner"], own["can_edit"]) == (viewer_name, True)
    assert own["id"] not in [one["id"] for one in client.get("/api/dashboards").json()["pages"]]
    client.put("/api/roles", json={"name": VIEWER_ROLE, "screens": []})
    assert viewer.get("/api/dashboards").status_code == 403 and viewer.get(f"{address}/cards/{sales['id']}").status_code == 403
    client.delete(address)


def over(group, **request) -> dict:
    """A card over a range of dates: from the start of March up to the date picked on the page."""
    return {**BAR, "query": {"table": SALES, "from": "2026-03-01", "to": "{business_date}",
                             "request": {"group_by": [group], "values": [["amount", "sum"]], **request}}}


def test_a_card_reads_the_latest_data_on_or_before_the_date_or_a_range_of_dates(client, tables):
    page = client.post("/api/dashboards", json={"title": f"Months {uuid.uuid4().hex[:6]}"}).json()
    address = f"/api/dashboards/{page['id']}"
    cards = {name: client.post(f"{address}/cards", json=card).json()["id"] for name, card in (
        ("bar", BAR), ("figure", FIGURE), ("days", over("wekalp_date")), ("months", over(["wekalp_date", "month"])),
        ("best", over("product", order={"by": "sum_amount", "direction": "down", "first": 1})),
        ("north", over("wekalp_date", filters=[["region", "in", ["North"]], ["amount", "between", [60, 500]]])))}
    show = lambda who, name, day=None: who.get(f"{address}/cards/{cards[name]}", params={"business_date": day} if day else None).json()

    # a date between two dates of data shows the latest data before it, and says which date that is
    late = show(client, "bar", "2026-04-15")
    assert sums(late) == {None: 450, "North": 200, "South": 250} and late["made_from"]["data_date"] == "2026-03-31"
    points = show(client, "figure", "2026-04-15")["result"]["points"]  # the figure and its trend end at that same date
    assert [(one["label"], float(one["value"])) for one in points] == [("2026-03-30", 300), ("2026-03-31", 450)]
    assert show(client, "figure", "2026-03-29") == {"state": "empty", "reason": "There is no data on or before this date."}

    # a range: every date of data in it, totalled as one, the date of the data a column to group by
    days = show(client, "days")
    assert [(row["wekalp_date"], float(row["sum_amount"])) for row in days["result"]["rows"]] == [("2026-03-30", 300), ("2026-03-31", 450), (None, 750)]
    assert days["made_from"] == {"table": "Sales", "dates": [
        {"table": "Sales", "data_date": day, "data_version": 1, "definition_version": 1} for day in ("2026-03-30", "2026-03-31")]}
    assert [(row["wekalp_date_month"], float(row["sum_amount"])) for row in show(client, "months")["result"]["rows"]] == [("2026-03", 750), (None, 750)]
    assert len(show(client, "days", "2026-03-30")["made_from"]["dates"]) == 1  # up to the date picked on the page
    assert show(client, "days", "2026-02-28") == {"state": "empty", "reason": "There is no data between these dates."}

    # the first one only: the engine cut it, the grand total is still that of both products, and the card can say "1 of 2"
    best = show(client, "best")["result"]
    assert [(row["product"], float(row["sum_amount"])) for row in best["rows"]] == [("Tea", 450), (None, 750)] and best["group_count"] == 2
    assert sums(show(client, "bar"))[None] == 450 and show(client, "bar")["result"]["group_count"] is None  # a card without an order
    # filters apply together, on every date of the range
    assert [float(row["sum_amount"]) for row in show(client, "north")["result"]["rows"]] == [100, 150, 250]

    # the same shared page for a viewer of the North rows, and for one who sees the product only masked
    client.put(address, json={"shared_with": [VIEWER_ROLE, MASKED_ROLE]})
    viewer, _ = person(client, VIEWER_ROLE)
    masked, _ = person(client, MASKED_ROLE)
    assert [float(row["sum_amount"]) for row in show(viewer, "days")["result"]["rows"]] == [100, 200, 300]
    assert [(row["product"], float(row["sum_amount"])) for row in show(viewer, "best")["result"]["rows"]] == [("Tea", 250), (None, 300)]
    assert [float(row["sum_amount"]) for row in show(masked, "days")["result"]["rows"]] == [300, 450, 750]
    hidden = show(masked, "best")  # grouped by the masked column: not worked out, and nothing of it shown
    assert hidden["state"] == "error" and "result" not in hidden
    assert hidden["reason"] == "This card uses a column you may not see."
    for who, column in ((viewer, "margin"), (masked, "product")):  # a filter on a hidden or a masked column would tell its value
        for card in (over("region", filters=[[column, "in", ["Tea", 10]]]),
                     {**BAR, "query": {**BAR["query"], "request": {**BAR["query"]["request"], "filters": [[column, "not_empty"]]}}},
                     {**FIGURE, "query": {**FIGURE["query"], "filters": [[column, "not_empty"]]}}):
            answer = who.post("/api/dashboards/preview", json=card).json()
            assert answer["state"] == "error" and "result" not in answer, answer
            assert answer["reason"] == "This card uses a column you may not see."

    # the card window: no masked or hidden column in its choices, and the values of a filter as that user may see them
    names = lambda who: [one["name"] for one in who.get(f"/api/dashboards/choices/{SALES}").json()["columns"]]
    assert names(masked) == ["region", "amount", "margin", "sold_on"] and "margin" not in names(viewer) and "product" in names(client)
    values = lambda who, column: who.get(f"/api/dashboards/values/{SALES}", params={"column": column})
    assert values(client, "region").json() == {"values": ["North", "South"], "more": False}
    assert values(viewer, "region").json() == {"values": ["North"], "more": False}
    assert values(client, "product").json()["values"] == ["Coffee", "Tea"]
    assert values(masked, "product").status_code == 400 and values(viewer, "margin").status_code == 400
    assert values(viewer, "region").status_code == 200 and values(client, "region").status_code == 200
    stranger, _ = person(client, f"role_{uuid.uuid4().hex[:8]}")
    assert values(stranger, "region").status_code == 403 and client.get("/api/dashboards/values/no_such_table", params={"column": "x"}).status_code == 404

    # a card saved before ranges, filters and orders were there is stored and shown as it was
    stored = {one["id"]: one["query"] for one in next(one for one in client.get("/api/dashboards").json()["pages"] if one["id"] == page["id"])["cards"]}
    assert stored[cards["bar"]] == BAR["query"] and stored[cards["figure"]] == FIGURE["query"]
    client.delete(address)


def test_a_range_over_two_definitions_and_a_viewer_with_no_row_on_the_date_found(client, tables, monkeypatch):
    table, role = f"starter_test_{uuid.uuid4().hex[:6]}", f"starter_test_{uuid.uuid4().hex[:6]}"
    monkeypatch.setattr(access, "DASHBOARDS", {table: {"title": "Shops", "item": ("source", table), "definition": ("source", table)}})
    monkeypatch.setattr(access, "DATA", {table: {"title": "Shops", "columns": ["region", "amount", "channel"]}})
    old, new = [Column("region", "string"), Column("amount", "integer")], [Column("region", "string"), Column("amount", "integer"), Column("channel", "string")]
    with Session(settings.engine()) as db:
        core = settings.core_settings()
        for start, day, columns, rows in (("2026-01-01", "2026-01-31", old, [{"region": "East", "amount": 5}, {"region": "West", "amount": 7}]),
                                          ("2026-02-01", "2026-02-28", new, [{"region": "West", "amount": 9, "channel": "web"}])):
            definition = save_definition(db, "source", table, {"columns": [one.name for one in columns]}, start)
            write_versioned(read_rows(rows, core, columns).table, core, db, "source", table, day, f"data/{table}", definition_id=definition.id)
        create_role(db, role)
        grant_data(db, table, role=ADMIN_ROLE)
        grant_data(db, table, role=role, rows=[("region", "=", "East")])
        db.commit()
    show = lambda who, group, **more: who.post("/api/dashboards/preview", json={"kind": "totals", "query": {
        "table": table, "request": {"group_by": group, "values": [["amount", "sum"]]}, **more}}).json()

    both = show(client, ["channel"], **{"from": "2026-01-01", "to": "2026-12-31"})  # each date under the definition in force on it
    assert [(one["data_date"], one["definition_version"]) for one in both["made_from"]["dates"]] == [("2026-01-31", 1), ("2026-02-28", 2)]
    assert [(row["channel"], row["sum_amount"]) for row in both["result"]["rows"]] == [("web", 9), (None, 12), (None, 21)]
    assert both["result"]["notes"] == ["channel is not in the data of 1 of these 2 dates (the first is 2026-01-31). It counts as empty there."]
    assert show(client, ["region"], date="2026-02-10")["made_from"]["definition_version"] == 1  # the one of the date found, not of the date picked

    east, _ = person(client, role)  # has rows in January only: the latest date is February, and January is not shown in its place
    figure = lambda **more: east.post("/api/dashboards/preview", json={"kind": "trend", "query": {"table": table, "figure": "count", "points": 2, **more}}).json()
    for empty in (show(east, ["region"], date="2026-03-15"), show(east, [], date="2026-03-15"), figure(), figure(column="amount", figure="sum")):
        assert (empty["state"], empty["made_from"]["data_date"]) == ("empty", "2026-02-28"), empty
    assert figure(filters=[["amount", ">", 100]])["result"]["points"][-1]["value"] == 0  # a count that a filter brought to 0 is an answer

    few = dataclasses.replace(settings.core_settings(), limits=dataclasses.replace(settings.core_settings().limits, read_max_dates=1))
    monkeypatch.setattr(settings, "core_settings", lambda: few)
    many = show(client, ["region"], **{"from": None, "to": None})
    assert many["state"] == "error" and "At most 1 can be read in one go" in many["reason"]
