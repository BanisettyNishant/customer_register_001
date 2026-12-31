# Notes of this app

The coding agent's own notes for the next session on this app: decisions the user made, names that were chosen, things to remember. `AGENTS.md` is the same for every app and is never changed: what is special about this app goes here.

## The plan (agreed 31 December 2026, one phase at a time: the user tests, then says continue)

1. **Load and look**: load a month's file as a new version; months on the home page and the versions of a month; open a version, search and filter.
2. **Correct and protect**: add a late branch's rows to the latest version; delete with a reason and restore under the same number; Show one full mobile, written to the audit trail.
3. **Compare and download**: compare two versions; download a version or a comparison to Excel. Large downloads go on behind.

Not needed now: approval by a second person, messages, reports, any calculation.

## Decisions

- Customer: Kesar Valley Bank. Name on screen "Customer Register", main colour #b45309 (the logo's yellow is too bright under white text), glow #fbbf24.
- "Latest version" is the newest one that is not deleted. Late rows that break a check refuse only the late file.
- A month is stored under its last day. The stored columns have the names of the customer's file ("Account number"), so screens and downloads need no second set of names.
- The checks run on the file as text, so the failing rows show the value as it was written. CSV and Excel have their own set of rules (core's stage), because Excel hands over a date cell in another form.
- An empty name, branch code, opening date or balance is accepted: the requirement names no check for it.
- A column the file has beyond the eight is left out, and the list of today's work names it.
- The rules are saved once by `starting_data`. A changed text or condition in `accounts.py` does not reach an app that already runs: save the rule again with its `rule_id`.
- The Data officer also has the Audit screen: "everything above" includes the list of who did what.

## Build times

- Phase 1: 6 minutes for 10 requirement rows (31 December 2026).
