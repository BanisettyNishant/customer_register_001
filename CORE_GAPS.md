# What core was missing

When the app needs something core does not have, do not change core and do not work around it silently.
Write it here, one entry each, and build the missing piece in the app.

| Date | What was needed | Where the app built it instead |
|---|---|---|
| 31 Dec 2026 | A place for why a load was refused, with its number of failing rows and their file, and for the warnings of each file of a version. A failed job keeps only a message, and a version's details are only those of its first file. | The table `loads` in `backend/app/tables.py` |
| 31 Dec 2026 | A standard part to pick a month | `MonthPick` in `frontend/src/parts.jsx` |
| 31 Dec 2026 | A standard part that shows how far a piece of work is | `Progress` in `frontend/src/parts.jsx` |
| 31 Dec 2026 | Own headings in the file of failing rows: core names them `wekalp_row` and `wekalp_faults` | `failing_rows` in `backend/app/accounts_api.py` renames them before the file is written |
| 31 Dec 2026 | A place for the reason a version was deleted. `remove_version` takes who, not why | The table `deletions` in `backend/app/tables.py` |
| 31 Dec 2026 | A comparison of an encrypted column that shows its values. `compare_versions` gives them as stored, so the masked mobile cannot be read from it | `compare` in `backend/app/accounts.py` reads the shown rows again, decrypted and masked |
| 31 Dec 2026 | A download that is made in the background and still is on the list of downloads | `made_behind` in `backend/app/accounts_api.py` and `DownloadBehind` in `frontend/src/parts.jsx` |
| 31 Dec 2026 | A standard part to choose one of a few explained options | `Choice` in `frontend/src/parts.jsx` |
