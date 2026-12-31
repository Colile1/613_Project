# The Azure query and templates agree with each other and with the app (no Azure tools needed).
# asa/check_query.py goes further and runs the query in Microsoft's engine.

import re
from pathlib import Path

from ui.etl.transform import DEFAULT_POLICY
from ui.etl.warehouse import CONTAINERS
from ui.integrations import asa_files

ROOT = Path(__file__).resolve().parents[1]
QUERY = (ROOT / "asa" / "query.sql").read_text(encoding="utf-8")
JOB = (ROOT / "infra" / "streamanalytics.bicep").read_text(encoding="utf-8")


def test_every_query_has_its_own_output():
    outputs = re.findall(r"^INTO (\w+)", QUERY, re.M)
    assert len(outputs) == 7 and len(set(outputs)) == 7


def test_template_and_app_send_each_output_to_the_same_container():
    template = dict(re.findall(r"name: '(Cosmos\w+)', container: '(\w+)'", JOB))
    app = {output: container for container, meta in CONTAINERS.items() for output in meta["asa_output"].split(", ")}
    assert template == app
    assert set(template) == set(re.findall(r"^INTO (\w+)", QUERY, re.M))


def test_query_and_template_match_the_default_settings():
    assert [f["file"] for f in asa_files.preview(DEFAULT_POLICY)["files"] if f["changed"]] == []


def test_changed_limits_reach_only_their_own_query():
    changed = asa_files.new_query(QUERY.replace("\r\n", "\n"), {**DEFAULT_POLICY, "slow_velocity_threshold": 9, "slow_velocity_window_s": 900})
    assert "HAVING COUNT(*) > 5\n" in changed and "SlidingWindow(minute, 5)" in changed
    assert "HAVING COUNT(*) > 9\n" in changed and "SlidingWindow(minute, 15)" in changed


def test_templates_do_not_output_keys():
    for path in (ROOT / "infra").glob("*.bicep"):
        outputs = [line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("output ")]
        assert not [line for line in outputs if re.search(r"listKeys|key|connectionString", line, re.I)], path.name
