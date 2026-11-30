"""What the model is shown about the repository: its public API, its tests and its recent history."""
import ast
import subprocess
from pathlib import Path


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout


def api_map(repo: Path, package: str = "src/click") -> str:
    """One line per public function, class and method, with its signature and first docstring line."""
    lines = []
    for path in sorted((repo / package).glob("*.py")):
        tree = ast.parse(path.read_text())
        rel = path.relative_to(repo)
        lines.append(f"## {rel} ({len(path.read_text().splitlines())} lines)")
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and not node.name.startswith("_"):
                lines.append("  " + describe(node))
                if isinstance(node, ast.ClassDef):
                    for item in node.body:
                        if isinstance(item, ast.FunctionDef) and (not item.name.startswith("_") or item.name == "__init__"):
                            lines.append("    " + describe(item))
    return "\n".join(lines)


def describe(node) -> str:
    doc = (ast.get_docstring(node) or "").strip().split("\n")[0][:100]
    if isinstance(node, ast.ClassDef):
        return f"class {node.name}  # {doc}"
    args = ast.unparse(node.args)
    return f"def {node.name}({args[:160]})  # {doc}"


def tests_map(repo: Path) -> str:
    return "\n".join(f"{p.relative_to(repo)} ({len(p.read_text().splitlines())} lines)" for p in sorted((repo / "tests").rglob("test_*.py")))


def recent_changes(repo: Path, chars: int = 6000) -> str:
    path = repo / "CHANGES.md"
    return path.read_text()[:chars] if path.exists() else ""


def exists_upstream(repo: Path, names: list[str], upstream: str = "origin/main") -> list[str]:
    """Names the feature would add that upstream added after the starting commit: such a feature is not new.
    A name already present at the starting commit is an ordinary word of the codebase, not a sign of the feature."""
    grep = lambda name, ref: subprocess.run(["git", "-C", str(repo), "grep", "-q", "-w", name, ref, "--", "src"]).returncode == 0
    return [name for name in names if len(name) >= 4 and grep(name, upstream) and not grep(name, "HEAD")]
