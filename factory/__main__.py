"""python -m factory: build N Harbor feature tasks from pallets/click, check them, and write a report."""
import argparse
import re
import json
import subprocess
import time
from pathlib import Path

from .pipeline import Factory

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = Path(__file__).parent / "templates"


def sh(*cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def base_image(commit: str, image: str):
    """The repository at the starting commit, as the tasks' environment builds it; its own tests must pass."""
    dockerfile = (TEMPLATES / "Dockerfile").read_text().replace("{base_commit}", commit)
    build = subprocess.run(["docker", "build", "-q", "-t", image, "-"], input=dockerfile, capture_output=True, text=True)
    if build.returncode:
        raise SystemExit("docker build failed:\n" + build.stderr[-2000:])


def existing_tests(image: str, ref: str) -> Path:
    """Runs the repository's own suite at the starting commit. It must pass; the tests that PASSED
    (not skipped) become pass_to_pass for every task."""
    cache = Path(__file__).parent / "cache" / f"click-{ref}-passed.txt"
    if not cache.exists():
        suite = sh("docker", "run", "--rm", "--network", "none", image, "python", "-m", "pytest", "-p", "no:cacheprovider", "-q", "-rA", "tests")
        if suite.returncode:
            raise SystemExit("the repository's own tests fail at this commit; choose another commit:\n" + suite.stdout[-1500:])
        cache.parent.mkdir(exist_ok=True)
        cache.write_text("\n".join(sorted(set(re.findall(r"^PASSED (.+?) *$", suite.stdout, re.M)))) + "\n")
    return cache


def harbor(task: Path, agent: str, out: Path) -> float | None:
    """Harbor's own check of one task; returns the reward, or None if the trial crashed."""
    harbor_bin = ROOT / ".venv" / "bin" / "harbor"
    sh(str(harbor_bin), "run", "-p", str(task), "-a", agent, "-k", "1", "-o", str(out), "--no-delete", "-y", timeout=1800)
    rewards = [float(p.read_text().strip()) for p in out.rglob("reward.txt")]
    return rewards[-1] if rewards else None


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default=str(ROOT / "repos" / "click"), help="local clone of pallets/click")
    ap.add_argument("--commit", default="cf19179e8e2fd54c601378cec9e0d21bb12b6fb1", help="starting commit (full hash); its tests must pass")
    ap.add_argument("--ref", default="8.5.1", help="name of the starting commit, for the record")
    ap.add_argument("--n", type=int, default=5, help="number of tasks to produce")
    ap.add_argument("--out", default=str(ROOT / "tasks"), help="where the task folders go")
    ap.add_argument("--no-tribunal", action="store_true", help="skip the Tribunal (blind solver, adversaries, strengthener, judge)")
    ap.add_argument("--solver-steps", type=int, default=20, help="tool calls the blind solver may make per attempt")
    ap.add_argument("--harbor", action="store_true", help="also run Harbor's nop and oracle checks on every task (needs docker compose)")
    a = ap.parse_args()

    run_dir = ROOT / "runs" / time.strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True)
    repo = Path(a.repo)
    subprocess.run(["git", "-C", str(repo), "fetch", "-q", "origin"], check=False)
    subprocess.run(["git", "-C", str(repo), "checkout", "-q", a.commit], check=True)
    image = f"factory-click:{a.commit[:12]}"
    print(f"base image {image}"); base_image(a.commit, image)
    existing_tests(image, a.ref)
    factory = Factory(repo, Path(a.out), run_dir, a.commit, a.ref, image, tribunal=not a.no_tribunal, solver_steps=a.solver_steps)
    report = factory.run(a.n)
    if a.harbor:
        for task in report["tasks"]:
            task["harbor"] = {agent: harbor(Path(task["path"]), agent, run_dir / "harbor" / f"{task['slug']}-{agent}") for agent in ("nop", "oracle")}
            print(f"harbor {task['slug']}: {task['harbor']}")
        (run_dir / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"\n{len(report['tasks'])} tasks in {a.out}; report: {run_dir / 'report.json'}")


if __name__ == "__main__":
    main()
