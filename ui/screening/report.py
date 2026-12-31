# report.py : the result of a check as one page to print or send, and as a CSV
# The page holds its own styling and no scripts, so it opens anywhere. Text from
# the user's file is escaped, and cells that a spreadsheet would run as a formula
# are made plain text.

import csv
import io
import re
from html import escape

from ui.screening.cases import money
from ui.screening.files import place, places
from ui.screening.rules import RULES, flags

STYLE = """body{font:14px/1.5 system-ui,Segoe UI,Roboto,sans-serif;color:#1a1c20;max-width:820px;margin:32px auto;padding:0 20px}
h1{font-size:24px;font-weight:500;margin:0}h2{font-size:17px;font-weight:500;margin:28px 0 8px}p{margin:6px 0}.quiet{color:#44474f}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid #d9dbe3;vertical-align:top}
.n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}.box{border:1px solid #c4c6d0;border-radius:8px;padding:12px 16px;margin:16px 0}
tr{break-inside:avoid}@media print{body{margin:0;max-width:none}}"""
DECISIONS = {"fraud": "Fraud", "ok": "False alarm", None: "Not reviewed"}


# Pure function: "2026-11-06T15:03:45" -> "2026-11-06 15:03".
def when(at, has_time):
    return at[:16].replace("T", " ") if has_time else at[:10]


# Pure function: "1 alert", "2 alerts".
def plural(n, word):
    return f"{n:,} {word}{'' if n == 1 else 's'}".replace(",", " ")


# Pure function: a file name made from the name of a check.
def file_name(name, ending):
    return (re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "payment-check") + ending


# Pure function: a table of cases, or a sentence when there are none.
def case_table(cases, has_time, nothing):
    if not cases:
        return f"<p class='quiet'>{nothing}</p>"
    rows = "".join(f"<tr><td>{when(c['start'], has_time)}</td><td>{escape(c['card'])}</td><td class='n'>{money(c['amount'])}</td>"
                   f"<td>{'<br>'.join(escape(r['text']) for r in c['reasons'])}{'<br><b>Note:</b> ' + escape(c['note']) if c['note'] else ''}</td>"
                   f"<td>{places(c['lines'][:12])}{' and more' if len(c['lines']) > 12 else ''}</td></tr>" for c in cases)
    return f"<table><thead><tr><th>When</th><th>Card</th><th class='n'>Amount</th><th>Why it was flagged</th><th>Where in the file</th></tr></thead><tbody>{rows}</tbody></table>"


# Pure function: the limits in words, only for the rules that ran.
def limits(settings, has_time):
    out = []
    if settings["fast_on"] and has_time:
        out.append(f"More than {settings['fast_limit']} payments on one card in 5 minutes")
    if settings["slow_on"] and has_time:
        out.append(f"More than {settings['slow_limit']} payments on one card in 10 minutes")
    if settings["amount_on"]:
        out.append(f"An amount of {money(settings['amount_floor'])} or more that is over {settings['amount_limit']:g} times the usual amount for the card and its category")
    if settings["repeat_on"] and has_time:
        out.append("The same card, amount and shop twice within 10 minutes")
    if settings["hours_on"] and has_time:
        out.append(f"Any payment outside {settings['open_from']:02d}:00 to {settings['open_to']:02d}:00")
    return out


# Pure function: the whole report as one HTML page.
def page(check, summary, cases, made_on):
    s, timed = summary, summary["has_time"]
    by = {v: [c for c in cases if c["verdict"] == v] for v in DECISIONS}
    skipped = "".join(f"<li>{escape(x['reason'])}: {plural(x['count'], 'line')} ({'first: ' if x['count'] > len(x['lines']) else ''}{places(x['lines'])})</li>" for x in check["facts"]["skipped"])
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Payment check: {escape(check['name'])}</title><style>{STYLE}</style></head><body>
<h1>Payment check: {escape(check['name'])}</h1>
<p class="quiet">{plural(s['payments'], 'payment')} on {plural(s['cards'], 'card')}, {s['from'][:10]} to {s['to'][:10]}, {money(s['total'])} in total. Report made {made_on[:10]}.</p>
<div class="box"><b>{plural(len(by['fraud']), 'alert')} confirmed as fraud, {money(s['fraud_amount'])} in flagged payments.</b>
<p>{plural(s['cases'], 'alert')} raised: {len(by['fraud'])} fraud, {plural(len(by['ok']), 'false alarm')}, {len(by[None])} not reviewed yet.</p></div>
<h2>Confirmed as fraud</h2>{case_table(by['fraud'], timed, 'None.')}
<h2>Not reviewed yet</h2>{case_table(by[None], timed, 'None. Every alert has been reviewed.')}
<h2>False alarms</h2>{case_table(by['ok'], timed, 'None.')}
<h2>What was checked</h2><ul>{''.join(f'<li>{escape(x)}</li>' for x in limits(check['settings'], timed))}</ul>
<p>The amount rule could judge {s['amount_checked']:,} of {s['payments']:,} payments. The others had too few earlier payments to compare with.</p>
{'' if timed else '<p>The file has dates without times, so the rules that count payments per minute could not run.</p>'}
{f'<h2>Lines left out</h2><ul>{skipped}</ul>' if skipped else ''}
<p class="quiet">This is a screening aid, not proof of fraud. An alert means a payment is unusual, and fraud that fits normal patterns is not flagged. Amounts are in the currency of the file.</p>
</body></html>"""


# Pure function: text that a spreadsheet will not run as a formula.
def plain(value):
    return "'" + value if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t") else value


# Pure function: every flagged payment as CSV text.
def flagged_csv(payments, measured, settings, cases):
    found, out = flags(payments, measured, settings), io.StringIO()
    case_of = {line: c for c in cases for line in c["lines"]}
    writer = csv.writer(out)
    writer.writerow(["where", "date", "card", "amount", "merchant", "category", "reference", "rules", "decision", "note"])
    for i in sorted(found):
        p, case = payments[i], case_of[payments[i]["line"]]
        cells = [place(p["line"]), p["at"].replace("T", " "), p["card"], p["amount"], p["merchant"], p["category"], p["reference"],
                 "; ".join(RULES[r] for r in found[i]), DECISIONS[case["verdict"]], case["note"]]
        writer.writerow([plain(c) for c in cells])
    return out.getvalue()
