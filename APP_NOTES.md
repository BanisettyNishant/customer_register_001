# Notes of this app

The coding agent's own notes for the next session on this app: decisions the user made, names that were chosen, things to remember. `AGENTS.md` is the same for every app and is never changed: what is special about this app goes here.

## The plan (agreed 31 December 2026, one phase at a time: the user tests, then says continue)

1. **Load and look**: load a month's file as a new version; months on the home page and the versions of a month; open a version, search and filter.
2. **Correct and protect**: add a late branch's rows to the latest version; delete with a reason and restore under the same number; Show one full mobile, written to the audit trail.
3. **Compare and download**: compare two versions; download a version or a comparison to Excel. Large downloads go on behind.

Not needed now: approval by a second person, messages, reports, any calculation.

The user tested phase 1 and asked for phases 2 and 3 in one go (31 December 2026).

## Decisions

- Customer: Kesar Valley Bank. Name on screen "Customer Register", main colour #b45309 (the logo's yellow is too bright under white text), glow #fbbf24.
- "Latest version" is the newest one that is not deleted. Late rows that break a check refuse only the late file.
- A month is stored under its last day. The stored columns have the names of the customer's file ("Account number"), so screens and downloads need no second set of names.
- The checks run on the file as text, so the failing rows show the value as it was written. CSV and Excel have their own set of rules (core's stage), because Excel hands over a date cell in another form.
- An empty name, branch code, opening date or balance is accepted with a warning (the user's choice on 31 December 2026). Core's filters only combine with "and", so each kind of warning has its own list on the version. A row with two kinds counts as two warnings.
- A column the file has beyond the eight is left out, and the list of today's work names it.
- The rules are saved once by `starting_data`. A changed text or condition in `accounts.py` does not reach an app that already runs: save the rule again with its `rule_id`.
- A late file is matched against the stored accounts first. The result is a helper column ("Found in the version") that one more rule reads (stages `csv_late`, `xlsx_late`), so the reason and the failing rows work as for every other check. The helper column is never stored.
- A comparison finds a changed mobile also when the last four digits are the same: the screen then says "other digits changed".
- A comparison shows the first 500 accounts of each kind on screen. The download has them all.
- A deleted version can still be opened. It cannot be compared or downloaded until it is restored.
- A look at a full mobile is the audit action `show_mobile` on the account number. The mobile is never written there.
- The Data officer also has the Audit screen: "everything above" includes the list of who did what.
- After a change of the tables run `python flywheel.py setup` before the app is started again. A start alone does not create a new table, and the tests do not notice, because they create theirs.
- The bank's logo is larger than in the standard look and the name stands under it in the menu, because "Customer Register" was cut off beside it. The user chose to keep this (31 December 2026).
- The opening date must be written in full as dd-mm-yyyy (the user's decision, 31 December 2026). In Excel a text cell written as 2020-01-05 is accepted too, because a date cell of Excel arrives in just that form and the two cannot be told apart.
- The checks on a file stand in the app's data. A start brings one up to date when its condition changed in the code. When a screen to change checks is ever built, this must go.
- An uploaded file is removed when its load ends. Its path stands in the details of the job on core's list, for which `background` in `backend/app/jobs.py` takes `details` (review 1, point 1). The timer `old_uploads` removes the file of a load that was cancelled or cut off.

## Build times

- Phase 1: 6 minutes for 10 requirement rows (31 December 2026).
- Phases 2 and 3 together: 8 minutes for 9 requirement rows (31 December 2026).
