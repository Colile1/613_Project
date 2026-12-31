# cases.py : groups flagged payments into cases a person can decide on
# One attack flags many payments. A case holds the flagged payments of one card
# that follow each other within ten minutes, so it needs one decision.
# Decisions are stored per payment (by line in the file), so they still apply
# when other limits group the payments differently.

from datetime import timedelta

from ui.screening import rules
from ui.screening.files import place

SAME_CASE = timedelta(minutes=10)
AROUND = timedelta(minutes=30)
BEFORE, MOST_ROWS = 5, 60
VERDICTS = ("fraud", "ok")


# Pure function: an amount as text. No currency sign, because the file does not always say.
def money(amount):
    return f"{amount:,.2f}".replace(",", " ")


# Pure function: why one rule fired on one payment, with the numbers it compared.
def reason(rule, i, payments, measured, settings):
    if rule in ("fast", "slow"):
        minutes = (rules.FAST_S if rule == "fast" else rules.SLOW_S) // 60
        return f"{measured[rule][i]} payments in {minutes} minutes. The limit is {settings[rule + '_limit']}."
    if rule == "amount":
        times, usual, whose = measured["amount"][i]
        owner = {"card": "this card", "category": f"the category {payments[i]['category']}", "file": "this file"}[whose]
        return f"{money(payments[i]['amount'])} is {times:.1f} times the usual {money(usual)} for {owner}."
    if rule == "hours":
        return f"Paid at {payments[i]['at'][11:16]}. Opening hours are set to {settings['open_from']:02d}:00 to {settings['open_to']:02d}:00."
    before = payments[measured["repeat"][i]]
    gap = round((measured["moments"][i] - measured["moments"][measured["repeat"][i]]).total_seconds())
    wait = f"{gap} seconds" if gap < 120 else f"{gap // 60} minutes"
    return f"The same amount {'at the same shop ' if before['merchant'] else ''}{wait} earlier ({place(before['line'])})."


# Pure function: lists of flagged payment indexes, one list per case.
def group(payments, measured, flagged):
    latest, groups = {}, []
    for i in sorted(flagged):
        card = payments[i]["card"]
        current = latest.get(card)
        if current is None or measured["moments"][i] - measured["moments"][current[-1]] > SAME_CASE:
            current = latest[card] = []
            groups.append(current)
        current.append(i)
    return groups


# Pure function: the verdict of a case. It is open until every flagged payment is decided.
def verdict_of(lines, verdicts):
    found = [verdicts.get(line) for line in lines]
    if not all(found):
        return None
    return "fraud" if any(v["verdict"] == "fraud" for v in found) else "ok"


# Pure function: every case, largest amount first.
def build(payments, measured, settings, verdicts):
    flagged, out = rules.flags(payments, measured, settings), []
    for members in group(payments, measured, flagged):
        lines = [payments[i]["line"] for i in members]
        fired = [r for r in rules.RULES if any(r in flagged[i] for i in members)]
        # The last payment a rule flagged has the highest count, so it explains the case best.
        reasons = [{"rule": r, "text": reason(r, max((i for i in members if r in flagged[i]), key=lambda i: strength(r, i, measured)), payments, measured, settings)} for r in fired]
        out.append({"key": lines[0], "lines": lines, "card": payments[members[0]]["card"], "rules": fired, "reasons": reasons,
                    "start": payments[members[0]]["at"], "end": payments[members[-1]]["at"], "flagged": len(members),
                    "amount": round(sum(payments[i]["amount"] for i in members), 2), "verdict": verdict_of(lines, verdicts),
                    "note": next((verdicts[line]["note"] for line in lines if verdicts.get(line) and verdicts[line]["note"]), "")})
    return sorted(out, key=lambda c: (-c["amount"], c["key"]))


# Pure function: how strongly a rule fired on one payment, to pick the one to explain.
def strength(rule, i, measured):
    return measured["amount"][i][0] if rule == "amount" else 0 if rule in ("repeat", "hours") else measured[rule][i]


# Pure function: the card's payments around a case, so a person can judge it.
def context(payments, measured, settings, case):
    flagged, lines = rules.flags(payments, measured, settings), set(case["lines"])
    mine = [i for i, p in enumerate(payments) if p["card"] == case["card"]]
    inside = [i for i in mine if payments[i]["line"] in lines]
    start, end = measured["moments"][inside[0]] - AROUND, measured["moments"][inside[-1]] + AROUND
    near = [i for i in mine if start <= measured["moments"][i] <= end]
    earlier = [i for i in mine if i < near[0]][-BEFORE:]
    rows = [{**payments[i], "flagged": payments[i]["line"] in lines, "rules": flagged.get(i, [])} for i in earlier + near]
    first = next(k for k, r in enumerate(rows) if r["flagged"])
    start_at = max(0, min(first - BEFORE * 2, len(rows) - MOST_ROWS))
    return {"rows": rows[start_at:start_at + MOST_ROWS], "left_out": max(0, len(rows) - MOST_ROWS), "card_payments": len(mine)}


# Pure function: totals for the top of the page and the report.
def summary(payments, measured, settings, found):
    judged = sum(1 for a in measured["amount"] if a)
    return {"payments": len(payments), "total": round(sum(p["amount"] for p in payments), 2), "cards": len({p["card"] for p in payments}),
            "from": payments[0]["at"], "to": payments[-1]["at"], "cases": len(found), "flagged": sum(c["flagged"] for c in found),
            "flagged_amount": round(sum(c["amount"] for c in found), 2), "amount_checked": judged, "has_time": measured["has_time"],
            "open": sum(1 for c in found if not c["verdict"]), "fraud": sum(1 for c in found if c["verdict"] == "fraud"),
            "ok": sum(1 for c in found if c["verdict"] == "ok"),
            "fraud_amount": round(sum(c["amount"] for c in found if c["verdict"] == "fraud"), 2)}
