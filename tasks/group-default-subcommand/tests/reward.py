"""Writes /logs/verifier/reward.txt from the two pytest runs.

0.0 unless every test in pass_to_pass.json PASSED (a missing, skipped or failing existing
test counts as broken); otherwise the share of the tests in fail_to_pass.json that passed."""
import json
import re
from pathlib import Path

LOGS = Path("/logs/verifier")


def passed(name):
    path = LOGS / name
    return set(re.findall(r"^PASSED (.+?) *$", path.read_text(errors="replace"), re.M)) if path.exists() else set()


fail_to_pass = json.loads(Path("/tests/fail_to_pass.json").read_text())
pass_to_pass = json.loads(Path("/tests/pass_to_pass.json").read_text())
feature, regression = passed("feature.log"), passed("regression.log")
broken = [t for t in pass_to_pass if t not in regression]
new_passed = [t for t in fail_to_pass if t in feature]
reward = 0.0 if broken else round(len(new_passed) / max(len(fail_to_pass), 1), 4)
(LOGS / "reward.txt").write_text(f"{reward}\n")
summary = {"reward": reward, "fail_to_pass": f"{len(new_passed)}/{len(fail_to_pass)}",
           "pass_to_pass": f"{len(pass_to_pass) - len(broken)}/{len(pass_to_pass)}", "broken_examples": broken[:5]}
(LOGS / "summary.json").write_text(json.dumps(summary, indent=2))
print(json.dumps(summary))
