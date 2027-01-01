# ui/screening - checking a file of real payments

Reads a CSV, applies four rules and groups what they flag into cases a person can decide on. Pure functions only: no files,
no database, no network. `ui/server/api_checks.py` connects it to `ui/storage/checks.py` and the page.

| File | Purpose |
|---|---|
| `values.py` | Amounts and dates, however they are written. Refuses what it cannot read |
| `masking.py` | Cuts card numbers down to the last four digits before anything is stored |
| `reader.py` | CSV text to columns and rows: separator, lines above the table, missing header |
| `workbook.py` | Excel workbooks (.xlsx) with the standard library, dates included |
| `files.py` | One table from several files; line numbers stay those of each file |
| `columns.py` | Guesses which column holds what |
| `payments.py` | Rows to payments. Every line becomes a payment or is skipped with a reason |
| `rules.py` | Many payments in 5 or 10 minutes, unusual amount, same payment twice, outside opening hours |
| `cases.py` | Groups flagged payments per card, explains them and shows the payments around them |
| `tuning.py` | What other limits would have done to the alerts already decided |
| `report.py` | The result as one page to print, and as a CSV of flagged payments |
| `public_study.py` | Scores the limits on public card data (run by hand, needs the download) |
| `sample.py` | A made-up month at a corner shop, to try it without a file |
| `work.py` | All checks as one text to move to another device, and the strict reading of such a text |

The velocity rules count exactly like the live pipeline (`tests/test_screening_rules.py` compares them). The amount rule
differs on purpose: the live rule looks at the last 10 minutes of a category, and a small shop is often quiet for longer.
