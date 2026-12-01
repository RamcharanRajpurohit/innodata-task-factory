"""Writes /logs/verifier/reward.txt from the two pytest reports.

0.0 if any existing (pass_to_pass) test fails; otherwise the share of the
new (fail_to_pass) tests that pass."""
import json
import xml.etree.ElementTree as ET
from pathlib import Path

LOGS = Path("/logs/verifier")


def results(name):
    path = LOGS / name
    if not path.exists():
        return None
    cases = {}
    for case in ET.parse(path).iter("testcase"):
        file = case.get("file") or case.get("classname", "").replace(".", "/") + ".py"
        node = f"{case.get('classname')}::{case.get('name')}"
        bad = any(child.tag in ("failure", "error") for child in case)
        skipped = any(child.tag == "skipped" for child in case)
        cases[node] = "skipped" if skipped else ("failed" if bad else "passed")
    return cases


feature, regression = results("feature.xml"), results("regression.xml")
expected = json.loads(Path("/tests/fail_to_pass.json").read_text())
if feature is None or regression is None:
    reward = 0.0
elif any(state == "failed" for state in regression.values()):
    reward = 0.0
else:
    passed = sum(1 for state in feature.values() if state == "passed")
    reward = round(passed / max(len(expected), len(feature), 1), 4)
(LOGS / "reward.txt").write_text(f"{reward}\n")
summary = {
    "reward": reward,
    "feature": {s: sum(1 for v in (feature or {}).values() if v == s) for s in ("passed", "failed", "skipped")},
    "regression": {s: sum(1 for v in (regression or {}).values() if v == s) for s in ("passed", "failed", "skipped")},
}
(LOGS / "summary.json").write_text(json.dumps(summary, indent=2))
print(json.dumps(summary))
