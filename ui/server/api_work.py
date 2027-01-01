# api_work.py : endpoints that save every check as one text, and open such a text again
# The text is not locked here. The page locks it with a password before it is saved as a file.

from ui.screening import work
from ui.screening.reader import FileProblem
from ui.server.api_checks import friendly, opened
from ui.storage import checks


# GET /api/work - every check with its payments, limits, decisions and notes
@friendly
def save(ctx, q):
    found = checks.all_whole(ctx.db)
    if not found:
        raise FileProblem("There are no checks to save yet.")
    return {"text": work.write(found), "checks": len(found)}


# POST /api/work {text} - adds the checks that are new here and updates the others. Newer decisions win.
@friendly
def open_work(ctx, body):
    done = checks.merge(ctx.db, work.read(body.get("text")))
    opened.clear()
    return {"ok": True, **done}
