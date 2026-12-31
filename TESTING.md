# How to test the app

The user typed `/flywheel-test`, or asked to test the app. The build left one quick check per task. This is the full testing. It ends in the test document: one page with every requirement, its test cases and their results, which the user reads first and which may go to the customer for sign-off. The rules of `AGENTS.md` stay in force.

1. **Save the work** on the working copy first.
2. **Find what to test.** Read `REQUIREMENTS.md` and, when it is there, `test_report/results.json`, the result of the last test run. Test:
   - every task with a requirement row that has no test case yet,
   - every task whose code changed since the last run: `git diff --name-only <commit of the last run> -- backend/app frontend/src` (the commit stands with the last run in that file) names the changed files,
   - every flow that passes through one of these tasks.

   When the user says "test everything", go through every task. A task that is not built yet is left alone: its rows show as "Not tested".
3. **Write the test cases** in `backend/tests/`, one file per task. A test case is a test with a line above it and a text under its name:

   ```python
   @pytest.mark.case("unit", 3)
   def test_an_upload_keeps_every_row(client):
       """Upload the sample file with 20 suppliers.

       The list shows 20 suppliers, and the upload is seen under Audit."""
   ```

   The line gives the type and the requirement rows the case proves. The text is what the customer reads: what is tried, an empty line, what must happen. Write it in plain business words, with no name of a file, a function or an address.
   Read each requirement part by part: each file type, size, role and condition it names is a part, and each part gets a case that tries it. Prefer trying. A part that cannot be tried here (a file of a few lakh rows, a system that is not at hand) still gets its case, with its line and text, and one more line that says why:

   ```python
   @pytest.mark.case("unit", 3)
   @pytest.mark.skip("No file of that size is at hand.")
   def test_an_upload_of_three_lakh_rows(client):
       """Upload a file with 3,00,000 suppliers.

       Every supplier is in the list."""
   ```

   The document shows such a case as "Not tested" with its reason, and its requirement as "Passed in part", so nobody reads more into "Passed" than was tried.
   - **unit**: one thing of one task. Every requirement row gets at least one. Give the task's quick check its line and text too.
   - **integration**: one flow from start to end through tasks, or requirements, that are connected, where one task uses what another stored. One case for each such flow, with the rows of all its steps.
   - **edge**: for every task, each of these that applies to it: an empty file or an empty field; a wrong value (a wrong date, text where a number belongs); a value at the limit and one just beyond it; the same thing done twice; a user without the right, and nobody logged in. When the requirement does not say what must happen in such a case, ask the user once, with your suggestion.
4. **Load the data for the pictures** in `backend/tests/picture_data.py`: fill its one function, through the client, with what the app would really hold. The files in `samples/`, months of this year, names that look real, enough rows to fill a list, never the word "test". A customer reads these pictures. The document step runs this file on its own, from an empty test database, just before the pictures.
5. **Write the flows for the pictures** in `frontend/flows.mjs`: one flow for each task and each integration case you wrote. A flow is the steps on the screen, written with Playwright. Its name starts with a requirement row, then says what the picture shows:

   ```js
   import { pictures } from "./pictures.mjs";

   await pictures({
     "3 The supplier list after an upload": async (page) => {
       await page.locator("button").filter({ hasText: "Suppliers" }).first().click();
       await page.setInputFiles("input[type=file]", "../samples/suppliers.csv");
       await page.getByText("20 suppliers", { exact: true }).waitFor();
     },
   });
   ```

   Every flow starts on the home page, logged in as the admin of the tests, on the data of step 4 and nothing else. The picture is taken when the steps are done, so end a flow by waiting for what the picture must show. Open a screen from the menu as the example does: the name of a menu button also holds its icon, so a search for the exact name finds nothing. Look for a text with `exact: true`: without it, any text that holds the words fits, in small or capital letters. End by waiting for something only the result shows, never for words that are on the screen before.
6. **Run** `python flywheel.py document`. Close the app first when it is open: the pictures are taken on their own data, never on the app's. It runs every check of the app, old and new, takes the pictures and writes `test_report/index.html`. Never write or change a file in `test_report/` by hand. Run it as often as you need: the history gets one line for this test run only when it is saved.
7. **When a picture is missing,** the last line of the run says so and the lines above say which and why. Repair its flow, or the picture data, and run again before saving. A picture that still cannot be taken stays in the document as "Picture missing": tell the user which one.
8. **When a case fails,** find out which is wrong. The app does not do what the requirement says: fix the app, and run again. You wrote the case wrong: correct the case. Never change a case only to make it pass. What you cannot fix stays "Failed" in the document.
9. **Save** the test cases and `test_report/` on the working copy, in one commit. Open the app again when you closed it.
10. **Answer** in four or five plain lines: which tasks were tested, how many requirements passed, each one that failed, passed in part or was not tested in the user's words with the reason, each missing picture, and where the test document is. Open the document for the user.
