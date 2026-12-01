"""Re-applies the current verifier (test.sh, reward.py) and the pass_to_pass list to existing task
folders, so older tasks get the same grading as new ones. usage: python3 scripts/refresh_verifier.py tasks/*"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from factory.package import TEMPLATES, fill  # noqa: E402

for task in map(Path, sys.argv[1:]):
    toml = (task / "task.toml").read_text()
    commit = toml.split('base_commit = "')[1].split('"')[0]
    ref = toml.split('base_ref = "')[1].split('"')[0]
    test_name = next(p.name for p in (task / "tests").glob("test_feature_*.py"))
    (task / "tests" / "test.sh").write_text(fill((TEMPLATES / "test.sh").read_text(), test_name=test_name, test_path=f"tests/{test_name}", base_commit=commit))
    (task / "tests" / "reward.py").write_text((TEMPLATES / "reward.py").read_text())
    passed = [l.strip() for l in (ROOT / "factory" / "cache" / f"click-{ref}-passed.txt").read_text().splitlines() if "::" in l]
    (task / "tests" / "pass_to_pass.json").write_text(json.dumps(passed, indent=1) + "\n")
    print(task.name, len(passed))
