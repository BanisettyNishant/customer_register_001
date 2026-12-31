"""The user can load a month's file as a new version."""

import datetime

import duckdb
import pytest
from sqlalchemy.orm import Session
from wekalp_core.data_quality import list_rules, save_rule

from accounts_help import (ASHA, COLUMNS, GOOD, HEADER, KIRAN, MEENA, MOBILES, RAVI, as_csv, as_excel, excel, load, months, nobody, numbers, officer,  # noqa: F401
                           reasons, row, rows, send, sent_files, versions, viewer, work, written)
from app import accounts, jobs, settings, timers


@pytest.mark.case("unit", 1)
def test_a_csv_file_becomes_a_version(officer):
    """Load a CSV file with 3 accounts for March 2026.

    It is kept as version 1 of March 2026 with 3 rows, and every value is as it was in the file."""
    done = load(officer, "2026-03", GOOD)
    assert (done["status"], done["result"]["version"], done["result"]["rows"]) == ("completed", 1, 3)
    first = rows(officer, "2026-03")["rows"][0]
    assert first == {"Account number": "0012345678", "Customer name": "Asha Rao", "Branch code": "BR001", "Account type": "Savings",
                     "Opened on": "2020-01-05", "Balance": 1500.5, "Mobile": "XXXXXX3210", "Status": "Active"}


@pytest.mark.case("unit", 1)
@pytest.mark.parametrize("real_dates", [False, True])
def test_an_excel_file_becomes_a_version(officer, tmp_path, real_dates):
    """Load an Excel file with 3 accounts, once with the dates and balances as text and once as real dates and numbers.

    Both are kept with 3 rows, with the right opening date and balance."""
    month = "2026-01" if real_dates else "2026-02"
    done = work(officer, send(officer, month, as_excel(tmp_path, GOOD, real_dates), "accounts.xlsx").json()["job"])
    assert done["status"] == "completed", done
    found = rows(officer, month)["rows"]
    assert [(one["Account number"], one["Opened on"], one["Balance"]) for one in found] == [
        ("0012345678", "2020-01-05", 1500.5), ("1234567890", "2021-08-17", 2500000.0), ("2234567890", "2022-02-01", 1000000.0)]


@pytest.mark.case("unit", 1)
def test_a_second_file_is_a_new_version(officer):
    """Load a corrected file for a month that has a version already.

    It becomes version 2, and version 1 stays with its own rows."""
    load(officer, "2024-01", GOOD)
    assert load(officer, "2024-01", GOOD[:2], "corrected.csv")["result"]["version"] == 2
    assert (len(numbers(officer, "2024-01", 1)), len(numbers(officer, "2024-01", 2))) == (3, 2)


@pytest.mark.case("edge", 1)
def test_the_same_file_twice(officer):
    """Load the very same file two times for the same month.

    There are two versions with the same rows. The accounts are not doubled inside a version."""
    load(officer, "2024-02", GOOD)
    load(officer, "2024-02", GOOD)
    assert [(one["version"], one["rows"]) for one in versions(officer, "2024-02")] == [(2, 3), (1, 3)]


@pytest.mark.case("unit", 2)
@pytest.mark.parametrize("column", COLUMNS)
def test_every_column_must_be_there(officer, column):
    """Load a file that lacks one of the eight columns. Tried once for each column.

    The file is refused, the reason names the missing column, and nothing is kept."""
    at = COLUMNS.index(column)
    cut = lambda line: ",".join(value for place, value in enumerate(line.split(",")) if place != at)
    assert reasons(load(officer, "2024-03", [cut(one) for one in GOOD], header=cut(HEADER))) == {f"The column {column} is missing": None}
    assert "2024-03" not in months(officer)


WRONG = [
    ({"Account_number": "123456789"}, "Account number is empty or not 10 digits"), ({"Account_number": "12345678901"}, "Account number is empty or not 10 digits"),
    ({"Account_number": "12345A7890"}, "Account number is empty or not 10 digits"), ({"Account_number": ""}, "Account number is empty or not 10 digits"),
    ({"Account_type": "Loan"}, "Account type is not on the list of allowed values"), ({"Account_type": ""}, "Account type is empty"),
    ({"Status": "Frozen"}, "Status is not on the list of allowed values"), ({"Status": ""}, "Status is empty"),
    ({"Opened_on": written(datetime.date.today() + datetime.timedelta(days=1))}, "Opened on is in the future"),
    ({"Opened_on": "31-02-2020"}, "Opened on is not a date written as dd-mm-yyyy"), ({"Opened_on": "2020/01/05"}, "Opened on is not a date written as dd-mm-yyyy"),
    *(({"Opened_on": text}, "Opened on is not a date written as dd-mm-yyyy") for text in ("5-1-2020", "05-1-2020", "5-01-2020", "05-01-20", "2020-01-05")),
    ({"Balance": "-0.01"}, "Balance is negative"), ({"Balance": "abc"}, "Balance is not an amount with at most two decimals"),
    ({"Balance": "10.123"}, "Balance is not an amount with at most two decimals"),
    ({"Mobile": "987654321"}, "Mobile is empty or not 10 digits"), ({"Mobile": "98765432101"}, "Mobile is empty or not 10 digits"),
    ({"Mobile": ""}, "Mobile is empty or not 10 digits")]


@pytest.mark.case("edge", 2)
@pytest.mark.parametrize("wrong, reason", WRONG, ids=[f"{list(one)[0]} {list(one.values())[0] or 'empty'}" for one, _ in WRONG])
def test_one_wrong_value_refuses_the_whole_file(officer, wrong, reason):
    """Load a file with two good rows and one wrong value, such as an account number of 9 digits, an unknown status, an opening date
    of tomorrow, a balance of -0.01 or a word in place of the balance.

    The whole file is refused with the right reason for 1 row, and the month stays without a version."""
    assert reasons(load(officer, "2024-04", [ASHA, RAVI, row(**wrong)])) == {reason: 1}
    assert "2024-04" not in months(officer)


@pytest.mark.case("unit", 2)
def test_an_account_may_appear_only_once(officer):
    """Load a file in which one account number stands on two rows.

    The file is refused, and the reason counts both rows."""
    assert reasons(load(officer, "2024-04", [ASHA, RAVI, ASHA])) == {"Account number appears more than once": 2}


@pytest.mark.case("unit", 2)
def test_an_excel_file_goes_through_the_same_checks(officer, tmp_path):
    """Load an Excel file with real date cells, one opening date in the future and one negative balance.

    The file is refused with both reasons."""
    bad = [ASHA, row(Opened_on="01-01-2099"), row(Account_number="4444444444", Balance="-5")]
    done = work(officer, send(officer, "2024-04", as_excel(tmp_path, bad, True), "accounts.xlsx").json()["job"])
    assert reasons(done) == {"Opened on is in the future": 1, "Balance is negative": 1}


@pytest.mark.case("edge", 2)
def test_a_short_date_in_an_excel_file(officer, tmp_path):
    """Load an Excel file with the opening dates 5-1-2020 and 05-01-20 written as text, then one with the same day as a real date cell.

    The first is refused with 2 rows for the date. The second is accepted with 5 January 2020."""
    short = [ASHA, row(Opened_on="5-1-2020"), row(Account_number="4444444444", Opened_on="05-01-20")]
    done = work(officer, send(officer, "2023-08", as_excel(tmp_path, short), "accounts.xlsx").json()["job"])
    assert reasons(done) == {"Opened on is not a date written as dd-mm-yyyy": 2}
    assert work(officer, send(officer, "2023-08", as_excel(tmp_path, [ASHA], True), "accounts.xlsx").json()["job"])["status"] == "completed"
    assert rows(officer, "2023-08")["rows"][0]["Opened on"] == "2020-01-05"


@pytest.mark.case("edge", 2)
def test_an_app_that_was_set_up_before_gets_the_strict_date_check(officer):
    """Put the earlier, looser date check back, as in an app that was set up before the change, and start the app again.

    After the start a file with the date 5-1-2020 is refused, and no check stands there twice."""
    with Session(settings.engine()) as db:
        [old] = [one for one in list_rules(db, *accounts.ITEM, stage="csv") if one.name == "Opened on is a date"]
        save_rule(db, *accounts.ITEM, old.name, "csv", expression="try_strptime(\"Opened on\", '%d-%m-%Y') is not null", message=old.message,
                  rule_id=old.id, columns=accounts.AS_TEXT)
        db.commit()
        assert load(officer, "2023-07", [row(Opened_on="5-1-2020")])["status"] == "completed"
        accounts.starting_data(db)
        db.commit()
        assert len(list_rules(db, *accounts.ITEM, stage="csv")) == len(accounts.RULES["csv"])
    assert reasons(load(officer, "2023-07", [row(Opened_on="5-1-2020")])) == {"Opened on is not a date written as dd-mm-yyyy": 1}


@pytest.mark.case("edge", 2)
def test_values_at_the_limit_are_accepted(officer):
    """Load an account opened today with a balance of 0.00, and an account number that starts with zeros.

    The file is accepted, and the zeros of the account number are kept."""
    done = load(officer, "2024-05", [row(Account_number="0000000001", Opened_on=written(datetime.date.today()), Balance="0.00")])
    assert done["status"] == "completed" and numbers(officer, "2024-05") == ["0000000001"]


@pytest.mark.case("edge", 2)
def test_a_file_without_rows(officer):
    """Load a file that is quite empty, and one that has only the line with the column names.

    Both are refused in plain words, and nothing is kept."""
    assert reasons(load(officer, "2024-04", [])) == {"The file has no rows": None}
    sent = send(officer, "2024-04", b"")
    said = sent.json().get("detail") or work(officer, sent.json()["job"])["message"]
    assert said and "2024-04" not in months(officer)


@pytest.mark.case("edge", 1)
def test_a_file_of_another_type_or_without_a_month(officer):
    """Send a PDF, and send a good file without choosing a real month.

    Both are turned away at once with a message."""
    assert send(officer, "2024-04", b"%PDF-1.4", "accounts.pdf").status_code == 400
    assert send(officer, "2024-13", as_csv(GOOD)).json()["detail"] == "Choose a month."


@pytest.mark.case("unit", 3)
def test_the_reasons_and_the_failing_rows(officer, tmp_path):
    """Load a file with 4 failing rows and 1 good row, then download the failing rows.

    Each reason shows its number of rows. The Excel file has the 4 failing rows, each with its place in the file, the value as it was
    written and every reason beside it, and mobiles with only their last four digits."""
    done = load(officer, "2024-04", [ASHA, ASHA, "12,B,BR001,Savngs,31-02-2020,-5,98765,Activ", ",C,BR001,,01-01-2099,1.239,,", RAVI], "bad.csv")
    assert reasons(done) == {
        "Account number is empty or not 10 digits": 2, "Account number appears more than once": 2, "Account type is empty": 1,
        "Account type is not on the list of allowed values": 1, "Status is empty": 1, "Status is not on the list of allowed values": 1,
        "Opened on is not a date written as dd-mm-yyyy": 1, "Opened on is in the future": 1,
        "Balance is not an amount with at most two decimals": 1, "Balance is negative": 1, "Mobile is empty or not 10 digits": 2}
    made = officer.post(f"/api/accounts/work/{done['id']}/failing-rows")
    found = excel(officer, made.json()["id"], tmp_path)
    assert done["bad_rows"] == 4 and [one["Row in the file"] for one in found] == ["2", "3", "4", "5"]
    assert "Balance is negative" in found[2]["Reason"] and found[2]["Opened on"] == "31-02-2020" and "Status is empty" in found[3]["Reason"]
    assert found[0]["Mobile"] == "XXXXXX3210"


@pytest.mark.case("unit", 4)
def test_a_dormant_account_with_a_high_balance_is_a_warning(officer):
    """Load dormant accounts with a balance of 10,00,000.00, of 10,00,000.01 and of 25,00,000, and an active one of 25,00,000.

    The file is loaded with 2 warnings, and the two dormant accounts above 10,00,000 are the rows behind them."""
    done = load(officer, "2024-06", [RAVI, MEENA, row(Account_number="5555555555", Balance="1000000.01", Status="Dormant"),
                                     row(Account_number="6666666666", Balance="2500000.00")])
    assert (done["status"], done["result"]["warnings"]) == ("completed", 2)
    kind = "Dormant with a balance above 10,00,000"
    assert officer.get("/api/accounts/months/2024-06/versions/1").json()["warned"] == [{"name": kind, "rows": 2}]
    assert numbers(officer, "2024-06", warned=kind) == ["1234567890", "5555555555"]


@pytest.mark.case("edge", 21)
def test_an_empty_field_is_a_warning(officer, tmp_path):
    """Load a file in which one row has no customer name, one no branch code, one no opening date, and one neither balance nor name.

    The file is loaded with 5 warnings. The version shows each kind with its number and its rows."""
    lines = [ASHA, row(Account_number="1000000001", Customer_name=""), row(Account_number="1000000002", Branch_code=""),
             row(Account_number="1000000003", Opened_on=""), row(Account_number="1000000004", Balance="", Customer_name="  ")]
    done = load(officer, "2024-07", lines)
    assert (done["status"], done["result"]["warnings"]) == ("completed", 5), done
    assert officer.get("/api/accounts/months/2024-07/versions/1").json()["warned"] == [
        {"name": "Customer name is empty", "rows": 2}, {"name": "Branch code is empty", "rows": 1},
        {"name": "Opened on is empty", "rows": 1}, {"name": "Balance is empty", "rows": 1}]
    assert numbers(officer, "2024-07", warned="Customer name is empty") == ["1000000001", "1000000004"]
    assert officer.get("/api/accounts/months/2024-07/versions/1/rows", params={"warned": "Another"}).status_code == 400


@pytest.mark.case("unit", 5)
def test_the_user_sees_how_far_a_load_is(officer, monkeypatch):
    """Look at the list of today's work and at another screen while a file is being stored.

    The list shows the load as running, at its fourth step of four. The other screen answers. Afterwards the load is finished."""
    seen, real = {}, accounts.write_versioned

    def in_between(*given, **more):
        seen["work"], seen["months"] = officer.get("/api/accounts/work").json()["work"][0], officer.get("/api/accounts/months").status_code
        return real(*given, **more)
    monkeypatch.setattr(accounts, "write_versioned", in_between)
    done = load(officer, "2024-08", GOOD)
    assert (seen["work"]["status"], seen["work"]["done"], seen["work"]["total"], seen["work"]["step"], seen["months"]) == ("running", 3, 4, "Storing the version", 200)
    assert (done["status"], done["done"]) == ("completed", 4)


@pytest.mark.case("unit", 5)
def test_a_file_of_three_lakh_accounts(officer, tmp_path):
    """Load a file with 3,00,000 accounts.

    All 3,00,000 are kept, the right number of warnings is counted, and the last page opens."""
    path = (tmp_path / "large.csv").as_posix()
    with duckdb.connect() as engine:
        engine.execute(f"""copy (select lpad(cast(i as varchar), 10, '0') as "Account number", 'Customer ' || i as "Customer name", 'BR00' || (i % 9) as "Branch code",
            'Savings' as "Account type", '05-01-2020' as "Opened on", cast(i * 10 as decimal(17,2)) as "Balance", cast(9000000000 + i as varchar) as "Mobile",
            case when i % 1000 = 0 then 'Dormant' else 'Active' end as "Status" from range(300000) as t(i)) to '{path}' (header true)""")
    done = work(officer, send(officer, "2024-09", (tmp_path / "large.csv").read_bytes(), "large.csv").json()["job"])
    assert (done["status"], done["result"]["rows"], done["result"]["warnings"]) == ("completed", 300000, 199)
    assert numbers(officer, "2024-09", page=6000, page_size=50)[-1] == "0000299999"


@pytest.mark.case("unit", 5)
def test_a_refused_file_says_why_on_the_list(officer, viewer):
    """Load a file with a mistake and look at the list of today's work, as the one who loaded it and as another user.

    The list says that the file was refused and why. Another user does not see it on their own list."""
    done = load(officer, "2024-04", [row(Balance="-1")], "wrong.csv")
    assert done["title"] == "Load wrong.csv for April 2024" and "refused" in done["message"] and "Balance is negative" in done["message"]
    assert done["id"] not in [one["id"] for one in viewer.get("/api/accounts/work").json()["work"]]


@pytest.mark.case("edge", 10)
def test_a_viewer_and_nobody_cannot_load(viewer, nobody):
    """Try to load a file as a Viewer, and without being logged in.

    Both are refused, and nothing is kept."""
    assert send(viewer, "2024-10", as_csv(GOOD)).status_code == 403 and send(nobody, "2024-10", as_csv(GOOD)).status_code == 401
    assert "2024-10" not in months(viewer)


@pytest.mark.case("unit", 10)
def test_a_data_officer_loads_and_a_viewer_looks(officer, viewer):
    """Load a file as a Data officer and open it as a Viewer.

    The Data officer's file is kept, and the Viewer sees its rows."""
    assert load(officer, "2024-11", [KIRAN])["status"] == "completed" and numbers(viewer, "2024-11") == ["3334567890"]


@pytest.mark.case("unit", 22)
def test_the_sent_file_is_removed(officer, monkeypatch):
    """Load a good file, a file that is refused, and a file whose storing breaks off with an error.

    After each of them no sent file is left in the storage. The stored version and the failing rows of the refused file are still there."""
    before = sent_files()  # of other checks
    load(officer, "2024-12", GOOD)
    assert sent_files() == before and len(numbers(officer, "2024-12")) == 3
    refused = load(officer, "2024-12", [ASHA, ASHA])
    assert sent_files() == before and officer.post(f"/api/accounts/work/{refused['id']}/failing-rows").status_code == 200
    monkeypatch.setattr(accounts, "write_versioned", lambda *given, **more: 1 / 0)
    assert load(officer, "2024-12", GOOD)["status"] == "failed" and sent_files() == before


@pytest.mark.case("edge", 22)
def test_the_sent_file_of_a_cancelled_load_is_removed(officer, monkeypatch):
    """Send a file and cancel its load while it still waits.

    Nothing is stored. The app removes the sent file by itself at its next clean-up, which runs every 15 minutes."""
    before = sent_files()  # of other checks
    monkeypatch.setattr(jobs, "_run", lambda job_id, work: None)  # the work stays waiting
    job = send(officer, "2023-12", as_csv(GOOD)).json()["job"]
    monkeypatch.undo()
    timers.start("old_uploads")
    assert len(sent_files()) == len(before) + 1  # it still waits, so its file is kept
    assert officer.post(f"/api/jobs/{job}/cancel").status_code == 200
    timers.start("old_uploads")
    assert sent_files() == before and versions(officer, "2023-12") == []


@pytest.mark.case("unit", 23)
def test_an_administrator_changes_the_allowed_values(client, officer):
    """Load a file of this month with the account type "Recurring deposit", add this type on the Lists screen as an administrator, load the
    file again for this month and for an earlier month, then switch the type off and load once more.

    While the type is on the list the file of this month is accepted. Before, after, and for the earlier month it is refused."""
    month = datetime.date.today().strftime("%Y-%m")
    line = row(Account_type="Recurring deposit")
    wrong = {"Account type is not on the list of allowed values": 1}
    assert reasons(load(officer, month, [line])) == wrong
    assert client.post("/api/lists/account_type", json={"code": "Recurring deposit", "label": "Recurring deposit"}).status_code == 200
    assert load(officer, month, [line])["status"] == "completed"
    assert reasons(load(officer, "2023-11", [line])) == wrong
    assert client.put("/api/lists/account_type/Recurring deposit", json={"active": False}).status_code == 200
    assert reasons(load(officer, month, [line])) == wrong
    assert officer.post("/api/lists/account_type", json={"code": "Loan", "label": "Loan"}).status_code == 403


@pytest.mark.case("unit", 24)
def test_a_column_beyond_the_eight(officer):
    """Load a file that has a ninth column "Remarks".

    The file is accepted, the list of today's work names Remarks as left out, and the version does not have it."""
    done = load(officer, "2023-10", [f"{ASHA},Call later"], header=f"{HEADER},Remarks")
    assert done["result"]["left_out"] == ["Remarks"] and "Remarks" not in rows(officer, "2023-10")["rows"][0]
