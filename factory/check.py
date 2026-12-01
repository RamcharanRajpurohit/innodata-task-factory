"""Fast checks in plain Docker before Harbor: the new tests fail on the untouched repo, pass with the
solution, the existing suite still passes, and deliberately broken solutions are caught (mutation testing)."""
import json
import re
import subprocess
import tempfile
from pathlib import Path

SCRIPT = r"""
set +e
cd /app
cp /work/test_feature.py {test_path}
python -m pytest -p no:cacheprovider -q -rA {test_path} > /work/before.log 2>&1
echo "before_exit=$?" > /work/exits
git apply --whitespace=nowarn /work/solution.patch > /work/apply.log 2>&1
echo "apply_exit=$?" >> /work/exits
python -m pytest -p no:cacheprovider -q -rA {test_path} > /work/after.log 2>&1
echo "after_exit=$?" >> /work/exits
python -m pytest -p no:cacheprovider --collect-only -q {test_path} > /work/collect.log 2>&1
python -m pytest -p no:cacheprovider -q -x tests --ignore={test_path} > /work/regression.log 2>&1
echo "regression_exit=$?" >> /work/exits
for m in /work/mutants/*.patch; do
  [ -e "$m" ] || continue
  git checkout -q -- src && git apply --whitespace=nowarn "$m" 2>/dev/null || { echo "$(basename $m) unappliable" >> /work/mutants.log; continue; }
  if python -m pytest -p no:cacheprovider -q -x {test_path} > /dev/null 2>&1; then echo "$(basename $m) survived" >> /work/mutants.log; else echo "$(basename $m) killed" >> /work/mutants.log; fi
done
"""


def passed_ids(log: str) -> set[str]:
    return set(re.findall(r"^PASSED (.+?) *$", log, re.M))


def tail(text: str, n: int = 60) -> str:
    return "\n".join(text.strip().splitlines()[-n:])


def run(image: str, test_path: str, test_code: str, patch: str, mutants: list[str] = ()) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "test_feature.py").write_text(test_code)
        (work / "solution.patch").write_text(patch)
        (work / "mutants").mkdir()
        for i, mutant in enumerate(mutants):
            (work / "mutants" / f"m{i:02d}.patch").write_text(mutant)
        subprocess.run(["chmod", "-R", "a+rwX", tmp])
        subprocess.run(["docker", "run", "--rm", "--network", "none", "-v", f"{tmp}:/work:z", image, "bash", "-c", SCRIPT.replace("{test_path}", test_path)], capture_output=True, text=True, timeout=1200)
        read = lambda name: (work / name).read_text() if (work / name).exists() else ""
        exits = dict(line.split("=") for line in read("exits").split())
        ids = [line.strip() for line in read("collect.log").splitlines() if "::" in line]
        before, after = read("before.log"), read("after.log")
        result = {
            "feature_ids": ids,
            "passed_before": sorted(passed_ids(before)),
            "passed_after": sorted(passed_ids(after)),
            "patch_applies": exits.get("apply_exit") == "0",
            "regression_ok": exits.get("regression_exit") == "0",
            "mutants": [m for m in read("mutants.log").splitlines() if m.strip()] if mutants else [],
            "logs": {"before": tail(before), "apply": tail(read("apply.log"), 20), "after": tail(after), "regression": tail(read("regression.log"), 30)},
        }
        result["nop_ok"] = bool(ids) and not result["passed_before"]
        result["oracle_ok"] = result["patch_applies"] and bool(ids) and set(ids) <= set(result["passed_after"]) and result["regression_ok"]
        return result


def problems(result: dict) -> str:
    """What is wrong, in words the model can act on."""
    out = []
    if not result["patch_applies"]:
        out.append("The solution edits do not apply:\n" + result["logs"]["apply"])
    if not result["feature_ids"]:
        out.append("No tests were collected from the test file:\n" + result["logs"]["after"])
    if result["passed_before"]:
        out.append("These new tests already PASS on the untouched repository, so they do not test the new feature (every new test must fail before the change):\n" + "\n".join(result["passed_before"]))
    missing = set(result["feature_ids"]) - set(result["passed_after"])
    if result["patch_applies"] and missing:
        out.append("With the solution applied these new tests FAIL:\n" + "\n".join(sorted(missing)) + "\n\nOutput:\n" + result["logs"]["after"])
    if result["patch_applies"] and not result["regression_ok"]:
        out.append("With the solution applied, existing tests of the repository FAIL (the change must not break existing behaviour):\n" + result["logs"]["regression"])
    return "\n\n".join(out)
