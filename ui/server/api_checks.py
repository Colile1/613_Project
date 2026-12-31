# api_checks.py : endpoints for checking a file of payments
# The file arrives as text from the page. In the browser edition that is a
# message inside the same tab, so the payments never leave the device.

import hashlib
import json

from ui.screening import cases, columns, report, rules, sample, tuning
from ui.screening.files import read_files
from ui.screening.masking import hide_numbers
from ui.screening.payments import read_payments
from ui.screening.reader import FileProblem
from ui.storage import checks
from ui.storage.db import now_iso

PREVIEW_ROWS = 5
waiting = {}     # the table shown to the user for confirmation, so the import does not read the files again
opened = {}      # the measurements of the check in use: slow to make, and the same until another is opened


# Pure function: a short key for the content of some files.
def fingerprint(files):
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


# Loads a check with its measurements, or raises.
def load(ctx, check_id):
    check = checks.load(ctx.db, int(check_id))
    if check is None:
        raise FileProblem("This check no longer exists.")
    check["settings"] = {**rules.DEFAULTS, **check["settings"]}      # checks saved before a rule was added
    key = (str(ctx.db.path), check["id"], check["created_at"])
    measured = opened.get(key)
    if measured is None:
        measured = rules.measure(check["payments"], check["facts"]["has_time"])
        opened.clear()
        opened[key] = measured
    return check, measured


# Pure function: turns expected problems into {"error": text}, so the page can show them as they are.
def friendly(endpoint):
    def call(ctx, values):
        try:
            return endpoint(ctx, values)
        except FileProblem as problem:
            return {"error": str(problem)}
    return call


# GET /api/checks
@friendly
def list_checks(ctx, q):
    return {"checks": checks.list_all(ctx.db)}


# POST /api/checks/preview {files} - columns, a guess of what they hold and the first rows
@friendly
def preview(ctx, body):
    files = body.get("files") or []
    table = read_files(files)
    waiting.clear()
    waiting[fingerprint(files)] = table
    return {"columns": table["columns"], "sheet": table.get("sheet"), "rows": [[hide_numbers(c) for c in cells] for _, cells in table["rows"][:PREVIEW_ROWS]], "lines": len(table["rows"]),
            "guess": columns.guess(table), "fields": [{"key": k, "label": label, "required": required} for k, (label, required, _) in columns.FIELDS.items()]}


# Reads files, saves them as one check and returns its id.
def store(ctx, name, files, mapping=None, days_first=None):
    table = waiting.get(fingerprint(files)) or read_files(files)
    waiting.clear()      # it still holds full card numbers
    facts = read_payments(table, mapping or columns.guess(table), days_first)
    payments = facts.pop("payments")
    return {"ok": True, "id": checks.add(ctx.db, name, rules.starting_settings(payments), {**facts, "count": len(payments)}, payments)}


# POST /api/checks/import {name, files, mapping, days_first}
@friendly
def import_file(ctx, body):
    days_first = body.get("days_first")
    return store(ctx, str(body.get("name", "")), body.get("files") or [], body.get("mapping") or {}, days_first if isinstance(days_first, bool) else None)


# POST /api/checks/sample
@friendly
def import_sample(ctx, body):
    return store(ctx, sample.NAME, [{"text": sample.build()}])


# (check, measurements, cases) of one check, with the decisions made so far.
def open_cases(ctx, check_id):
    check, measured = load(ctx, check_id)
    return check, measured, cases.build(check["payments"], measured, check["settings"], checks.verdicts(ctx.db, check["id"]))


# GET /api/checks/open?id= - the cases and totals of one check
@friendly
def open_check(ctx, q):
    check, measured, found = open_cases(ctx, q.get("id", 0))
    return {"id": check["id"], "name": check["name"], "created_at": check["created_at"], "settings": check["settings"], "facts": check["facts"], "rules": rules.RULES,
            "summary": cases.summary(check["payments"], measured, check["settings"], found), "cases": found}


# The case that holds a line, with the check around it.
def find_case(ctx, check_id, key):
    check, measured, found = open_cases(ctx, check_id)
    case = next((c for c in found if c["key"] == int(key)), None)
    if case is None:
        raise FileProblem("This alert no longer exists with the current limits.")
    return check, measured, case


# GET /api/checks/case?id=&key= - one case with the payments around it
@friendly
def case_view(ctx, q):
    check, measured, case = find_case(ctx, q.get("id", 0), q.get("key", 0))
    return {"case": case, **cases.context(check["payments"], measured, check["settings"], case)}


# GET /api/checks/tuning?id= - what other limits would have done
@friendly
def tuning_view(ctx, q):
    check, measured = load(ctx, q.get("id", 0))
    return tuning.explore(check["payments"], measured, check["settings"], checks.verdicts(ctx.db, check["id"]))


# GET /api/checks/export?id=&format=html|csv (file download)
@friendly
def export(ctx, q):
    check, measured, found = open_cases(ctx, q.get("id", 0))
    if q.get("format") == "csv":
        return {"__file__": {"name": report.file_name(check["name"], "-flagged.csv"), "type": "text/csv",
                             "body": "\ufeff" + report.flagged_csv(check["payments"], measured, check["settings"], found)}}
    totals = cases.summary(check["payments"], measured, check["settings"], found)
    return {"__file__": {"name": report.file_name(check["name"], "-report.html"), "type": "text/html", "body": report.page(check, totals, found, now_iso())}}


# POST /api/checks/decide {id, key, verdict: fraud|ok|null, note}
@friendly
def decide(ctx, body):
    verdict = body.get("verdict")
    if verdict is not None and verdict not in cases.VERDICTS:
        raise FileProblem("Choose fraud or false alarm.")
    check, _, case = find_case(ctx, body.get("id", 0), body.get("key", 0))
    checks.decide(ctx.db, check["id"], case["key"], case["lines"], verdict, str(body.get("note", "")))
    return {"ok": True}


# POST /api/checks/settings {id, ...limits}
@friendly
def save_settings(ctx, body):
    check, _ = load(ctx, body.get("id", 0))
    try:
        settings = rules.clean_settings({k: v for k, v in body.items() if k != "id"}, check["settings"])
    except (TypeError, ValueError) as exc:
        raise FileProblem(f"The limits were not changed: {exc}") from exc
    checks.save_settings(ctx.db, check["id"], settings)
    return {"ok": True, "settings": settings}


# POST /api/checks/delete {id}
@friendly
def delete(ctx, body):
    checks.delete(ctx.db, int(body.get("id", 0)))
    opened.clear()
    return {"ok": True}
