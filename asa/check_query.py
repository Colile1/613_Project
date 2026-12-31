# check_query.py : runs asa/query.sql in Microsoft's own engine, without Azure
# Microsoft's CI/CD tool for Stream Analytics contains the query compiler and a
# local engine. This feeds it simulated events, runs the Python engine on the
# same events, and compares every output row. Exits with 1 on any difference.
#
# Setup (needs Node.js and .NET 8 or newer):
#   npm install --prefix <folder> azure-streamanalytics-cicd@4.0.3
# Run from the project root:
#   python asa/check_query.py <folder>
#
# The local engine ignores the late-arrival and out-of-order settings for file
# input, so the events here arrive in time. Those settings can only be checked
# on Azure.

import json
import os
import subprocess
import sys
import tempfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ui.etl import warehouse  # noqa: E402
from ui.etl.session import PipelineSession  # noqa: E402
from ui.storage.db import Database  # noqa: E402

START, SECONDS, SEED = datetime(2026, 1, 1, 12, tzinfo=timezone.utc), 900, 5
TRAFFIC = {"late_prob": 0, "out_of_order_prob": 0, "slow_attack_prob": 0.02}
CENT = 0.011            # both engines round to cents; exact halves may go either way

# query output -> (Python collection, fields that must be equal, amount to compare, time field)
OUTPUTS = {
    "CosmosDeadLetter": ("dead_letter", ["transaction_id", "card_id", "dead_letter_detail", "ingestion_date"], "amount", "ingestion_time"),
    "CosmosCardWindows": ("card_windows", ["card_id", "window_start", "window_end", "tx_count", "distinct_merchants"], "total_amount_zar", "window_end"),
    "CosmosCategoryTrends": ("category_trends", ["merchant_category", "window_end", "tx_count"], "total_amount_zar", "window_end"),
    "CosmosVelocityAlerts": ("velocity", ["card_id", "detected_at", "velocity_count", "alert_type"], "total_amount_zar", "detected_at"),
    "CosmosAmountAlerts": ("high_amount", ["transaction_id", "detected_at", "baseline_count", "alert_type"], "rolling_avg", "detected_at"),
    "CosmosTransactions": ("enriched", ["transaction_id", "card_id", "customer_tier", "credit_flag"], "amount", "event_time"),
    "CosmosSlowVelocityAlerts": ("slow_velocity", ["card_id", "detected_at", "velocity_count", "alert_type"], "total_amount_zar", "detected_at"),
}


# Simulates the events and runs the Python engine; returns (events as sent, card data, result).
def simulate(folder):
    db = Database(folder / "check.db")
    try:
        session = PipelineSession(db)
        session.update("config", TRAFFIC)
        session.reset(SEED)
        session.clock = START
        session.advance(SECONDS)
        sent = [{k: v for k, v in ev.items() if not k.startswith("_")} for ev in session.events]
        _, result = session.result()
        return sent, list(session.metadata.values()), result
    finally:
        db.close()


# Output logic: writes the project folder that Microsoft's tool reads.
def write_project(folder, events, cards):
    def write(name, data):
        path = folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
    inputs = {"EventHubInput": ("Data Stream", events), "CardMetadata": ("Reference data", cards)}
    for name, (kind, rows) in inputs.items():
        write(f"data/{name}.json", rows)
        write(f"inputs/{name}.json", {"Name": name, "Type": kind, "DataSourceType": "Local Input", "FilePath": f"../data/{name}.json",
                                      "Serialization": {"Type": "Json", "Encoding": "UTF8"}, "ScriptType": "InputMock"})
    write("JobConfig.json", {"ScriptType": "JobConfig", "DataLocale": "en-US", "OutputErrorPolicy": "Drop", "EventsLateArrivalMaxDelayInSeconds": 120,
                             "EventsOutOfOrderMaxDelayInSeconds": 30, "EventsOutOfOrderPolicy": "Adjust", "StreamingUnits": 1, "CompatibilityLevel": "1.2"})
    write("asaproj.json", {"name": "query", "startFile": "query.asaql", "configurations": [
        *({"filePath": f"inputs/{name}.json", "subType": "InputMock"} for name in inputs), {"filePath": "JobConfig.json", "subType": "JobConfig"}]})
    (folder / "query.asaql").write_text((ROOT / "asa" / "query.sql").read_text(encoding="utf-8"), encoding="utf-8")


# Runs Microsoft's engine; returns {output name in lower case: rows}.
def run_engine(tool, folder):
    # Neutral number and date formats, whatever the computer's region is.
    env = {**os.environ, "DOTNET_SYSTEM_GLOBALIZATION_INVARIANT": "1", "DOTNET_SYSTEM_GLOBALIZATION_PREDEFINED_CULTURES_ONLY": "0"}
    main = Path(tool) / "node_modules" / "azure-streamanalytics-cicd" / "lib" / "main.js"
    done = subprocess.run(["node", str(main), "localrun", "--project", str(folder / "asaproj.json"), "--outputPath", str(folder / "out")],
                          env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    if done.returncode or "[Error]" in done.stdout:
        raise SystemExit("The Stream Analytics engine rejected the query:\n" + done.stdout[-3000:] + done.stderr[-2000:])
    return {path.stem.lower(): [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
            for path in (folder / "out").glob("*.json")}


# Pure function: a field as both engines can write it (times to the second).
def plain(field, value):
    return value[:19] if value and field in ("window_start", "window_end", "detected_at") else value


# Pure function: {equal fields: sorted amounts}.
def grouped(rows, fields, amount):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(plain(f, row[f]) for f in fields)].append(row[amount])
    return {key: sorted(amounts) for key, amounts in groups.items()}


# Pure function: keys whose rows differ between the engines.
def differences(azure, python):
    def same(key):
        a, b = azure.get(key, []), python.get(key, [])
        return len(a) == len(b) and all(abs(x - y) <= CENT for x, y in zip(a, b))
    return [key for key in azure.keys() | python.keys() if not same(key)]


def main(tool):
    failed = False
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        events, cards, result = simulate(folder)
        write_project(folder, events, cards)
        outputs = run_engine(tool, folder)
        # The Python engine holds results back until the watermark; the file run closes everything.
        end = result["watermark"].strftime("%Y-%m-%dT%H:%M:%S.%f")
        print(f"{len(events)} events through both engines\n{'output':26}{'Azure':>8}{'Python':>8}{'different':>11}")
        for output, (collection, fields, amount, time_field) in OUTPUTS.items():
            azure = [r for r in outputs.get(output.lower(), []) if collection == "dead_letter" or r[time_field] <= end]
            python = result["collections"][collection]
            wrong = differences(grouped(azure, fields, amount), grouped(python, fields, amount))
            failed |= bool(wrong) or not python
            print(f"{output:26}{len(azure):8}{len(python):8}{len(wrong):11}")
            for key in sorted(wrong, key=str)[:5]:
                print("   ", key)
    print("Different results" if failed else "Same results")
    return int(failed)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python asa/check_query.py <folder with azure-streamanalytics-cicd installed>")
    raise SystemExit(main(sys.argv[1]))
