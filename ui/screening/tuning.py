# tuning.py : what other limits would have done to the alerts you already decided on
# Only flagged payments are ever reviewed, so this can count confirmed fraud that
# would be missed and false alarms that would go away. It cannot see fraud that no
# rule flagged. A stricter limit adds alerts nobody has judged; those are counted
# separately and never called good or bad.

from ui.screening import rules
from ui.screening.cases import group

OPTIONS = {"fast_limit": (3, 4, 5, 6, 8, 10, 15, 20), "slow_limit": (4, 5, 6, 8, 10, 12, 15, 20, 30), "amount_limit": (2, 3, 4, 5, 6, 8, 10, 15, 20, 30)}
LABELS = {"fast_limit": "payments in 5 minutes", "slow_limit": "payments in 10 minutes", "amount_limit": "times the usual amount"}
ENOUGH = 5      # decided alerts needed before anything is suggested


# Pure function: the decided cases as {case key: (verdict, set of payment indexes)}.
def decided_cases(payments, verdicts):
    index, out = {p["line"]: i for i, p in enumerate(payments)}, {}
    for line, v in verdicts.items():
        verdict, members = out.get(v["case_key"], (v["verdict"], set()))
        out[v["case_key"]] = (verdict, members | {index[line]})
    return out


# Pure function: what one group of settings does to the decided cases.
def effect(payments, measured, settings, decided):
    flagged = rules.flags(payments, measured, settings)
    kept = {key for key, (_, members) in decided.items() if any(i in flagged for i in members)}
    judged = set().union(*(members for _, members in decided.values())) if decided else set()
    fresh = [members for members in group(payments, measured, flagged) if not judged.intersection(members)]
    count = {(verdict, stays): 0 for verdict in ("fraud", "ok") for stays in (True, False)}
    for key, (verdict, _) in decided.items():
        count[(verdict, key in kept)] += 1
    return {"fraud_caught": count[("fraud", True)], "fraud_missed": count[("fraud", False)],
            "false_alarms": count[("ok", True)], "false_removed": count[("ok", False)], "undecided": len(fresh)}


# Pure function: the best single change: no confirmed fraud lost, fewest false alarms, nearest to the limit in use.
def suggestion(rows, now):
    better = [r for r in rows if not r["current"] and r["fraud_missed"] <= now["fraud_missed"] and r["false_alarms"] < now["false_alarms"]
              and r["undecided"] <= now["undecided"]]
    return min(better, key=lambda r: (r["false_alarms"], abs(r["value"] - r["now"])), default=None)


# Pure function: every option for every limit, and one suggestion when there are enough decisions.
def explore(payments, measured, settings, verdicts):
    decided = decided_cases(payments, verdicts)
    now, rows = effect(payments, measured, settings, decided), []
    for key, options in OPTIONS.items():
        if settings[key.replace("_limit", "_on")] and (measured["has_time"] or key == "amount_limit"):
            for value in sorted({*options, settings[key]}):
                rows.append({"setting": key, "label": LABELS[key], "value": value, "now": settings[key], "current": value == settings[key],
                             **effect(payments, measured, {**settings, key: value}, decided)})
    counts = {verdict: sum(1 for v, _ in decided.values() if v == verdict) for verdict in ("fraud", "ok")}
    return {"decided": len(decided), "needed": ENOUGH, **counts, "now": now, "rows": rows,
            "suggestion": suggestion(rows, now) if len(decided) >= ENOUGH else None}
