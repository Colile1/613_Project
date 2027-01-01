# User journeys

A feature is in the public demo only if it serves a step below.

## Who it is for

**Thandi, technical recruiter.** She has a shortlist of forty portfolios and about three minutes for each. She wants to see something work and understand what it is. Her frustration: demos that need an account, take a minute to wake up, or open on an empty dashboard.

**Pieter, data engineering lead.** He interviews the people Thandi shortlists. He wants to know whether the candidate understands event time, windows and trade-offs, or only followed a tutorial. His frustration: dashboards that look good but give no reasons for the numbers.

**Nomsa, shop owner.** She takes card payments all day and hears about fraud weeks later, when the bank takes the money back. She can export a CSV from her card machine but has nobody to analyse it. Her frustration: tools that want her customers' payments uploaded somewhere, and warnings without a reason.

## Journey 1: a new visitor tries to beat the pipeline (core)

| Step | What they do | What they see | What could go wrong | How the app answers it |
|---|---|---|---|---|
| 1 | Open the link | A question, one sentence of context and three progress steps | The runtime takes several seconds to load | The start-up screen says what is happening; there is no login |
| 2 | Pick "Test a stolen card" | "Caught at payment 6 of 10" | They do not know why it was caught | Every rule shows the numbers it compared |
| 3 | Pick "Stay under the radar", then lower it to 6 payments | Caught at payment 7 by the slow velocity rule, then "No alert" with 6 | "No alert" looks like a bug | The text names both limits and the trade-off in tightening them |
| 4 | Design their own attack | The same explanation for their numbers | Extreme values | Every input is limited in the engine, not only in the form |

**Success signal:** the visitor sees a verdict with its reason in the Fraud Lab.

## Journey 2: an interviewer checks whether the rules are any good

| Step | What they do | What they see | What could go wrong | How the app answers it |
|---|---|---|---|---|
| 1 | Open Analytics, Detection quality | Recall, precision and the rand value caught | The scores look too good | A note says the fraud is simulated and how it is labelled |
| 2 | Read the multiplier chart | Recall and precision at every setting | They want to try another value | Transform changes the setting and processes every event again |
| 3 | Open Transform, Threshold explorer | Noise against detection for three window lengths | They ask why this rule was chosen | Project files holds the decision records and study results |

**Success signal:** the interviewer can say which trade-off was made and what it cost.

## Journey 3: a curious visitor explores the data

| Step | What they do | What they see | What could go wrong | How the app answers it |
|---|---|---|---|---|
| 1 | Press play | Live events, moving windows and alerts | An empty page | The demo opens with 8 simulated minutes of traffic |
| 2 | Open Query | Drag-and-drop builder or SQL | They do not know the schema | A schema panel and eight example queries |
| 3 | Come back the next day | Their session as they left it | They worry about where the data went | Everything is stored in their own browser |

**Success signal:** the visitor gets a query result or export.

## Journey 4: a shop owner checks a month of payments

| Step | What they do | What they see | What could go wrong | How the app answers it |
|---|---|---|---|---|
| 1 | Open Check payments and choose a file, or the sample shop | The columns it recognised, next to the first lines | They worry about uploading customers' payments | The file is read on their own device, and card numbers are cut to four digits before anything is saved |
| 2 | Press "Check these payments" | Alerts, largest first, each with its reason | Dates or amounts were misread | Lines that cannot be read are left out and listed with their line numbers |
| 3 | Mark each alert as fraud or false alarm | The next alert, with that card's payments around it | They stop halfway | Every decision is saved, and the check reopens where they left it |
| 4 | Open Limits | One suggestion, based on their decisions | They trust it too much | It says what it cannot know: fraud that no rule flagged |
| 5 | Press Report | One page to print or send | The reader takes an alert as proof | The report calls itself a screening aid |
| 6 | Press Save my work, and open the file on another device | The same alerts, decisions and notes there | They expect an account, or forget the password | The page says checks stay in this browser, and that nobody can recover the password |

**Success signal:** they have a report with every alert decided.
