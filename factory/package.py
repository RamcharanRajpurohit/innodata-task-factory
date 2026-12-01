"""Turns one task spec into a Harbor 0.25 task folder."""
import json
import shutil
from pathlib import Path

TEMPLATES = Path(__file__).parent / "templates"


def fill(text, **values):
    for key, value in values.items():
        text = text.replace("{" + key + "}", str(value))
    return text


def plain(text: str) -> str:
    """A model sometimes escapes its newlines twice, so the Markdown arrives as one line with literal \\n in it."""
    if "\n" not in text.strip() and "\\n" in text:
        text = text.encode().decode("unicode_escape").encode("latin-1").decode("utf-8")
    return text


def write_task(out_dir: Path, spec: dict, repo: dict, pass_to_pass: list[str], fail_to_pass: list[str]) -> Path:
    """spec: slug, title, instruction, patch, test_path, test_code, keywords, difficulty.
    repo: url, base_commit, base_ref, license."""
    task = out_dir / spec["slug"]
    if task.exists():
        shutil.rmtree(task)
    (task / "environment").mkdir(parents=True)
    (task / "solution").mkdir()
    (task / "tests").mkdir()
    test_name = Path(spec["test_path"]).name

    (task / "instruction.md").write_text(plain(spec["instruction"]).strip() + "\n")
    (task / "environment" / "Dockerfile").write_text(fill((TEMPLATES / "Dockerfile").read_text(), base_commit=repo["base_commit"]))
    (task / "solution" / "solution.patch").write_text(spec["patch"] if spec["patch"].endswith("\n") else spec["patch"] + "\n")
    shutil.copy(TEMPLATES / "solve.sh", task / "solution" / "solve.sh")
    (task / "tests" / test_name).write_text(spec["test_code"])
    (task / "tests" / "test.sh").write_text(fill((TEMPLATES / "test.sh").read_text(), test_name=test_name, test_path=spec["test_path"], base_commit=repo["base_commit"]))
    shutil.copy(TEMPLATES / "reward.py", task / "tests" / "reward.py")
    (task / "tests" / "fail_to_pass.json").write_text(json.dumps(fail_to_pass, indent=1) + "\n")
    (task / "tests" / "pass_to_pass.json").write_text(json.dumps(pass_to_pass, indent=1) + "\n")
    for script in ("solution/solve.sh", "tests/test.sh"):
        (task / script).chmod(0o755)
    (task / "task.toml").write_text(fill(
        (TEMPLATES / "task.toml").read_text(),
        name=f"innodata/{spec['slug']}",
        description=spec["title"].replace('"', "'"),
        keywords=json.dumps(spec.get("keywords", [])),
        repo_url=repo["url"], base_commit=repo["base_commit"], base_ref=repo["base_ref"], license=repo["license"],
        difficulty=spec.get("difficulty", "medium"),
    ))
    if spec.get("quality"):  # the Tribunal's findings, see factory/tribunal.py
        lines = [f"{k} = {json.dumps(v)}" for k, v in spec["quality"].items()]
        with open(task / "task.toml", "a") as f:
            f.write("\n[metadata.quality]\n" + "\n".join(lines) + "\n")
    return task
