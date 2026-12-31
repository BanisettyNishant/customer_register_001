# First look before the review, 31 December 2026

`python flywheel.py check`: the checks pass, 0 house-rule findings. The points below come from the fresh reader.

1. An uploaded file stays in the upload folder after the load, stored or refused, with all mobiles readable, while the screen says nothing of a refused file was kept | backend/app/accounts_api.py:80, backend/app/accounts.py:155 | core `files.delete_file` | delete the upload when the load ends in any way, with a check | fix | fixed
2. Downloading a comparison of two very large, very different versions holds all its rows in memory, and a cut at the limit is not told | backend/app/accounts_api.py:266, backend/app/accounts.py:255 | "A cut list says so", core `compare_versions` `example_limit` | a lower limit, "the first N of M", an entry in CORE_GAPS.md | fix | fixed
3. A role for which the account number, account type or status is hidden or masked gets an error on the rows of a version | backend/app/accounts_api.py:122, 140, 158, frontend/src/AccountRows.jsx:62 | AGENTS.md, data access: a grid works when a column is missing or masked | sort, filter and warn only on columns the user sees in full, with a check | fix | fixed
4. When today's work cannot be read, the user sees no message | frontend/src/Accounts.jsx:111 | the user sees it when a call fails | show the message once and keep trying | fix | fixed
5. A download that runs past midnight is reported as failed although it was made | frontend/src/Accounts.jsx:14, frontend/src/parts.jsx:137 | the ready `/api/jobs` | read the state there | fix | fixed
6. Who deleted a version and when is stored twice, and a row count is stored and never read | backend/app/tables.py:15, 29, backend/app/accounts.py:226, 246 | core `file_history` | keep only the reason | fix | fixed
7. One refused file is searched in a list of up to 1,000 pieces of work, so an older one is not found | backend/app/accounts_api.py:106 | core `jobs.get_job` | ask for the one job | fix | fixed
8. The requirement list still has the starter's guidance text, and four things that are built have no row (date and amount format, the Lists screen, Audit for the Data officer, extra columns left out) | REQUIREMENTS.md:3, 7, 12 | AGENTS.md rule 11 | remove the text, add the rows | fix | fixed
9. Two things built around core are not on the list of core gaps (filters only combine with "and"; a rule cannot look at a second table) | CORE_GAPS.md:6 | AGENTS.md rule 8 | add two entries | fix | fixed
10. The logo is larger on the login page and in the menu, and the name stands under it | frontend/src/Shell.jsx:107, frontend/src/main.jsx:50 | AGENTS.md, the standard look | Did you want the bank's logo bigger, with the name under it in the menu, or the standard size and layout? | question | sent as it is: the user keeps the larger logo with the name under it, see APP_NOTES.md

Found while fixing: the app had been started after phase 2 without its setup, so the table for the delete reasons was missing in the app's own data and the lists of months failed there. Setup was run and the lists work. APP_NOTES.md now says to run setup after a change of the tables. | fixed
