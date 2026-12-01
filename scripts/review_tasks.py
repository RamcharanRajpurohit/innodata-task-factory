"""Runs the Tribunal (factory/tribunal.py) on finished task folders and writes back what it improves:
instruction.md, the feature test file, fail_to_pass.json and [metadata.quality] in task.toml.
The full review (adversaries, solver traces, critic, judge) goes to evidence/tribunal/<task>.json.

usage: python3 scripts/review_tasks.py tasks/<task> [...]"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from factory import llm, tribunal  # noqa: E402
from factory.repo import git  # noqa: E402

REPO = ROOT / "repos" / "click"
for folder in map(Path, sys.argv[1:]):
    toml = (folder / "task.toml").read_text()
    commit = toml.split('base_commit = "')[1].split('"')[0]
    git(REPO, "checkout", "-q", commit)
    test_file = next((folder / "tests").glob("test_feature_*.py"))
    task = {"instruction": (folder / "instruction.md").read_text(), "patch": (folder / "solution" / "solution.patch").read_text(),
            "test_code": test_file.read_text(), "test_path": f"tests/{test_file.name}",
            "feature_ids": json.loads((folder / "tests" / "fail_to_pass.json").read_text())}
    print(f"- {folder.name}")
    calls_before = len(llm.calls)
    done = tribunal.review(f"factory-click:{commit[:12]}", REPO, task, log=print)
    new, review = done["task"], done["review"]
    review["model_calls"] = llm.calls[calls_before:]
    (folder / "instruction.md").write_text(new["instruction"].rstrip() + "\n")
    test_file.write_text(new["test_code"])
    (folder / "tests" / "fail_to_pass.json").write_text(json.dumps(new["feature_ids"], indent=1) + "\n")
    quality = tribunal.quality(review)
    toml = toml.split("\n[metadata.quality]")[0].rstrip() + "\n\n[metadata.quality]\n" + "\n".join(f"{k} = {json.dumps(v)}" for k, v in quality.items()) + "\n"
    (folder / "task.toml").write_text(toml)
    out = ROOT / "evidence" / "tribunal"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{folder.name}.json").write_text(json.dumps({"before": task, "after": new, "review": review}, indent=2, ensure_ascii=False))
    print(f"  {quality}")
