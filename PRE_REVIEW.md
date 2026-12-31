# A first look before the work is sent for review

Part of `/flywheel-review`, before anything is sent. It is a small version of the review the approvers run: it catches the plain things early, so fewer points come back. It looks only at what this app added to the starter. It nudges and never forces. The security judgement, the score and the list for core stay with the real review.

1. **Run** `python flywheel.py check`. It runs the app's checks and reads the app's own code against the house rules in `house_rules.toml`. The word at the end of a line says how the real review treats it: a block stops the work there, a remark does not. A finding in a file that came with the starter is not this app's: leave it out.
2. **Let a fresh reader read the app.** Start the helper `flywheel-reader` and hand it only this folder and the findings of step 1. It has not built the app, so it reads what is there and not what was meant. It follows "The reading" below and returns the points. No helper to start: do the reading yourself, in the same order, as if the code were not yours.
3. **Write the notes** in `REVIEW_NOTES.md`, replacing the old ones: the points as they came, each in the form below, each with its state: open, fixed, or sent as it is. Nothing found: one line that says so, with the date. The notes are saved with the work.
4. **Tell the user in plain words:** a short numbered list with the same numbers, one line each, saying what a user of the app would notice, with no name of a file, a function or a rule. For example: "2. The supplier list is put together by hand. A ready part exists for this." What the real review would block comes first, and several points of the same kind go in one line. A point that is a question is asked as a question, never fixed on a guess. Then ask one question: "Fix these first" (recommended) or "Send as it is". Nothing found: say so in one line and go on with the sending, without a question.
5. **Fix these first:** fix the open points, with the user's answers, run the checks and step 1 again, set the states and tell the user what is fixed. Then go on with the sending. **Send as it is:** set the states and go on with the sending. The notes stay. Once the work is sent, `/flywheel-fix` fixes only the points an approver names (rule 13 of `AGENTS.md`).

## The reading

In this order, file by file. Count only what is really there, with its line.

1. **The app's own files.** `git diff --name-only main` and the new files, without what came with the starter.
2. **The backend.** Read core's index and guides the way rule 6 of `AGENTS.md` says. Then, for each file: every function against core's index (does core already do this job?), every table and column against what core already keeps, and anything that reads a whole file or a whole table into memory.
3. **The screens.** For each file: is it built from the standard parts of `parts.jsx`; does a button show only by `me.actions`; does a list say so when it is cut short; does the user see it when a call fails; does the screen still work for a user for whom a column is hidden or masked.
4. **The requirement list.** Is every row of `REQUIREMENTS.md` built in full, part by part, and does everything that is built have its row. Does everything the app wrote because core lacks it have its entry in `CORE_GAPS.md`, and is no guidance text of the starter left in `REQUIREMENTS.md`.

## The form of a point

`<number>. <what a user of the app would notice> | <file>:<line> | <the core function or the rule> | <what to change> | fix or question`

"fix" is a point with one clear change. "question" is a point only the user can decide (what the app should do, or whether something is wanted): write the question out in the user's words.
