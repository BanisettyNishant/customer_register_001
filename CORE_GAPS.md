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
| 31 Dec 2026 | A filter of stored data that joins conditions with "or", to list the rows behind all warnings together | `WARNED` in `backend/app/accounts.py`: one list of rows for each kind of warning, written beside the rule |
| 31 Dec 2026 | A data quality rule that compares the file with stored data, to refuse a late account that is in the version already | `check_and_store` in `backend/app/accounts.py` matches the lists first and gives the rule a helper column |
| 31 Dec 2026 | A comparison written to a file without its rows in memory. `compare_versions` and `download_rows` hand them over as lists | `IN_A_FILE` in `backend/app/accounts_api.py` limits it to 3,00,000 accounts and tells the user when it is cut |
| 31 Dec 2026 | A way to ask which columns a user sees in full, to offer a search and filters only on these | `seen_in_full` in `backend/app/accounts.py` tries a small read for each column |
