# Improvements, in priority order

What it takes to turn the ITRI613 coursework into a public product, ranked by how much each item changes a visitor's or employer's judgement for the effort involved. Reviewed 2026-12-31.

**Done** = built and tested in this repository. **Open** = not started.

## Priority 1: without these it cannot be shown

| # | Improvement | Why it matters | Status |
|---|---|---|---|
| 1 | Host it live, for free, with no login | A working link is judged first. Azure costs about $0.32 for every hour it runs, so it cannot stay on | Done: runs in the browser, hosted on GitHub Pages |
| 2 | Block cross-site requests to the local app | Any website open in the same browser could call the local API, including "delete all Azure resources" | Done: `ui/server/origin.py` |
| 3 | Separate safe endpoints from dangerous ones | A public version must not start processes, write files or read settings | Done: `ui/server/routes.py`, every local route tested |
| 4 | Replace the README | It was the lecturer's assignment brief, so a visitor could not tell what was built | Done: case study; brief moved to `docs/assignment_brief.md` |
| 5 | Never open on an empty page | A new session had no data | Done: 8 simulated minutes on first visit |

## Priority 2: these make it worth remembering

| # | Improvement | Why it matters | Status |
|---|---|---|---|
| 6 | Let visitors attack the pipeline | Turns a dashboard to look at into something to do, and explains the rules | Done: Fraud Lab |
| 7 | Measure the rules | "It detects fraud" means little without recall, precision and false alerts | Done: Analytics, Detection quality |
| 8 | Automated tests | There were none. The windows and thresholds are where mistakes hide | Done: unit tests plus browser journeys |
| 9 | CI that deploys only what passes | Shows professional practice and stops a broken demo from going live | Done: `.github/workflows/ci.yml`; runs on every push |
| 10 | Reliable page load | The server queued 5 connections while the page needs about 45 files, so it could load blank | Done: `ui/server/http_server.py` |
| 11 | Licence | A reader must know what they may do with the code | Done: all rights reserved since 1 January 2027, MIT before that |

## Priority 3: next steps

| # | Improvement | Why it matters | Effort or status |
|---|---|---|---|
| 12 | Catch slow card testing | Payments spaced a minute apart got past the velocity rule, as the Fraud Lab showed | Done: query 7, 98% of simulated slow attacks caught |
| 13 | Make duplicates real duplicates | A "duplicate" reuses the transaction id but gets a new card and amount, in both the simulator and the local engine. A true re-send is identical. Fixing it means re-running both studies | Done: re-sends are exact copies, both studies re-run |
| 14 | Remove duplicates in the pipeline | Duplicates are counted twice in spend and in the velocity rule | Done: query 0 drops a repeated transaction id |
| 15 | Run the Azure version once, end to end | The query and templates are checked offline, but nothing has run on Azure. One recorded run gives real latency and cost figures | Medium, uses credit |
| 16 | Compare the rules with a simple model | Shows whether machine learning earns its complexity here | Done: it does not, on simulated data |
| 17 | Test on public card data | All scores came from fraud this project invented | Done for the file rules, on data simulated by others. No public real data set names the card |
| 18 | Alert workflow | Alerts were only shown. A person has to decide on them | Done: review in Check payments |
| 24 | Check a file of your own payments | The app can only check payments it invents, so nobody can use it for their own work | Done: Check payments |
| 25 | Suggest limits from reviewed alerts | Choosing a limit by feel is guesswork; the decisions already hold the answer | Done: Check payments |
| 26 | A report to print or send | The result has to reach someone who does not use the app | Done: Check payments |

## Priority 4: polish

| # | Improvement | Why it matters | Effort |
|---|---|---|---|
| 19 | Lift the 20 000-event limit | Every refresh recomputes all windows, which seemed to need a rewrite | Done without one: reading dates took half of the time. The limit is 40 000 now |
| 20 | Move old commands and coding rules out of the root | Working notes are the first thing a visitor sees in the file list | Done: now in `infra/` and `docs/` |
| 21 | Host the runtime and fonts with the site | Removes the dependency on jsDelivr and Google Fonts | Done: the site asks no other server for anything |
| 27 | Read Excel files in Check payments | Many people have a workbook, not a CSV. A workbook has to work as it is | Done: standard library only |
| 28 | Check several files together | One month has too little history to say what is usual for a card | Done |
| 29 | Flag payments outside opening hours | A shop owner knows when nobody should be paying | Done: off until the hours are set |
| 30 | Review with the keyboard | Working through many alerts with a mouse is slow | Done |
| 31 | Install the app and use it offline | It proves that files stay on the device, and it works on a bad connection | Done: opens offline after one visit |
| 32 | Move work between devices without accounts | Checks are kept in one browser, and are lost when its data is cleared | Done: one file, locked with a password |
| 22 | Full accessibility audit | People who use a keyboard or need strong contrast must be able to use every page | Done with axe-core on every page in CI. A person with a screen reader has not tried it yet |
| 23 | Validate the Azure side in CI | Catches infrastructure and query mistakes without deploying or paying | Done: templates compile, `asa/check_query.py` compares both engines |
