# checks.py : saved payment checks and the decisions made in them
# The payments of a check are one JSON text: they are always read and written
# together. Card numbers were masked before they reach this file.

import json

from ui.storage.db import now_iso

TABLES = ("""CREATE TABLE IF NOT EXISTS checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    settings TEXT NOT NULL,
    facts TEXT NOT NULL,
    payments TEXT NOT NULL
)""", """CREATE TABLE IF NOT EXISTS check_verdicts (
    check_id INTEGER NOT NULL REFERENCES checks(id) ON DELETE CASCADE,
    line INTEGER NOT NULL,
    case_key INTEGER NOT NULL,
    verdict TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    decided_at TEXT NOT NULL,
    PRIMARY KEY (check_id, line)
) WITHOUT ROWID""")


# Pure function: payments as they are stored. The same payments always give the same text.
def payments_text(payments):
    return json.dumps(payments, separators=(",", ":"))


# Creates the tables if this database predates payment checks. Deleted payments are overwritten, not only unlinked.
def ensure_tables(db):
    db.query("PRAGMA secure_delete = ON")
    with db.tx() as c:
        for statement in TABLES:
            c.execute(statement)
        if "settings_at" not in [row[1] for row in c.execute("PRAGMA table_info(checks)")]:
            c.execute("ALTER TABLE checks ADD COLUMN settings_at TEXT NOT NULL DEFAULT ''")      # when the limits last changed; '' = never


# Saves a new check and returns its id. `facts` is how the file was read, plus counts for the list.
def add(db, name, settings, facts, payments):
    with db.tx() as c:
        return c.execute("INSERT INTO checks (name, created_at, settings, facts, payments) VALUES (?, ?, ?, ?, ?)",
                         (name.strip()[:120] or "Untitled check", now_iso(), json.dumps(settings), json.dumps(facts),
                          payments_text(payments))).lastrowid


# Every check without its payments, newest first.
def list_all(db):
    rows = db.query("""SELECT id, name, created_at, facts,
                              (SELECT COUNT(DISTINCT case_key) FROM check_verdicts v WHERE v.check_id = checks.id)
                       FROM checks ORDER BY id DESC""")
    return [{"id": r[0], "name": r[1], "created_at": r[2], "payments": json.loads(r[3])["count"], "decided": r[4]} for r in rows]


# One whole check, or None.
def load(db, check_id):
    rows = db.query("SELECT id, name, created_at, settings, facts, payments FROM checks WHERE id = ?", (check_id,))
    return {"id": rows[0][0], "name": rows[0][1], "created_at": rows[0][2], **{k: json.loads(v) for k, v in zip(("settings", "facts", "payments"), rows[0][3:])}} if rows else None


# Changes the limits of a check.
def save_settings(db, check_id, settings):
    with db.tx() as c:
        c.execute("UPDATE checks SET settings = ?, settings_at = ? WHERE id = ?", (json.dumps(settings), now_iso(), check_id))


# {line: {"verdict", "note", "case_key"}} of a check.
def verdicts(db, check_id):
    rows = db.query("SELECT line, verdict, note, case_key FROM check_verdicts WHERE check_id = ?", (check_id,))
    return {r[0]: {"verdict": r[1], "note": r[2], "case_key": r[3]} for r in rows}


# Stores one decision for every flagged payment of a case; verdict None takes it back.
def decide(db, check_id, case_key, lines, verdict, note):
    with db.tx() as c:
        c.executemany("DELETE FROM check_verdicts WHERE check_id = ? AND line = ?", [(check_id, line) for line in lines])
        if verdict:
            c.executemany("INSERT INTO check_verdicts (check_id, line, case_key, verdict, note, decided_at) VALUES (?, ?, ?, ?, ?, ?)",
                          [(check_id, line, case_key, verdict, note.strip()[:500], now_iso()) for line in lines])


# Deletes a check with its payments and decisions.
def delete(db, check_id):
    with db.tx() as c:
        c.execute("DELETE FROM check_verdicts WHERE check_id = ?", (check_id,))
        c.execute("DELETE FROM checks WHERE id = ?", (check_id,))


# Every check with everything in it, oldest first, in the form work.py writes.
def all_whole(db):
    out = []
    for check_id, settings_at in db.query("SELECT id, settings_at FROM checks ORDER BY id"):
        check = load(db, check_id)
        check.pop("id")
        rows = db.query("SELECT line, case_key, verdict, note, decided_at FROM check_verdicts WHERE check_id = ?", (check_id,))
        out.append({**check, "settings_at": settings_at or check["created_at"],
                    "verdicts": [dict(zip(("line", "case_key", "verdict", "note", "decided_at"), r)) for r in rows]})
    return out


# Adds checks from another device, all or none. A check that is already here is updated instead of
# copied: for every payment the newest decision is kept, and so are the newest limits.
def merge(db, found):
    done = {"added": 0, "updated": 0, "same": 0}
    with db.tx() as c:
        for check in found:
            settings, payments = json.dumps(check["settings"]), payments_text(check["payments"])
            here = c.execute("SELECT id FROM checks WHERE created_at = ? AND payments = ?", (check["created_at"], payments)).fetchone()
            before = c.total_changes
            if here is None:
                check_id = c.execute("INSERT INTO checks (name, created_at, settings, facts, payments, settings_at) VALUES (?, ?, ?, ?, ?, ?)",
                                     (check["name"], check["created_at"], settings, json.dumps(check["facts"]), payments, check["settings_at"])).lastrowid
            else:
                check_id = here[0]
                c.execute("UPDATE checks SET settings = ?, settings_at = ? WHERE id = ? AND CASE settings_at WHEN '' THEN created_at ELSE settings_at END < ?",
                          (settings, check["settings_at"], check_id, check["settings_at"]))
            c.executemany("""INSERT INTO check_verdicts (check_id, line, case_key, verdict, note, decided_at) VALUES (?, ?, ?, ?, ?, ?)
                             ON CONFLICT (check_id, line) DO UPDATE SET case_key = excluded.case_key, verdict = excluded.verdict, note = excluded.note, decided_at = excluded.decided_at
                             WHERE excluded.decided_at > decided_at""",
                          [(check_id, v["line"], v["case_key"], v["verdict"], v["note"], v["decided_at"]) for v in check["verdicts"]])
            done["added" if here is None else "updated" if c.total_changes > before else "same"] += 1
    return done
