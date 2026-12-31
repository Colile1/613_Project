# codec.py : converts the live session to and from the JSON stored in sessions.state
# The random generator state is saved too, so a restored session continues with
# exactly the events it would have produced without the restart.

import random
from datetime import datetime

from ui.etl import generator, transform


# Pure function: random.Random state -> JSON-safe list.
def encode_rng(state):
    version, internal, gauss = state
    return [version, list(internal), gauss]


# Pure function: JSON list -> random.Random state tuple.
def decode_rng(data):
    return (data[0], tuple(data[1]), data[2])


# Pure function: everything needed to continue a session later.
def to_state(s):
    return {
        "config": s.config, "policy": s.policy, "clock": s.clock.isoformat(),
        "seq": s.seq, "elapsed": s.elapsed, "rng": encode_rng(s.rng.getstate()),
        "recent_ids": [ev["transaction_id"] for ev in s.recent], "slow_attacks": s.slow, "burst_until": s.burst_until,
        "speed": s.speed, "running": s.running,
    }


# Pure function: merges saved settings over defaults (new keys keep their default).
def merged(defaults, saved):
    out = dict(defaults)
    out.update({k: type(defaults[k])(v) for k, v in (saved or {}).items() if k in defaults})
    return out


# Pure function: the stored events a re-send may copy, found again by transaction id.
def find_recent(events, ids):
    wanted = set(ids)
    originals = {ev["transaction_id"]: ev for ev in events if ev["transaction_id"] in wanted and not ev["is_duplicate"]}
    return [originals[i] for i in ids if i in originals]


# Applies a saved state and its stored events to a freshly reset session object.
def apply_state(s, state, events=()):
    s.config = merged(generator.DEFAULT_CONFIG, state.get("config"))
    s.policy = merged(transform.DEFAULT_POLICY, state.get("policy"))
    if "clock" in state:
        s.clock = datetime.fromisoformat(state["clock"])
        s.seq, s.elapsed = state["seq"], state["elapsed"]
        s.recent = find_recent(events, state.get("recent_ids", []))
        s.slow = list(state.get("slow_attacks", []))
        s.burst_until = state.get("burst_until", -1)
        s.speed = state.get("speed", 10)
    if state.get("rng"):
        s.rng = random.Random()
        s.rng.setstate(decode_rng(state["rng"]))