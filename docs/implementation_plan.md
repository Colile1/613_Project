# Implementation plan: from coursework to live demo

Item numbers refer to `improvements.md`. Each step leaves the app working.

## Release 1: public demo

| Step | Work | Items | Done when | Status |
|---|---|---|---|---|
| 1 | Bring the local folder level with GitHub | | Same commit, older drafts kept in a stash | Done |
| 2 | Split the API routes; add the origin check | 2, 3 | A cross-site POST to the running server gets 403 and changes nothing | Done |
| 3 | Prove the engine runs in the browser | 1 | The page answers an API call without a server | Done |
| 4 | Browser engine, worker, start-up screen, saved sessions | 1, 5 | First visit has data; a reload keeps it | Done |
| 5 | Fraud Lab | 6 | Each ready-made attack gives the outcome the page promises, as a test | Done |
| 6 | Detection quality | 7 | The scorecard's alert counts equal the warehouse's alert counts | Done |
| 7 | Tests, build script, CI | 8, 9, 10 | All tests pass locally; breaking a rule on purpose makes them fail | Done |
| 8 | README, journeys, decision record, licence | 4, 11 | A stranger can say what it is within two minutes | Done |
| 9 | Go live | 1 | The journeys pass against the public address | Done |

### Step 9: go live

1. Commit the changes and push them to `master`.
2. GitHub repository, Settings, Pages, Source: choose **GitHub Actions**.
3. Wait for the CI workflow to finish. If it ran before step 2, start it again from the Actions tab.
4. Test the public site: `DEMO_URL=https://colile1.github.io/613_Project/ python -m pytest tests/e2e`
5. Add the address and topics to the repository's About box, then pin the repository.

To undo a bad release, revert the commit and push. The previous version is live again when CI finishes.

## Release 2: better detection

| Step | Work | Items | Done when | Status |
|---|---|---|---|---|
| 1 | Correct duplicates in the simulator and engine, re-run both studies | 13 | Study results and decision record updated | Done |
| 2 | Remove duplicates before the fraud rules | 14 | A duplicate no longer changes spend or velocity | Done |
| 3 | Second velocity window | 12 | "Stay under the radar" is caught, with noise still at or below 1% | Done: 98% of slow attacks caught, 0.55% noise |
| 4 | Compare with a simple model | 16 | One table: rules against model, on the same labelled traffic | Done: the rules stay |

## Release 3: proven on Azure

| Step | Work | Items | Done when | Status |
|---|---|---|---|---|
| 1 | Validate the templates in CI, and run the query in Microsoft's local engine | 23 | The check passes on every push | Done: same results as the Python engine |
| 2 | One recorded run of 30 minutes, then delete the resources | 15 | Latency, throughput and cost are in the README | Open, uses Azure credit |

## Release 4: useful with your own payments

Until now the app could only check payments it invented. This release lets a person load their own file. Everything stays in their browser.

| Step | Work | Items | Done when | Status |
|---|---|---|---|---|
| 1 | Read a CSV of payments: amounts, dates, column guesses, card numbers masked before storage | 24 | Messy test files import correctly and no full card number is stored | Done |
| 2 | Rules for a file, with a reason for every flag | 24 | Velocity counts equal the live engine's counts on the same payments | Done |
| 3 | Review page: open an alert, mark it fraud or false alarm, add a note | 18 | Decisions survive a reload; no network request during an import | Done |
| 4 | Suggest limits from those decisions | 25 | The predicted numbers equal the numbers after applying the suggestion | Done |
| 5 | Report to print or send, and a CSV of flagged payments | 26 | One self-contained page with no full card number | Done |
| 6 | Test the rules on public card data | 17 | A results table, or a written reason why no public dataset fits | Done: 25 of 26 stolen cards found in unseen weeks, 1.23% of honest payments flagged |

The live-stream engine is not reused for files. Its amount rule compares a payment with the last 10 minutes of its category, and a small shop often has no other payment in that time.

## Release 5: every free improvement

| Step | Work | Items | Done when | Status |
|---|---|---|---|---|
| 1 | Make the live engine faster | 19 | Same documents as before; 40 000 events stay responsive in the browser | Done |
| 2 | Move working notes out of the root | 20 | A visitor sees the README, not old commands | Done |
| 3 | Excel files, separate debit columns, several files in one check | 27, 28 | A workbook and a CSV of the same payments give the same alerts | Done |
| 4 | Opening-hours rule, keyboard review | 29, 30 | A review can be finished without a mouse | Done |
| 5 | Host the runtime and fonts with the site; install it and use it offline | 21, 31 | The site opens with the network off, and asks no other server for anything | Done |
| 6 | Automated accessibility check on every page | 22 | No known problem on any page, in CI | Done |

## Release 6: take your work to another device

| Step | Work | Items | Done when | Status |
|---|---|---|---|---|
| 1 | Save every check as one file locked with a password, and open it elsewhere | 32 | A second device shows the same alerts, decisions and notes; a wrong password or a changed file is refused | Done |

## Not planned

User accounts, a hosted database, and any feature that sends a visitor's payments to a server. Each adds cost or risk without helping any journey in `user-journeys.md`.
