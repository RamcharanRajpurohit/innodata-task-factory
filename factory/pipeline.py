"""The task factory: one repository in, N validated Harbor feature tasks out."""
import json
import re
import subprocess
import time
from pathlib import Path

from . import check, llm, repo as repo_info
from .package import write_task

SYSTEM = """You are a senior maintainer of the Python library click (pallets/click). You design realistic feature-development work for this codebase: the kind of change a real contributor would open a pull request for. You never invent bug fixes; every task adds new behaviour or deliberately changes existing behaviour, and keeps every existing test passing."""

KINDS = [
    "a new parameter or option setting that changes how parsing or validation behaves",
    "a new rule or constraint between parameters, enforced with a clear error",
    "a change to generated output: help text, usage or formatting",
    "a new ParamType or a change to type conversion",
    "an interaction between commands, groups, contexts or callbacks",
    "a new testing or terminal utility in the public API",
    "a new behaviour for environment variables, defaults or prompts",
]

IDEAS_SCHEMA = {"type": "object", "properties": {"ideas": {"type": "array", "items": {"type": "object", "properties": {
    "slug": {"type": "string", "description": "short kebab-case id"},
    "title": {"type": "string"},
    "kind": {"type": "string", "description": "which of the listed kinds it is"},
    "files": {"type": "array", "items": {"type": "string"}, "description": "src files the change touches, at most 3"},
    "test_reference": {"type": "string", "description": "the existing test file closest to this feature, e.g. tests/test_options.py"},
    "new_names": {"type": "array", "items": {"type": "string"}, "description": "new public names, parameters or keyword arguments the feature adds"},
    "behaviour": {"type": "string", "description": "the new behaviour precisely, with edge cases, in 4-8 sentences"},
    "why": {"type": "string", "description": "why a real user would want this"},
}, "required": ["slug", "title", "kind", "files", "test_reference", "new_names", "behaviour", "why"]}}}, "required": ["ideas"]}

TASK_SCHEMA = {"type": "object", "properties": {
    "instruction": {"type": "string", "description": "instruction.md for the coding agent, in Markdown"},
    "edits": {"type": "array", "items": {"type": "object", "properties": {
        "path": {"type": "string"}, "search": {"type": "string", "description": "exact existing text, copied character for character, unique in the file; empty to append at the end of the file"},
        "replace": {"type": "string"}}, "required": ["path", "search", "replace"]}},
    "test_code": {"type": "string", "description": "the complete new pytest file"},
    "difficulty": {"type": "string", "enum": ["easy", "medium", "hard"]},
    "keywords": {"type": "array", "items": {"type": "string"}},
}, "required": ["instruction", "edits", "test_code", "difficulty", "keywords"]}


class Factory:
    def __init__(self, repo_dir: Path, out_dir: Path, run_dir: Path, base_commit: str, base_ref: str, image: str):
        self.repo, self.out, self.run_dir = repo_dir, out_dir, run_dir
        self.base_commit, self.base_ref, self.image = base_commit, base_ref, image
        self.meta = {"url": "https://github.com/pallets/click", "base_commit": base_commit, "base_ref": base_ref, "license": "BSD-3-Clause"}
        self.report = {"base_commit": base_commit, "base_ref": base_ref, "started": time.strftime("%Y-%m-%d %H:%M:%S"), "ideas": [], "tasks": [], "rejected": []}

    def log(self, *parts):
        print(*parts, flush=True)
        with open(self.run_dir / "factory.log", "a") as f:
            print(*parts, file=f)

    # ---------- 1. ideas ----------
    def ideas(self, n: int) -> list[dict]:
        prompt = f"""The repository is checked out at release {self.base_ref} ({self.base_commit}).

Its public API:
{repo_info.api_map(self.repo)}

Its test files:
{repo_info.tests_map(self.repo)}

The start of CHANGES.md (features that already exist, do not repeat them):
{repo_info.recent_changes(self.repo)}

Propose {n} feature-development tasks for this exact version. Rules:
- Each is a new feature or a deliberate change of behaviour, never a bug fix, small enough for one pull request (roughly 15-80 changed lines in src).
- They must differ in substance: different behaviour, rules or interactions, and different parts of the code. Use a different kind for each, from:
{chr(10).join('  - ' + k for k in KINDS)}
- Each must be testable with ordinary pytest tests through click's public API (CliRunner, invoke, Context), with no network, no real terminal and no timing.
- Do not propose anything click already has at this version.
- Prefer features real click users have asked for."""
        ideas = llm.ask(SYSTEM, prompt, IDEAS_SCHEMA, thinking="high")["ideas"]
        self.report["ideas"] = ideas
        (self.run_dir / "ideas.json").write_text(json.dumps(ideas, indent=2, ensure_ascii=False))
        return ideas

    # ---------- 2. one task ----------
    def context_for(self, idea: dict) -> str:
        parts = []
        for rel in idea["files"][:3]:
            path = self.repo / rel
            if path.exists():
                parts.append(f"===== {rel} =====\n{path.read_text()}")
        ref = self.repo / idea.get("test_reference", "")
        if ref.is_file():
            parts.append(f"===== {idea['test_reference']} (first 120 lines, for style) =====\n" + "\n".join(ref.read_text().splitlines()[:120]))
        conftest = self.repo / "tests" / "conftest.py"
        parts.append(f"===== tests/conftest.py =====\n{conftest.read_text()}")
        return "\n\n".join(parts)

    def write(self, idea: dict, feedback: str = "", previous: dict | None = None) -> dict:
        prompt = f"""Write the complete task package for this feature of click {self.base_ref}.

Feature: {idea['title']}
Kind: {idea['kind']}
Behaviour: {idea['behaviour']}
Why: {idea['why']}

Source and tests you need:
{self.context_for(idea)}

Produce:
1. "instruction": the requirement document a coding agent receives (it sees nothing else). Markdown, with a title, the motivation in one or two sentences, the exact public interface (names, parameters, defaults, types), the required behaviour as a numbered list including every edge case and the exact error type and message where the tests check one, and an example. Describe WHAT must happen, not how to implement it. Everything the tests check must be stated here; nothing the tests check may be left to guessing.
2. "edits": the reference implementation as search/replace edits on the files above. "search" must be copied exactly from the file shown, long enough to be unique. Keep the code in click's style with type hints and a docstring; update __init__.py exports if you add a public name.
3. "test_code": a new pytest file (it will be saved as tests/test_feature_<slug>.py) with 5 to 10 focused tests of the new behaviour through the public API, using the `runner` fixture from conftest.py where useful. Every test must FAIL on the current code and PASS with your implementation. Do not test unrelated existing behaviour. No network, no sleeps, no real terminal.
"""
        if previous:
            prompt += f"\n\nYour previous attempt:\n{json.dumps(previous, ensure_ascii=False)[:30000]}\n\nIt was checked by running it and these problems were found. Fix them, changing as little as needed:\n{feedback}"
        return llm.ask(SYSTEM, prompt, TASK_SCHEMA, thinking="medium")

    # ---------- 3. edits -> patch, mutants ----------
    def patch_from(self, edits: list[dict]) -> tuple[str, str]:
        """Applies the edits to the clean checkout and returns (unified diff, error)."""
        repo_info.git(self.repo, "checkout", "-q", "--", ".")
        try:
            for edit in edits:
                path = self.repo / edit["path"]
                if not path.exists():
                    return "", f"{edit['path']} does not exist"
                text = path.read_text()
                if not edit["search"]:
                    text = text.rstrip("\n") + "\n" + edit["replace"]
                elif text.count(edit["search"]) != 1:
                    return "", f"in {edit['path']} the search text appears {text.count(edit['search'])} times, it must appear exactly once:\n{edit['search'][:400]}"
                else:
                    text = text.replace(edit["search"], edit["replace"])
                path.write_text(text)
            return repo_info.git(self.repo, "diff"), ""
        finally:
            repo_info.git(self.repo, "checkout", "-q", "--", ".")

    MUTATIONS = [(r" == ", " != "), (r" != ", " == "), (r" < ", " <= "), (r" > ", " >= "), (r"\bTrue\b", "False"), (r"\bFalse\b", "True"), (r" and ", " or "), (r" or ", " and "), (r"\bnot ", "")]

    def mutants(self, edits: list[dict], limit: int = 8) -> list[str]:
        """Deliberately broken solutions: one edit left out, or one operator flipped in the new code."""
        out = []
        if len(edits) > 1:
            for i in range(len(edits)):
                patch, error = self.patch_from(edits[:i] + edits[i + 1:])
                if patch and not error:
                    out.append(patch)
        for i, edit in enumerate(edits):
            for pattern, repl in self.MUTATIONS:
                new_lines = [line for line in edit["replace"].splitlines() if line not in edit["search"] and re.search(pattern, line) and not line.strip().startswith(("#", '"', "'"))]
                if not new_lines:
                    continue
                line = new_lines[0]
                changed = dict(edit, replace=edit["replace"].replace(line, re.sub(pattern, repl, line, count=1), 1))
                patch, error = self.patch_from(edits[:i] + [changed] + edits[i + 1:])
                if patch and not error:
                    out.append(patch)
        return out[:limit]

    # ---------- 4. the loop ----------
    def build(self, idea: dict, repairs: int = 2) -> dict | None:
        slug = re.sub(r"[^a-z0-9-]", "-", idea["slug"].lower()).strip("-")[:40]
        test_path = f"tests/test_feature_{slug.replace('-', '_')}.py"
        clash = repo_info.exists_upstream(self.repo, idea.get("new_names", []))
        if clash:
            self.log(f"  rejected {slug}: already upstream ({', '.join(clash)})")
            self.report["rejected"].append({"slug": slug, "reason": f"already upstream: {clash}"})
            return None
        spec, feedback, history = None, "", []
        for attempt in range(repairs + 1):
            spec = self.write(idea, feedback, spec)
            patch, error = self.patch_from(spec["edits"])
            if error:
                result = {"patch_applies": False, "nop_ok": False, "oracle_ok": False, "feature_ids": [], "passed_before": [], "passed_after": []}
                feedback = "The edits could not be applied: " + error
            else:
                result = check.run(self.image, test_path, spec["test_code"], patch)
                feedback = check.problems(result)
            history.append({"attempt": attempt + 1, "nop_ok": result["nop_ok"], "oracle_ok": result["oracle_ok"], "tests": len(result["feature_ids"]), "problems": feedback[:1500]})
            self.log(f"  {slug} attempt {attempt + 1}: tests={len(result['feature_ids'])} nop_ok={result['nop_ok']} oracle_ok={result['oracle_ok']}")
            if result["nop_ok"] and result["oracle_ok"]:
                break
        else:
            self.report["rejected"].append({"slug": slug, "reason": "did not pass the checks", "history": history})
            return None
        mutants = self.mutants(spec["edits"])
        (self.run_dir / "mutants" / slug).mkdir(parents=True, exist_ok=True)
        for i, m in enumerate(mutants):
            (self.run_dir / "mutants" / slug / f"m{i:02d}.patch").write_text(m)
        mutated = check.run(self.image, test_path, spec["test_code"], patch, mutants) if mutants else {"mutants": []}
        killed = sum("killed" in m for m in mutated["mutants"])
        tried = sum(("killed" in m) or ("survived" in m) for m in mutated["mutants"])
        pass_to_pass = [line.strip() for line in (Path(__file__).parent / "cache" / f"click-{self.base_ref}-tests.txt").read_text().splitlines() if "::" in line]
        task = write_task(self.out, {"slug": slug, "title": idea["title"], "instruction": spec["instruction"], "patch": patch, "test_path": test_path,
                                     "test_code": spec["test_code"], "keywords": spec["keywords"], "difficulty": spec["difficulty"]},
                          self.meta, pass_to_pass, result["feature_ids"])
        entry = {"slug": slug, "title": idea["title"], "kind": idea["kind"], "files": idea["files"], "attempts": history, "feature_tests": len(result["feature_ids"]),
                 "changed_lines": sum(1 for line in patch.splitlines() if line[:1] in "+-" and line[:3] not in ("+++", "---")),
                 "mutants": {"killed": killed, "tried": tried, "detail": mutated["mutants"]}, "path": str(task)}
        self.report["tasks"].append(entry)
        self.log(f"  built {slug}: {entry['feature_tests']} tests, {entry['changed_lines']} changed lines, mutants killed {killed}/{tried}")
        return entry

    def run(self, n: int, spare: int = 2) -> dict:
        ideas = self.ideas(n + spare)
        self.log(f"{len(ideas)} ideas: " + "; ".join(i["slug"] for i in ideas))
        used_kinds = set()
        for idea in ideas:
            if len(self.report["tasks"]) >= n:
                break
            if idea["kind"] in used_kinds:
                self.report["rejected"].append({"slug": idea["slug"], "reason": "same kind as an earlier task"})
                continue
            self.log(f"- {idea['slug']} ({idea['kind']})")
            if self.build(idea):
                used_kinds.add(idea["kind"])
        self.report["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
        self.report["model_calls"] = llm.calls
        (self.run_dir / "report.json").write_text(json.dumps(self.report, indent=2, ensure_ascii=False))
        return self.report
