# FlyWheel app starter

One repository for one application: backend, frontend, and core as a package file in `vendor/`.

1. Open this folder in the AI coding tool (Claude Code or Codex). It reads `AGENTS.md`.
2. Say what you want to build. The tool asks the solution's name and your user name first and runs the setup.
3. The app opens on a login page. Log in with your user name and the first password the tool tells you, and choose your own.
4. The tool starts the app with `python flywheel.py run` and gives the address to open.

Needed on the machine: git, Python 3.12, Poetry, Node 22.

Right after making an app from this starter, the owner of the app checks the approvers in `.github/CODEOWNERS` on the main branch: only their replies on a pull request count.

To put a newer core into the app, an owner of core swaps the file in `vendor/` and the file name in `backend/pyproject.toml`, copies the reviewer's `house_rules.toml` over the one here, then runs `cd backend && poetry lock --regenerate && cd .. && python flywheel.py setup`. While core's version number stays the same, an install that already exists does not notice the new file. After the setup run `backend\.venv\Scripts\python -m pip install --force-reinstall --no-deps vendor\wekalp_core-0.1.0-py3-none-any.whl` (on Linux or macOS use `backend/.venv/bin/python`).

What an existing app must do with this core and starter:

- Take over the starter's ready files, with the app's own lines in `access.py` and `prepare.py` kept. An app that keeps its own `data_access` hands the column names of all definition versions to `access_of` as `known_columns`, as `known_columns(...)` in the starter's `access.py` does.
- In `starting_data`, remove lines such as `if list_grants(db, table): continue` around `grant_data`: core gives a first access one time only, and such a line keeps a role added later without access.
- Look at the Users screen after the first start: an access that names a wrong column is marked there. Remove it and add it again; a wrong masked column or row limit keeps the data closed until then.
- Compare the definition of each table with the columns that are stored: a stored column the definition does not name is hidden from everyone who has a masked column on that table.
