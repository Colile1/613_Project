# api_lab.py : endpoints for the Fraud Lab and the detection scorecard

import random

from simulator.schema import MERCHANT_CATEGORIES
from ui.etl import evaluation, lab


# GET /api/lab/scenarios
def scenarios(ctx, q):
    return {"scenarios": lab.SCENARIOS, "limits": lab.LIMITS, "categories": MERCHANT_CATEGORIES}


# POST /api/lab/run {amount, category, count, gap_s, broken}
def run_scenario(ctx, body):
    session, form, rng = ctx.session, lab.clean_form(body), random.Random()
    session.stop()
    if session.elapsed < lab.WARM_UP_S:
        session.advance(lab.WARM_UP_S - session.elapsed)
    run_id = f"lab-{session.seq + 1}"
    planned = lab.plan(form, lab.quiet_card(list(session.metadata), session.events, rng), run_id, rng)
    # Keep the stream moving until the watermark has passed the last payment.
    seconds = max(planned) + int(session.policy["out_of_order_tolerance_s"]) + 5
    before = session.elapsed
    session.advance(seconds, planned)
    if session.elapsed - before < seconds:
        return {"error": "This session is full. Clear it with the button in the top bar, then try again."}
    events, result = session.result()
    outcome = lab.explain(events, result, session.policy, run_id)
    return {"form": form, "customer": session.metadata.get(outcome["card_id"], {}), "seconds": seconds,
            **outcome}


# GET /api/evaluation
def evaluation_view(ctx, q):
    events, result = ctx.session.result()
    return evaluation.evaluate(events, result["watermark"], ctx.session.policy)
