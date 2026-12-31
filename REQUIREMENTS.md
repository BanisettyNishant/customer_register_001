# What this app must do

The coding agent keeps this list. Every request of the user that changes what the app does adds or changes a row, in the user's own plain words, in the same step as the code. One row is one thing a user can do or see, with the task it belongs to. The Task column holds the task's name in words ("The user can ..."), never a bare number: the customer reads it as a heading of the test document. Every row gets its test cases when the app is tested.

In short: The bank's branches send their customer accounts every month. Data officers load and check the files, every version is kept, and viewers look at them.

After "In short:" stand one or two plain sentences on what this app is for and who uses it, on that same line.

| No. | Requirement | Task | Asked on |
|---|---|---|---|
| 1 | Load a CSV or Excel file of customer accounts for a month. It is kept as a new version of that month, and earlier versions stay. | The user can load a month's file as a new version | 31 Dec 2026 |
| 2 | A file that breaks a check is refused as a whole and nothing of it is kept. The checks: all eight columns are there, the account number is 10 digits and not empty, an account number appears only once, account type and status are on their lists, the opening date is not in the future, the balance is not negative, the mobile is 10 digits. | The user can load a month's file as a new version | 31 Dec 2026 |
| 3 | For a refused file the user sees each reason with the number of rows that fail, and can download the failing rows with the reason beside each. | The user can load a month's file as a new version | 31 Dec 2026 |
| 4 | A dormant account with a balance above 10,00,000 only gives a warning. The file is loaded, and the version shows the number of warnings with the rows behind them. | The user can load a month's file as a new version | 31 Dec 2026 |
| 5 | A large file loads behind. The user sees how far it is, can go to other screens meanwhile, and sees when it is finished or why it failed. A list shows the work of today with its state. | The user can load a month's file as a new version | 31 Dec 2026 |
| 6 | The home page shows the months, each with its latest version, its number of rows and its number of warnings. | The user can see the months and all versions of a month | 31 Dec 2026 |
| 7 | See the versions of a month, newest first: number, loaded by whom and when, number of rows, number of files in it, and whether it is deleted. | The user can see the months and all versions of a month | 31 Dec 2026 |
| 8 | Open a version and look at its rows, page by page, with a search on account number and filters on branch, account type and status. | The user can open a version, search and filter its rows | 31 Dec 2026 |
| 9 | On every screen and in every download the mobile shows only its last four digits. | The user can open a version, search and filter its rows | 31 Dec 2026 |
| 10 | A Data officer may load files. A Viewer may look and may not load. | The user can load a month's file as a new version | 31 Dec 2026 |
| 11 | On an opened version, the Warnings box has an orange outline when there is at least one warning. | The user can open a version, search and filter its rows | 31 Dec 2026 |
