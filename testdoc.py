"""The test document. ``python flywheel.py document`` runs every check, takes the pictures of the flows and writes
``test_report/index.html``, the page for sign-off, and ``test_report/results.json``, the same as data. See TESTING.md."""

import datetime
import html
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from xml.etree import ElementTree

from flywheel import BACKEND, FRONTEND, PROJECT, TOP, start, stop, tool

REPORT = TOP / "test_report"
PICTURES, RESULTS = REPORT / "pictures", REPORT / "results.json"
TYPES = {"unit": "Unit", "integration": "Integration", "edge": "Edge case"}
APP = ("http://localhost:5173", "http://localhost:8000/api/health")


def answers(address: str) -> bool:
    try:
        urllib.request.urlopen(address, timeout=2)
        return True
    except OSError:
        return False


def requirements() -> tuple[str, list[dict]]:
    """The line after "In short:" and the rows of REQUIREMENTS.md. A list without a Task column is one task."""
    text = (TOP / "REQUIREMENTS.md").read_text(encoding="utf-8").splitlines()
    about = next((line[9:].strip() for line in text if line.startswith("In short:")), "")
    table = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in text if line.startswith("|")]
    task = table[0].index("Task") if table and "Task" in table[0] else None
    name = lambda words: f"Task {words}" if words.isdigit() else words  # a bare number still gets a word in front
    return about, [{"no": int(row[0]), "requirement": row[1], "task": task is not None and name(row[task]) or "The application"}
                   for row in table if row[0].isdigit()]


def pytest(*what: str) -> int:
    return subprocess.run([tool("poetry"), "run", "pytest", "-q", *what], cwd=BACKEND, env={**os.environ, "APP_ENV": "test"}).returncode


def run_checks() -> tuple[list[dict], dict]:
    """Runs every check. Returns the test cases (the tests that carry a case line) and the count of the other checks."""
    with tempfile.TemporaryDirectory() as temp:
        report = pathlib.Path(temp) / "checks.xml"
        pytest(f"--junitxml={report.as_posix()}")
        if not report.exists():
            sys.exit("Stopped: the checks did not run, so no document was written.")
        cases, others = [], {"Passed": 0, "Failed": 0, "Not run": 0}
        for test in ElementTree.parse(report).iter("testcase"):
            bad = next((child for child in test if child.tag in ("skipped", "failure", "error")), None)
            skipped = bad is not None and bad.tag == "skipped"
            carried = next((one.get("value") for one in test.iter("property") if one.get("name") == "case"), None)
            if carried is None:
                others["Passed" if bad is None else "Not run" if skipped else "Failed"] += 1
                continue
            kind, rows, words = json.loads(carried)
            tried, _, must = (" ".join(part.split()) for part in words.strip().partition("\n\n"))
            cases.append({"type": TYPES.get(kind, kind), "rows": rows, "tried": tried or test.get("name"), "must": must,
                          "result": "Passed" if bad is None else "Not tested" if skipped else "Failed",
                          "why": skipped and (bad.get("message") or "").removeprefix("Skipped: ") or ""})  # a skipped case says why it was not tried
    return cases, others


def take_pictures() -> tuple[dict, str]:
    """Loads the data for the pictures, starts the app on it and lets frontend/flows.mjs walk through it.
    Returns which pictures were taken (name -> yes or no) and, when the step as a whole failed, why."""
    if not (FRONTEND / "flows.mjs").exists():
        return {}, ""
    if any(answers(address) for address in APP):
        sys.exit("Stopped: the app is open. Close it, then run this again: the pictures are taken on their own data.")
    shutil.rmtree(PICTURES, ignore_errors=True)
    PICTURES.mkdir(parents=True)
    if pytest("tests/picture_data.py"):  # a run of its own, from an empty test database: no test data in a picture
        return {}, "the data for the pictures could not be loaded"
    running, taken = start(APP_ENV="test"), PICTURES / "taken.json"
    try:
        for _ in range(60):
            if all(answers(address) for address in APP):
                break
            time.sleep(1)
        subprocess.run([tool("node"), "flows.mjs"], cwd=FRONTEND)
    finally:
        stop(running)
    if not taken.exists():
        return {}, "the step that takes them stopped with an error"
    flows = json.loads(taken.read_text(encoding="utf-8"))
    taken.unlink()
    return flows, ""


def git(*command: str) -> str:
    done = subprocess.run(["git", *command], cwd=TOP, capture_output=True, text=True, encoding="utf-8")
    return done.stdout.strip() if done.returncode == 0 else ""


def changed(saved: dict | None, rows: list[dict], cases: list[dict]) -> str:
    """One short sentence on what this run has that the saved one had not."""
    if saved is None:
        return "The first test run."
    before, known = {row["no"]: row["result"] for row in saved["requirements"]}, {case["tried"] for case in saved["cases"]}
    new = [str(row["no"]) for row in rows if row["no"] not in before]
    more = sum(1 for case in cases if case["tried"] not in known)
    other = [f"{row['no']} ({row['result'].lower()}, was {before[row['no']].lower()})" for row in rows if before.get(row["no"], row["result"]) != row["result"]]
    said = [f"new requirements: {', '.join(new)}"] * bool(new) + [f"{more} new test case{'' if more == 1 else 's'}"] * bool(more) + \
        [f"result changed for requirement {', '.join(other)}"] * bool(other)
    return ("; ".join(said) + ".").capitalize() if said else "Nothing new."


RESULT = ("Passed", "Passed in part", "Failed", "Not tested")


def count(things: list[dict], *names: str) -> dict:
    return {name: sum(1 for one in things if one["result"] == name) for name in names}


def document() -> None:
    about, rows = requirements()
    cases, others = run_checks()
    flows, problem = take_pictures()
    numbers = {}
    for case in cases:  # a case is numbered after its first requirement row: 3.1, 3.2. A flow through several rows: F1, F2
        first = "F" if case["type"] == TYPES["integration"] else case["rows"][0] if case["rows"] else 0
        numbers[first] = numbers.get(first, 0) + 1
        case["no"] = f"F{numbers[first]}" if first == "F" else f"{first}.{numbers[first]}"
    for row in rows:
        mine = {case["result"] for case in cases if row["no"] in case["rows"]}
        row["result"] = "Failed" if "Failed" in mine else "Passed in part" if mine == {"Passed", "Not tested"} else "Passed" if mine == {"Passed"} else "Not tested"
        row["pictures"] = sorted(f"{name}.png" for name, taken in flows.items() if taken and name.startswith(f"{row['no']} "))
        row["missing"] = sorted(name for name, taken in flows.items() if not taken and name.startswith(f"{row['no']} "))
    # One line per real test run: the runs that were saved, and this one. A run repeated before the save takes the place of the one before.
    saved = json.loads(git("show", "HEAD:test_report/results.json") or "null")
    runs = saved["runs"] if saved else []
    runs.append({"no": len(runs) + 1, "on": datetime.datetime.now().strftime("%d %b %Y, %H:%M"), "commit": git("rev-parse", "--short", "HEAD"),
                 "requirements": count(rows, *RESULT), "cases": count(cases, "Passed", "Failed", "Not tested"), "what": changed(saved, rows, cases)})
    pictures = {"taken": sum(flows.values()), "missing": len(flows) - sum(flows.values()), "problem": problem}
    facts = {"version": git("log", "-1", "--format=%h of %cd", "--date=format:%d %b %Y"), "by": git("config", "user.name")}
    REPORT.mkdir(exist_ok=True)
    RESULTS.write_text(json.dumps({"runs": runs, "requirements": rows, "cases": cases, "other_checks": others, "pictures": pictures}, indent=1) + "\n", encoding="utf-8")
    name = json.loads(PROJECT.read_text())["name"].replace("_", " ").capitalize()
    (REPORT / "index.html").write_text(page(name, about, rows, cases, others, runs, pictures, facts), encoding="utf-8")
    now = runs[-1]
    print(f"\nTest document: {REPORT / 'index.html'}")
    print(f"Requirements: {now['requirements']}. Test cases: {now['cases']}. Other checks: {others}.")
    print(f"No pictures were taken: {problem}." if problem else f"Pictures: {pictures['taken']} taken, {pictures['missing']} missing.")


# ---- the page ----

STYLE = """body{font:15px/1.5 Roboto,Segoe UI,Arial,sans-serif;color:#1f2937;max-width:1000px;margin:40px auto;padding:0 24px}
h1{font-size:28px;margin:0}h2{font-size:19px;margin:40px 0 8px}p{margin:4px 0;color:#4b5563}
table{border-collapse:collapse;width:100%;margin:8px 0 16px}th,td{text-align:left;vertical-align:top;padding:7px 10px;border-bottom:1px solid #e5e7eb}
th{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:#6b7280}
.tiles{display:flex;gap:16px;margin:24px 0}.tile{flex:1;border:1px solid #e5e7eb;border-radius:12px;padding:16px}
.tile b{display:block;font-size:26px}.Passed{color:#15803d}.Failed,.gone{color:#b91c1c}.Not{color:#6b7280}.part{color:#b45309}.result{font-weight:500;white-space:nowrap}
.need td{background:#f9fafb;font-weight:500}figure{margin:12px 0 20px}figure img{max-width:100%;border:1px solid #e5e7eb;border-radius:8px}
figcaption,small{font-size:13px;color:#6b7280}small{display:block}.sign td{height:44px;width:25%}@media print{body{margin:0}h2{break-after:avoid}}"""


def cell(text, css: str = "") -> str:
    return f'<td class="{css}">{html.escape(str(text))}</td>'


def result(text: str) -> str:
    return cell(text, f"result {'part' if text == 'Passed in part' else text.split()[0]}")


def table(head: list[str], lines: list[str], css: str = "") -> str:
    return f'<table class="{css}"><tr>{"".join(f"<th>{one}</th>" for one in head)}</tr>{"".join(lines)}</table>'


def must(case: dict) -> str:
    """What must happen, and for a case that was not tried, why not."""
    return f'<td>{html.escape(case["must"])}{f"<small>Not tested: {html.escape(case["why"])}</small>" if case.get("why") else ""}</td>'


def case_lines(cases: list[dict]) -> list[str]:
    return [f"<tr>{cell(case['no'])}{cell(case['type'])}{cell(case['tried'])}{must(case)}{result(case['result'])}</tr>" for case in cases]


def page(name: str, about: str, rows: list[dict], cases: list[dict], others: dict, runs: list[dict], pictures: dict, facts: dict) -> str:
    now = runs[-1]
    tile = lambda number, words, css="": f'<div class="tile"><b class="{css}">{number}</b>{words}</div>'
    seen = f"No pictures were taken: {pictures['problem']}." if pictures["problem"] else \
        f"{pictures['taken']} pictures" + (f", {pictures['missing']} missing" if pictures["missing"] else "") + "."
    parts = [f"<h1>Test results: {html.escape(name)}</h1><p>{html.escape(about)}</p>"
             f"<p>Application version {html.escape(facts['version'] or 'not saved yet')} · Tested by {html.escape(facts['by'] or 'not named')} · Test run {now['no']} · {now['on']}</p>",
             '<div class="tiles">' + tile(len(rows), "requirements") + tile(now["requirements"]["Passed"], "passed", "Passed")
             + tile(now["requirements"]["Passed in part"], "passed in part", "part")
             + tile(now["requirements"]["Failed"], "failed", "Failed") + tile(now["requirements"]["Not tested"], "not tested", "Not") + "</div>",
             f"<p>{len(cases)} test cases: " + ", ".join(f"{sum(1 for case in cases if case['type'] == kind)} {kind.lower()}" for kind in TYPES.values())
             + f". {now['cases']['Passed']} passed, {now['cases']['Failed']} failed, {now['cases']['Not tested']} not tested. "
             + "The standard parts of the application (login, users, audit and the like) "
             + f"have {sum(others.values())} checks of their own: {others['Passed']} passed, {others['Failed']} failed.</p>"
             + f'<p class="{"gone" if pictures["problem"] or pictures["missing"] else ""}">{html.escape(seen)}</p>']
    for task in dict.fromkeys(row["task"] for row in rows):  # one section for each task, in the order of the requirement list
        lines = []
        for row in (row for row in rows if row["task"] == task):
            lines.append(f'<tr class="need">{cell(row["no"])}<td colspan="3">{html.escape(row["requirement"])}</td>{result(row["result"])}</tr>')
            lines += case_lines([case for case in cases if case["type"] != TYPES["integration"] and case["rows"][:1] == [row["no"]]])
            lines += [f'<tr><td colspan="5"><figure><img src="pictures/{urllib.parse.quote(picture)}" alt=""><figcaption>Requirement {html.escape(picture[:-4])}</figcaption></figure></td></tr>'
                      for picture in row["pictures"]]  # the pictures of a requirement stand under its test cases
            lines += [f'<tr><td colspan="5" class="gone">Picture missing: {html.escape(gone.partition(" ")[2])}</td></tr>' for gone in row["missing"]]
        parts.append(f"<h2>{html.escape(task)}</h2>" + table(["No.", "Type", "What is tried", "What must happen", "Result"], lines))
    flows = [case for case in cases if case["type"] == TYPES["integration"]]
    if flows:
        parts.append("<h2>Between the tasks</h2><p>Each of these walks one flow from start to end, through the requirements named.</p>"
                     + table(["No.", "Requirements", "What is tried", "What must happen", "Result"],
                             [f"<tr>{cell(case['no'])}{cell(', '.join(map(str, case['rows'])))}{cell(case['tried'])}{must(case)}{result(case['result'])}</tr>" for case in flows]))
    parts.append("<h2>Test runs</h2>" + table(["Run", "When", "Passed", "In part", "Failed", "Not tested", "Test cases passed", "Test cases failed", "What changed"],
                 [f"<tr>{cell(run['no'])}{cell(run['on'])}" + "".join(cell(run["requirements"].get(one, 0)) for one in RESULT)
                  + f"{cell(run['cases']['Passed'])}{cell(run['cases']['Failed'])}{cell(run.get('what', ''))}</tr>" for run in reversed(runs)]))
    parts.append("<h2>Sign-off</h2>" + table(["Tested by", "Date", "Approved by", "Date"], ["<tr><td></td><td></td><td></td><td></td></tr>"], "sign"))
    return f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Test results: {html.escape(name)}</title><style>{STYLE}</style></head><body>{"".join(parts)}</body></html>\n'
