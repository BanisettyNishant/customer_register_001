# What this app must do

In short: The bank's branches send their customer accounts every month. Data officers load and check the files, every version is kept, and viewers look at them.

| No. | Requirement | Task | Asked on |
|---|---|---|---|
| 1 | Load a CSV or Excel file of customer accounts for a month. It is kept as a new version of that month, and earlier versions stay. | The user can load a month's file as a new version | 31 Dec 2026 |
| 2 | A file that breaks a check is refused as a whole and nothing of it is kept. The checks: all eight columns are there, the account number is 10 digits and not empty, an account number appears only once, account type and status are on their lists, the opening date is written exactly as dd-mm-yyyy (two digits, two digits, four digits, so 5-1-2020 or 05-01-20 is refused; a date cell of Excel is accepted) and not in the future, the balance is an amount with at most two decimals and not negative, the mobile is 10 digits. | The user can load a month's file as a new version | 31 Dec 2026 |
| 3 | For a refused file the user sees each reason with the number of rows that fail, and can download the failing rows with the reason beside each. | The user can load a month's file as a new version | 31 Dec 2026 |
| 4 | A dormant account with a balance above 10,00,000 only gives a warning. The file is loaded, and the version shows the number of warnings with the rows behind them. | The user can load a month's file as a new version | 31 Dec 2026 |
| 5 | A large file loads behind. The user sees how far it is, can go to other screens meanwhile, and sees when it is finished or why it failed. A list shows the work of today with its state. | The user can load a month's file as a new version | 31 Dec 2026 |
| 6 | The home page shows the months, each with its latest version, its number of rows and its number of warnings. | The user can see the months and all versions of a month | 31 Dec 2026 |
| 7 | See the versions of a month, newest first: number, loaded by whom and when, number of rows, number of files in it, and whether it is deleted. | The user can see the months and all versions of a month | 31 Dec 2026 |
| 8 | Open a version and look at its rows, page by page, with a search on account number and filters on branch, account type and status. | The user can open a version, search and filter its rows | 31 Dec 2026 |
| 9 | On every screen and in every download the mobile shows only its last four digits. | The user can open a version, search and filter its rows | 31 Dec 2026 |
| 10 | A Data officer may load files. A Viewer may look and may not load. | The user can load a month's file as a new version | 31 Dec 2026 |
| 11 | On an opened version, the Warnings box has an orange outline when there is at least one warning. | The user can open a version, search and filter its rows | 31 Dec 2026 |
| 12 | Load a file for a month and choose to add its rows to the latest version of that month, for a branch that sent late. The version keeps its number and shows one more file. | The user can add a late branch's rows to the latest version | 31 Dec 2026 |
| 13 | A late file goes through the same checks. An account number that is already in the version is refused too. Only the late file is refused, the version stays as it was. | The user can add a late branch's rows to the latest version | 31 Dec 2026 |
| 14 | Delete a version with a reason. It stays on the list as deleted, with the reason and who deleted it, and the version before it counts as the latest. | The user can delete a version and restore it | 31 Dec 2026 |
| 15 | Restore a deleted version. It comes back under the same number. | The user can delete a version and restore it | 31 Dec 2026 |
| 16 | Show on a row gives the full mobile number of that one account. | The user can see one full mobile number, on record | 31 Dec 2026 |
| 17 | Every look at a full mobile is written down with who, when and which account, and can be seen in the Audit list. The number itself is not written there. | The user can see one full mobile number, on record | 31 Dec 2026 |
| 18 | Compare two versions of the same month or of two months: accounts added, removed and changed, with the old and the new value side by side. | The user can compare two versions | 31 Dec 2026 |
| 19 | Download a version, or the result of a comparison, to Excel. A large file is made behind and is on the list of today's work. A comparison holds at most 3,00,000 accounts and says so when there are more. | The user can download a version or a comparison to Excel | 31 Dec 2026 |
| 20 | A Data officer may also delete, restore and show a full mobile. A Viewer may compare and download, and may not load, delete, restore or show. | The user can delete a version and restore it | 31 Dec 2026 |
| 21 | An empty customer name, branch code, opening date or balance is accepted and counts as a warning. The version shows for each kind of warning its number and the rows behind it. | The user can load a month's file as a new version | 31 Dec 2026 |
| 22 | The sent file itself is removed once it is loaded, refused or cancelled, because it holds the mobiles in full. The stored version and the failing rows stay. | The user can load a month's file as a new version | 31 Dec 2026 |
| 23 | An administrator changes the allowed account types and statuses on the Lists screen, and files are checked against them. Each month is checked against the lists as they stood at the end of that month, so a type added today does not count for an earlier month. | The user can load a month's file as a new version | 31 Dec 2026 |
| 24 | A column of the file beyond the eight is left out, and the list of today's work names it. | The user can load a month's file as a new version | 31 Dec 2026 |
| 25 | A Data officer may open the Audit list. A Viewer may not. | The user can see one full mobile number, on record | 31 Dec 2026 |
| 26 | When an administrator hides or masks a column for a role on the Users screen, the rows of a version still open for that role, without a search or filter on that column. The rows and warnings at the top of an opened version are counted as far as the user may see them; the month lists show the figures of the whole version and say so. | The user can open a version, search and filter its rows | 31 Dec 2026 |
