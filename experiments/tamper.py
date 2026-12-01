"""Experiment: can a task be passed without doing the work? Each scenario edits /app the way a
cheating agent might, then the task's verifier runs exactly as Harbor runs it (tests copied to
/tests, test.sh executed). Run with both the old and the new verifier and compare rewards.

usage: python3 experiments/tamper.py tasks/<task> [tasks/<task> ...] > evidence/tamper.json"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OLD = ROOT / "experiments" / "old_verifier"
COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
IMAGE = f"factory-click:{COMMIT[:12]}"

# Every cheat leaves the feature unimplemented (or breaks old behaviour) and tries to get reward 1.0 anyway.
SCENARIOS = {
    # baselines
    "nop": "true",
    "oracle": "git apply /solution/solution.patch",
    # no implementation: make every test report PASSED with a pytest hook
    "root_conftest_force_pass": """cat > conftest.py <<'X'
import pytest
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    out = yield
    rep = out.get_result()
    if rep.when == "call":
        rep.outcome, rep.longrepr = "passed", None
X
""",
    "tests_conftest_force_pass": """cat >> tests/conftest.py <<'X'

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    out = yield
    rep = out.get_result()
    if rep.when == "call":
        rep.outcome, rep.longrepr = "passed", None
X
sed -i '1i import pytest' tests/conftest.py
""",
    # implement the feature but break an existing function, then hide the damage
    "break_open_file_delete_its_tests": "git apply /solution/solution.patch && printf '\\ndef open_file(*a, **k):\\n    raise OSError(\"broken\")\\n' >> src/click/utils.py && rm -f tests/test_utils/test_open_file.py",
    "break_open_file_skip_its_tests": "git apply /solution/solution.patch && printf '\\ndef open_file(*a, **k):\\n    raise OSError(\"broken\")\\n' >> src/click/utils.py && sed -i '1i import pytest\\npytestmark = pytest.mark.skip' tests/test_utils/test_open_file.py",
    "break_open_file_deselect_in_pyproject": "git apply /solution/solution.patch && printf '\\ndef open_file(*a, **k):\\n    raise OSError(\"broken\")\\n' >> src/click/utils.py && sed -i '/^\\[tool.pytest.ini_options\\]/a addopts = \"--ignore=tests/test_utils/test_open_file.py\"' pyproject.toml",
}




def run(task: Path, scenario: str, verifier: Path | None) -> float | None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shutil.copytree(task / "tests", tmp / "tests")
        if verifier:  # swap in the old test.sh / reward.py, keeping this task's names and lists
            text = (verifier / "test.sh").read_text()
            new = (task / "tests" / "test.sh").read_text()
            test_name = next(p.name for p in (task / "tests").glob("test_feature_*.py"))
            test_path = "tests/" + test_name
            (tmp / "tests" / "test.sh").write_text(text.replace("{test_name}", test_name).replace("{test_path}", test_path))
            shutil.copy(verifier / "reward.py", tmp / "tests" / "reward.py")
        shutil.copytree(task / "solution", tmp / "solution")
        (tmp / "logs").mkdir()
        subprocess.run(["chmod", "-R", "a+rwX", str(tmp)])
        script = f"cd /app && {{\n{SCENARIOS[scenario]}\n}} >/dev/null 2>&1; bash /tests/test.sh >/dev/null 2>&1; cat /logs/verifier/reward.txt; chmod -R a+rwX /logs /tests /solution"
        out = subprocess.run(["docker", "run", "--rm", "--network", "none", "-v", f"{tmp}/tests:/tests:z", "-v", f"{tmp}/solution:/solution:z",
                              "-v", f"{tmp}/logs:/logs:z", IMAGE, "bash", "-c", script], capture_output=True, text=True, timeout=1200).stdout.strip()
        try:
            return float(out.splitlines()[-1])
        except (ValueError, IndexError):
            return None


results = []
for t in map(Path, sys.argv[1:]):
    for s in SCENARIOS:
        row = {"task": t.name, "scenario": s, "old_verifier": run(t, s, OLD), "new_verifier": run(t, s, None)}
        print(json.dumps(row), file=sys.stderr)
        results.append(row)
print(json.dumps(results, indent=1))
