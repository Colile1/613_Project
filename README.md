# Fraud Pipeline Control Centre

[![CI](https://github.com/Colile1/613_Project/actions/workflows/ci.yml/badge.svg)](https://github.com/Colile1/613_Project/actions/workflows/ci.yml)

A real-time card-fraud detection pipeline that you can try to beat, and a tool that checks a file of your own payments.

**[Open the live demo](https://colile1.github.io/613_Project/)**. No login. It runs entirely in your browser. The first visit downloads about 6 MB; after that it also opens without a connection, and you can install it as an app.

![Fraud Lab: ten small payments on a stolen card, caught at the sixth](docs/images/fraud-lab.png)

## The problem

A bank has to flag a stolen card within seconds. A nightly batch job finds the fraud after the money is gone. Working on a live stream brings its own problems: payments arrive late, out of order, twice, or with fields missing, and the answer still has to be right.

This project streams simulated South African card payments through five stages, applies three fraud rules, and shows what each stage did.

| Rule | Fires when | Aimed at |
|---|---|---|
| Velocity | One card makes more than 5 payments in 5 minutes | Someone testing stolen card numbers |
| Slow velocity | One card makes more than 6 payments in 10 minutes | The same, spread out to avoid the first rule |
| High amount | A payment is more than 3 times its merchant category's 10-minute average | Someone emptying an account |

## Check your own payments

Load a CSV or Excel file from a bank, a card machine or a shop, or several files at once. The page finds the columns, applies four rules, and says why each payment was flagged. A fifth rule flags payments outside your opening hours, once you set them. You mark every alert as fraud or a false alarm, it suggests better limits from those decisions, and you save a report to print or send.

![Check payments: eight alerts from a sample shop, with the reason for the first one](docs/images/check-payments.png)

The file never leaves your device: a browser test does the whole job with the network switched off. Full card numbers are cut to their last four digits before anything is saved. To continue on another device, save your work as one file locked with a password and open it there; no account is needed. No file at hand? Choose "Try a sample shop".

It is a screening aid, not proof. On five weeks of public test data that its limits had never seen, it found 25 of 26 stolen cards and flagged 1.23% of honest payments. Only 6% of its alerts were fraud, so a person has to look at each one. That data is simulated too. [Decision record](docs/decisions/file_rules.md)

## Try this in two minutes

1. **Fraud Lab**: choose "Test a stolen card" and see it caught at the sixth payment. Then choose "Stay under the radar", which the slower rule catches at the seventh, and design an attack of your own that gets through.
2. **Analytics, Detection quality**: see recall, precision and the rand value caught.
3. **Transform, Threshold explorer**: move the velocity rule and watch false alerts trade against detection.
4. **Query**: ask your own question with drag and drop, or SQL.
5. **Check payments**: choose the sample shop and decide on its eight alerts.

![Detection quality: recall and precision of the three rules against labelled fraud](docs/images/detection-quality.png)

The people these paths were designed for are described in [user journeys](docs/user-journeys.md).

## How it works

![Architecture: simulator, Event Hubs, Stream Analytics, Cosmos DB, Power BI](docs/diagrams/architecture.svg)

The design targets Azure: Event Hubs, Stream Analytics, Cosmos DB and Power BI, with the infrastructure written in Bicep. A Python engine mirrors every query in [asa/query.sql](asa/query.sql), so the pipeline can be tested and demonstrated without cloud cost. The demo and the results below come from that engine. On every push, CI also runs that SQL in Microsoft's local Stream Analytics engine and checks that both engines give the same rows. The full Azure version has not yet been deployed end to end.

| Part | Built with |
|---|---|
| Pipeline engine | Python standard library only |
| Warehouse and saved sessions | SQLite, with read-only SQL for visitors |
| Interface | HTML, CSS and JavaScript modules, no framework or build step |
| Public demo | The same Python, running in a Web Worker through Pyodide (WebAssembly) |
| Cloud design | Azure Stream Analytics SQL, Bicep |

## Decisions worth asking about

**Run the backend in the visitor's browser.** Free servers sleep, and this backend can start processes on its host. Moving the engine into WebAssembly removed the server, its cost and its attack surface, with one codebase for both editions. The price is speed: at the limit of 40 000 events, a refresh takes about two seconds. [Decision record](docs/decisions/browser_edition.md)

**Fix the test data, not the rule.** The velocity rule first fired on 98% of normal payments. The rule was sound: the simulator spread its traffic over only 50 cards. With 5 000 cards the same rule fires on 0.13% of normal payments and caught every simulated attack. [Decision record](docs/decisions/velocity_rule.md)

**Compare with the category, not the card.** Most cards have no other payment in the last 10 minutes, so comparing a card with its own history caught 12% of amount spikes. Comparing with the merchant category caught 99%, with false alerts on 0.07% of normal payments. The cost is meaning: an alert now says "unusual for this kind of purchase", not "unusual for this customer".

**Calculate that average once a minute.** Joining each payment to one ready-made row replaced a join to about 860 rows, with the same detection rate.

**Pay for the slow attacks, and say what they cost.** The Fraud Lab showed that payments a minute apart got past the first rule, which caught 69% of slow attacks. A second window of 10 minutes brings that to 98%, and raises false alerts from 0.12% to 0.55% of normal payments. A rule that counts only small payments scored better and was rejected, because the simulator makes almost no small normal payments, so the test could not show its real cost. [Decision record](docs/decisions/slow_velocity_rule.md)

**Test the cloud code without the cloud.** Running the SQL in Microsoft's own engine showed that it would not have started on Azure, and that sliding windows kept raising alerts after an attack had stopped. Both are fixed, and [asa/check_query.py](asa/check_query.py) now compares about 21 000 output rows between the two engines.

**Keep rules, not a model.** A logistic regression with the same inputs caught fewer slow attacks (89% against 98%) for a similar number of false alerts. Given one more input it looked almost perfect, because it had learned a quirk of the simulator: small payments are always fraud there. That result was rejected. [Decision record](docs/decisions/model_comparison.md)

**A locked file instead of accounts.** Accounts would put other people's payments on a server. One encrypted file moves the work between devices, and keeps the promise that nothing is uploaded. [Decision record](docs/decisions/moving_work.md)

**Remove re-sent payments once, up front.** Clients re-send a payment when a reply is lost. One shared step drops the copy, so no window, total or rule counts it twice.

**Test on somebody else's data.** The amount limit for files looked perfect on this project's simulator: every spike caught, no false alerts. On public data it flagged 3.1% of honest payments. The limits were changed, then scored on weeks they had never seen. [Decision record](docs/decisions/file_rules.md)

The pipeline figures come from simulated fraud with known labels, over three random seeds. They describe the rules, not performance on real card data.

## What I would build next

One recorded Azure run with real latency and cost, tests with real bank and card-machine exports in Check payments, and a screen-reader pass over every page. The full ranked list is in [improvements](docs/improvements.md).

## Run it yourself

You need Python 3.10 or newer. Nothing else has to be installed.

```
python -m ui                      # the full app, at http://127.0.0.1:8613
python site/build.py --serve      # the public demo, at http://127.0.0.1:8614
```

Tests:

```
python -m pip install -r requirements-dev.txt
python -m pytest                          # engine, rules, security, build
python -m playwright install chromium
python -m pytest tests/e2e                # the user journeys in a real browser (CI adds Firefox and Safari's engine)
```

To deploy the Azure version, follow the [starter guide](starter_guide.md).

## Where things are

| Folder | Contents |
|---|---|
| `ui/` | The app: pipeline engine (`etl/`), checks on your own files (`screening/`), API (`server/`), SQL warehouse (`sqlwh/`), browser edition (`browser/`), pages (`static/`) |
| `simulator/` | Sends events to Azure Event Hubs |
| `asa/`, `infra/` | Stream Analytics query and Bicep templates |
| `docs/` | Architecture, schema, decision records, study results |
| `tests/` | Unit tests and browser journeys |

Built by Colile Sibanda. It began as an honours project for ITRI613 Databases at North-West University. All names, cards and payments are fictional.

Copyright © 2026-2027 Colile Sibanda. All rights reserved. The source is public to read and evaluate, not to reuse: see [LICENSE](LICENSE). Fonts, icons and the Python runtime keep their own licences.
