"""The Tribunal: independent agents that attack a finished task before it is kept.

A task that passes the Docker checks can still be bad in ways those checks cannot see. Published
audits of SWE-bench-style benchmarks name three: the instruction leaves out what the tests check
(OpenAI's SWE-bench Verified review flagged 38.3% of samples as underspecified), the tests are too
weak to reject wrong solutions (SWE-Bench+, UTBoost, PatchDiff), and the grading can be gamed
(ImpossibleBench, Terminal-Bench). Each agent here goes after one of those:

  Solver      a tool-using agent in the task's own container that sees ONLY instruction.md, explores
              the repository, edits it and runs code, then submits. The hidden tests grade it.
  Critic      when the Solver fails, reads the failure and decides: the Solver's mistake, or a gap
              in the instruction. A gap is fixed in the instruction and the Solver tries again.
  Saboteur    writes plausible but wrong implementations, each breaking one stated requirement, the
              way a careless engineer would (LLM mutants, as in Meta's ACH and SWE-smith).
  Shortcut    implements only the example and the happy path, nothing else.
  Strengthener gets every Saboteur, Shortcut and operator mutant the tests did not catch and adds
              tests that catch them; the new tests must still fail before and pass with the
              reference (the MuTAP loop). A mutant it shows to be equivalent is recorded as such.
  Judge       scores the final task on OpenAI's SWE-bench Verified rubric: instruction clarity and
              test fairness 0-3, and the effort a skilled engineer needs.

Model calls per task: Saboteur 1, Shortcut 1, Strengthener 0-1, Judge 1, Critic 0-2, Solver up to
`steps` per attempt. All agents use AGENT_MODELS, a different model order from the task author.
"""
import json
import re
import shlex
import subprocess
import uuid
from pathlib import Path

from . import check, llm
from .repo import git

SOLVER_SYSTEM = """You are a careful software engineer. You get a feature request for the Python library click and a terminal in its checkout (/app). Explore the code (read files with line numbers), implement the feature in src/ by replacing line ranges, then BEFORE submitting run a short `python -c` script that exercises the new behaviour and the error cases from the request, and fix what it shows. Keep each edit to the smallest line range that needs changing. Spend at most a third of your steps exploring. Hidden tests will grade your change, and all of click's existing tests must keep passing. Work only from the request; do not look for or write the grading tests."""

STEP_SCHEMA = {"type": "object", "properties": {
    "thought": {"type": "string", "description": "one or two sentences: what you learned and what you do next"},
    "tool": {"type": "string", "enum": ["list", "read", "grep", "edit", "run", "submit"]},
    "path": {"type": "string", "description": "list/read/edit: path relative to /app"},
    "start": {"type": "integer", "minimum": 1, "maximum": 20000, "description": "read/edit: first line (1-based); 1 if unused"},
    "end": {"type": "integer", "minimum": 1, "maximum": 20000, "description": "read/edit: last line; for edit, the last line being replaced (start - 1 to insert before start); 1 if unused"},
    "pattern": {"type": "string", "description": "grep: regular expression, searched in src/ and tests/; empty if unused"},
    "replace": {"type": "string", "description": "edit: the new text for lines start..end (inclusive), with correct indentation; to insert without removing, use end = start - 1"},
    "command": {"type": "string", "description": "run: a shell command, e.g. python -c '...' or python -m pytest -q tests/test_x.py; empty if unused"},
}, "required": ["thought", "tool", "path", "start", "end", "pattern", "replace", "command"]}

EDITS = {"type": "array", "items": {"type": "object", "properties": {
    "path": {"type": "string"}, "search": {"type": "string"}, "replace": {"type": "string"}}, "required": ["path", "search", "replace"]}}

SABOTEUR_SCHEMA = {"type": "object", "properties": {"mutants": {"type": "array", "items": {"type": "object", "properties": {
    "breaks": {"type": "string", "description": "which stated requirement this version gets wrong, and how"},
    "edits": EDITS}, "required": ["breaks", "edits"]}}}, "required": ["mutants"]}

SHORTCUT_SCHEMA = {"type": "object", "properties": {"edits": EDITS}, "required": ["edits"]}

STRENGTHEN_SCHEMA = {"type": "object", "properties": {
    "test_code": {"type": "string", "description": "the complete new test file: all existing tests plus the new ones"},
    "equivalent": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "why": {"type": "string"}}, "required": ["name", "why"]},
                   "description": "survivors that behave exactly like the reference for every input the instruction allows, so no test can catch them"},
    "instruction_additions": {"type": "string", "description": "requirement lines to add to the instruction if a new test checks behaviour it does not state yet; empty if none"},
}, "required": ["test_code", "equivalent", "instruction_additions"]}

CRITIC_SCHEMA = {"type": "object", "properties": {
    "verdict": {"type": "string", "enum": ["solver_mistake", "instruction_gap"]},
    "explanation": {"type": "string"},
    "revised_instruction": {"type": "string", "description": "for instruction_gap: the full instruction.md with the missing requirements stated; otherwise empty"},
}, "required": ["verdict", "explanation", "revised_instruction"]}

JUDGE_SCHEMA = {"type": "object", "properties": {
    "clarity": {"type": "integer", "minimum": 0, "maximum": 3, "description": "0-3, OpenAI's underspecification scale"},
    "test_fairness": {"type": "integer", "minimum": 0, "maximum": 3, "description": "0-3, OpenAI's 'tests reject valid solutions' scale"},
    "effort": {"type": "string", "enum": ["<15 min", "15 min - 1 hour", "1-4 hours", ">4 hours"]},
    "notes": {"type": "string"},
}, "required": ["clarity", "test_fairness", "effort", "notes"]}

RUBRIC = """Score with the rubric OpenAI used to build SWE-bench Verified.
clarity (is the instruction well specified enough for a meaningful solution?):
 0 = well specified, clear what a successful solution looks like
 1 = some blanks to fill in, but a sensible interpretation is clear
 2 = vague, room for ambiguity, unclear what a successful solution looks like
 3 = almost impossible to know what is required without more information
test_fairness (do the tests accept every reasonable solution of the instruction?):
 0 = tests accept all reasonable solutions
 1 = tests accept most reasonable solutions; unusual ones may fail
 2 = tests work but reject some reasonable solutions (they rely on details not in the instruction)
 3 = tests are too broad, or check something other than what the instruction asks
effort: time an experienced engineer who knows click needs for the reference change."""


def _find(text: str, search: str) -> tuple[int, int] | None:
    """The span of `search` in `text`: exact if unique, else matching line by line with surrounding
    whitespace ignored (cheap models often get indentation slightly wrong)."""
    if text.count(search) == 1:
        i = text.index(search)
        return i, i + len(search)
    want = [l.strip() for l in search.strip("\n").splitlines()]
    lines = text.splitlines(keepends=True)
    hits = [i for i in range(len(lines) - len(want) + 1) if [l.strip() for l in lines[i:i + len(want)]] == want]
    if len(hits) != 1:
        return None
    start = sum(len(l) for l in lines[:hits[0]])
    return start, start + sum(len(l) for l in lines[hits[0]:hits[0] + len(want)])


def _apply(repo: Path, edits: list[dict], base_patch: str = "") -> tuple[str, str]:
    """Applies search/replace edits (on top of base_patch, if given) to the clean checkout; returns
    (diff against the starting commit, error) and resets the checkout."""
    git(repo, "checkout", "-q", "--", ".")
    try:
        if base_patch:
            subprocess.run(["git", "-C", str(repo), "apply", "--whitespace=nowarn", "-"], input=base_patch, text=True, check=True, capture_output=True)
        for e in edits:
            path = repo / e["path"]
            if not path.exists():
                return "", f"{e['path']} does not exist"
            text = path.read_text()
            if not e["search"]:
                path.write_text(text.rstrip("\n") + "\n" + e["replace"])
                continue
            span = _find(text, e["search"])
            if not span:
                return "", f"search text not found exactly once in {e['path']}"
            path.write_text(text[:span[0]] + e["replace"] + ("\n" if e["replace"] and not e["replace"].endswith("\n") and text[span[1] - 1:span[1]] == "\n" else "") + text[span[1]:])
        return git(repo, "diff"), ""
    finally:
        git(repo, "checkout", "-q", "--", ".")


MUTATIONS = [(r" == ", " != "), (r" != ", " == "), (r" < ", " <= "), (r" > ", " >= "), (r" <= ", " < "), (r" >= ", " > "),
             (r"\bTrue\b", "False"), (r"\bFalse\b", "True"), (r" and ", " or "), (r" or ", " and "), (r"\bnot ", ""),
             (r"\bis None\b", "is not None"), (r"\bis not None\b", "is None"), (r" \+ 1\b", ""), (r" - 1\b", "")]


def operator_mutants(patch: str, limit: int = 10) -> list[str]:
    """Flips one operator in one added line of the patch (SWE-smith's procedural edits). Line counts
    do not change, so every mutant is still a valid patch."""
    lines, out = patch.splitlines(keepends=True), []
    for i, line in enumerate(lines):
        body = line[1:].strip()
        if not line.startswith("+") or line.startswith("+++") or body.startswith(("#", '"', "'")) or not body:
            continue
        for pattern, repl in MUTATIONS:
            if re.search(pattern, line[1:]):
                out.append("".join(lines[:i] + ["+" + re.sub(pattern, repl, line[1:], count=1)] + lines[i + 1:]))
                break
    return out[:limit]


def touched_files(patch: str) -> list[str]:
    return re.findall(r"^\+\+\+ b/(\S+)", patch, re.M)


def source_of(repo: Path, files: list[str]) -> str:
    return "\n\n".join(f"===== {f} =====\n{(repo / f).read_text()}" for f in files if (repo / f).exists())


# ---------------------------------------------------------------- Solver (the agent)
class Container:
    """The task's own image, running, with no network: the Solver's terminal."""

    def __init__(self, image: str):
        self.name = "solver-" + uuid.uuid4().hex[:8]
        subprocess.run(["docker", "run", "-d", "--rm", "--network", "none", "--name", self.name, image, "sleep", "3600"], check=True, capture_output=True)

    def sh(self, command: str, timeout: int = 120, stdin: str | None = None) -> str:
        r = subprocess.run(["docker", "exec", "-i", "-w", "/app", self.name, "bash", "-c", f"timeout {timeout} bash -c {shlex.quote(command)}"],
                           input=stdin, capture_output=True, text=True, timeout=timeout + 30)
        return (r.stdout + r.stderr)[-6000:] or f"(exit {r.returncode}, no output)"

    def close(self):
        subprocess.run(["docker", "rm", "-f", self.name], capture_output=True)


EDIT_HELPER = r"""
import json, sys, pathlib
e = json.load(sys.stdin); p = pathlib.Path(e["path"])
if not p.exists(): print("no such file"); sys.exit()
lines = p.read_text().splitlines(keepends=True)
start, end = int(e.get("start") or 0), int(e.get("end") or 0)
if start < 1 or start > len(lines) + 1 or end < start - 1 or end > len(lines):
    print(f"bad line range {start}-{end}; the file has {len(lines)} lines"); sys.exit()
new = e.get("replace", "")
new = new if new.endswith("\n") or not new else new + "\n"
old = p.read_text()
lines[start - 1:end] = [new] if new else []
p.write_text("".join(lines))
if p.suffix == ".py":  # SWE-agent's guard: an edit that breaks the syntax is undone at once
    import py_compile
    try:
        py_compile.compile(str(p), doraise=True)
    except py_compile.PyCompileError as err:
        p.write_text(old)
        print("EDIT REJECTED, the file is unchanged. It would not compile:")
        print(str(err).splitlines()[-1][:300])
        print("Re-read the lines you are replacing and send the complete, correctly indented code for exactly that range.")
        sys.exit()
out = p.read_text().splitlines()
a, b = max(1, start - 3), min(len(out), start + new.count("\n") + 3)
print(f"edited lines {start}-{end}. The file now reads:")
print("\n".join(f"{i}: {out[i - 1]}" for i in range(a, b + 1)))
"""


def solve(image: str, instruction: str, steps: int = 20, log=print) -> dict:
    """The blind Solver: a ReAct loop with list/read/grep/edit/run tools. Returns its patch and trace."""
    box = Container(image)
    trace = []
    try:
        files = box.sh("ls src/click")
        history = f"Feature request (instruction.md):\n\n{instruction}\n\nFiles in src/click:\n{files}\n"
        for step in range(steps):
            left = steps - step
            nudge = " Start editing now: you have enough context." if step >= steps // 3 and not any(x["tool"] == "edit" for x in trace) else ""
            nudge += " Finish: check your change with one run, then submit." if left <= 3 else ""
            prompt = history + f"\nStep {step + 1} of {steps} ({left} left).{nudge} Choose the next tool call."
            act = llm.ask(SOLVER_SYSTEM, prompt, STEP_SCHEMA, thinking="low", models=llm.AGENT_MODELS, role="solver")
            tool = act["tool"]
            if tool == "submit":
                trace.append({"tool": "submit", "thought": act["thought"]})
                break
            if tool == "list":
                obs = box.sh(f"find {shlex.quote(act.get('path') or '.')} -maxdepth 2 -not -path '*/.git*' | head -80")
            elif tool == "read":
                a, b = act.get("start") or 1, act.get("end") or (act.get("start") or 1) + 150
                obs = box.sh(f"awk -v a={int(a)} -v b={int(min(b, a + 250))} 'NR>=a && NR<=b {{printf \"%d: %s\\n\", NR, $0}}' {shlex.quote(act.get('path', ''))}")
            elif tool == "grep":
                obs = box.sh(f"grep -rnE {shlex.quote(act.get('pattern', ''))} src tests | head -40")
            elif tool == "edit":
                obs = box.sh(f"python3 -c {shlex.quote(EDIT_HELPER)}", stdin=json.dumps({k: act.get(k, "") for k in ("path", "start", "end", "replace")}))
            else:
                obs = box.sh(act.get("command", "true"))
            trace.append({"tool": tool, "thought": act["thought"], "args": {k: (str(act[k])[:200]) for k in ("path", "pattern", "command", "start", "end", "replace") if act.get(k) is not None},
                          "observation": obs[:400]})
            history += f"\n> {tool} {json.dumps({k: act[k] for k in act if k not in ('thought', 'tool')})[:600]}\n{obs[:3500]}\n"
        patch = box.sh("git diff -- src")
        return {"patch": patch if patch.startswith("diff") else "", "steps": len(trace), "trace": trace}
    finally:
        box.close()


# ---------------------------------------------------------------- the review
def review(image: str, repo: Path, task: dict, steps: int = 20, log=print, extra: dict | None = None) -> dict:
    """task: instruction, patch, test_code, test_path. Returns the improved task and what happened."""
    task = dict(task)
    files = touched_files(task["patch"])
    source = source_of(repo, files)
    subprocess.run(["git", "-C", str(repo), "apply", "--whitespace=nowarn", "-"], input=task["patch"], text=True, check=True, capture_output=True)
    source_after = source_of(repo, files)
    git(repo, "checkout", "-q", "--", ".")
    out = {"adversaries": {}, "solver": [], "critic": [], "strengthened": None, "judge": None}

    # 1. adversaries: operator mutants, Saboteur, Shortcut
    adversaries = dict(extra or {}, **{f"op{i:02d}": m for i, m in enumerate(operator_mutants(task["patch"]))})
    sab = llm.ask("You write realistic wrong code to test whether a test suite is strong.", f"""Instruction a developer was given:
{task['instruction']}

The correct change (reference patch):
{task['patch']}

Current source of the files it touches:
{source}

Write 4 versions of this change that a careless engineer could plausibly ship. Each must look reasonable, compile, keep click's existing behaviour, and get exactly ONE requirement of the instruction wrong (a missed edge case, a wrong default, an off-by-one, a wrong error type or message, the wrong order of checks). Give each as small search/replace edits on the files AS CHANGED BY THE REFERENCE (shown below), copying the search text exactly.

The files with the reference applied:
{source_after}""",
                  SABOTEUR_SCHEMA, thinking="medium", models=llm.AGENT_MODELS, role="saboteur")
    for i, m in enumerate(sab["mutants"]):
        diff, err = _apply(repo, m["edits"], base_patch=task["patch"])
        if diff and not err:
            adversaries[f"sab{i}"] = diff
            out["adversaries"][f"sab{i}"] = {"breaks": m["breaks"]}
    short = llm.ask("You are a developer in a hurry.", f"""Implement this request in click with the least code that makes its example work. Handle only the happy path: skip edge cases, validation and error messages.

{task['instruction']}

Current source:
{source}

Give the change as search/replace edits on these files.""", SHORTCUT_SCHEMA, thinking="low", models=llm.AGENT_MODELS, role="shortcut")
    diff, err = _apply(repo, short["edits"])
    if diff and not err:
        adversaries["shortcut"] = diff

    def attack(test_code):
        names = list(adversaries)
        r = check.run(image, task["test_path"], test_code, task["patch"], [adversaries[n] for n in names])
        verdict = {}
        for line in r["mutants"]:
            idx, state = line.split(".patch ")[0].lstrip("m"), line.split()[-1]
            verdict[names[int(idx)]] = state
        return r, verdict

    _, before = attack(task["test_code"])
    survivors = [n for n, s in before.items() if s == "survived"]
    out["mutation_before"] = {"caught": sum(s == "killed" for s in before.values()), "total": sum(s in ("killed", "survived") for s in before.values()), "survived": survivors}
    log(f"    adversaries: {len(adversaries)} ({sum(n.startswith(('op', 'drop')) for n in adversaries)} operator or dropped-edit, {sum(n.startswith('sab') for n in adversaries)} saboteur, {'1' if 'shortcut' in adversaries else '0'} shortcut); caught {out['mutation_before']['caught']}/{out['mutation_before']['total']}")

    # 2. Strengthener: kill the survivors
    if survivors:
        strengthen_prompt = (f"""Instruction:
{task['instruction']}

Reference patch (correct):
{task['patch']}

Current test file ({task['test_path']}):
{task['test_code']}

These wrong versions of the change still PASS every test:
""" + "\n\n".join(f"--- {n} ---\n{adversaries[n]}" for n in survivors) + f"""

Return the complete test file with new tests added so that each wrong version fails at least one test, while the reference still passes all of them. Test only behaviour the instruction states, through click's public API only (never a private name starting with _), no network or timing. If a wrong version behaves exactly like the reference for every input the instruction allows, list it under "equivalent" with the reason instead. If a new test needs behaviour the instruction does not state yet, put the requirement lines to add in "instruction_additions".""")
        st = llm.ask("You write precise pytest tests for click features.", strengthen_prompt, STRENGTHEN_SCHEMA, thinking="medium", models=llm.AGENT_MODELS, role="strengthener")
        r0 = check.run(image, task["test_path"], st["test_code"], task["patch"])
        private = private_api(st["test_code"], task["patch"])
        if private:
            r0["oracle_ok"] = False
        if not (r0["nop_ok"] and r0["oracle_ok"]):  # one repair round, like the task writer gets
            st = llm.ask("You write precise pytest tests for click features.", strengthen_prompt + f"\n\nYour previous file:\n{st['test_code']}\n\nIt was run and has these problems; fix them:\n{check.problems(r0)}" + (f"\\nIt also uses private names {private}; test through the public API only." if private else ""),
                         STRENGTHEN_SCHEMA, thinking="medium", models=llm.AGENT_MODELS, role="strengthener")
        r, after = attack(st["test_code"])
        equivalent = {e["name"] for e in st["equivalent"]}
        valid = r["nop_ok"] and r["oracle_ok"] and not private_api(st["test_code"], task["patch"])
        caught = sum(s == "killed" for s in after.values())
        if valid and caught > out["mutation_before"]["caught"]:
            task["test_code"] = st["test_code"]
            task["feature_ids"] = r["feature_ids"]
            if st["instruction_additions"].strip():
                task["instruction"] = task["instruction"].rstrip() + "\n\n## Additional requirements\n" + st["instruction_additions"].strip() + "\n"
        else:
            after = before
        out["strengthened"] = {"accepted": valid and caught > out["mutation_before"]["caught"], "valid": valid,
                               "equivalent_claimed": sorted(equivalent)}
        killable = [n for n, s in after.items() if s in ("killed", "survived") and n not in equivalent]
        out["mutation_after"] = {"caught": sum(after[n] == "killed" for n in killable), "total": len(killable),
                                 "survived": [n for n in killable if after[n] == "survived"], "equivalent": sorted(equivalent & set(after))}
        log(f"    strengthener: {'accepted' if out['strengthened']['accepted'] else 'not accepted'}; caught {out['mutation_after']['caught']}/{out['mutation_after']['total']} (equivalent: {len(out['mutation_after']['equivalent'])})")
    else:
        out["mutation_after"] = dict(out["mutation_before"], equivalent=[])

    # 3. blind Solver, with the Critic fixing instruction gaps
    for attempt in range(2):
        s = solve(image, task["instruction"], steps=steps, log=log)
        r = check.run(image, task["test_path"], task["test_code"], s["patch"]) if s["patch"] else None
        ok = bool(r and r["oracle_ok"])
        passed = len(set(r["feature_ids"]) & set(r["passed_after"])) if r else 0
        total = len(task.get("feature_ids") or (r["feature_ids"] if r else [])) or 1
        out["solver"].append({"attempt": attempt + 1, "steps": s["steps"], "solved": ok, "feature_tests_passed": f"{passed}/{total}",
                              "regression_ok": bool(r and r["regression_ok"]), "patch": s["patch"], "trace": s["trace"]})
        log(f"    solver attempt {attempt + 1}: {'SOLVED' if ok else 'failed'} ({passed}/{total} new tests, {s['steps']} steps)")
        if ok or not s["patch"] and attempt:
            break
        cr = llm.ask("You review benchmark tasks for fairness.", f"""A capable engineer got only this instruction:
{task['instruction']}

Their change:
{s['patch'] or '(no change)'}

The hidden tests:
{task['test_code']}

Test output with their change:
{r['logs']['after'] if r else '(nothing to test)'}

Did they fail because of their own mistake (the instruction says what the tests check), or because the instruction leaves out or contradicts something the tests check? If it is a gap, return the full instruction with the missing requirements stated precisely (do not reveal the implementation or name the tests).""",
                     CRITIC_SCHEMA, thinking="medium", models=llm.AGENT_MODELS, role="critic")
        out["critic"].append({"verdict": cr["verdict"], "explanation": cr["explanation"]})
        log(f"    critic: {cr['verdict']}")
        if cr["verdict"] != "instruction_gap" or not cr["revised_instruction"].strip():
            break
        task["instruction"] = cr["revised_instruction"]

    # 4. Judge
    out["judge"] = llm.ask("You annotate benchmark tasks the way SWE-bench Verified annotators did.", f"""{RUBRIC}

instruction.md:
{task['instruction']}

Reference patch:
{task['patch']}

Tests:
{task['test_code']}""", JUDGE_SCHEMA, thinking="low", models=llm.AGENT_MODELS, role="judge")
    log(f"    judge: clarity {out['judge']['clarity']}, test fairness {out['judge']['test_fairness']}, effort {out['judge']['effort']}")
    return {"task": task, "review": out}


def quality(review: dict) -> dict:
    """The numbers that go into task.toml and the run report."""
    last = review["solver"][-1] if review["solver"] else {}
    m = review["mutation_after"]
    return {"blind_solve": "solved" if last.get("solved") else "failed", "blind_solve_attempts": len(review["solver"]),
            "instruction_revised_by_critic": any(c["verdict"] == "instruction_gap" for c in review["critic"]),
            "mutants_caught": f"{m['caught']}/{m['total']}", "mutants_caught_before_strengthening": f"{review['mutation_before']['caught']}/{review['mutation_before']['total']}",
            "clarity": review["judge"]["clarity"], "test_fairness": review["judge"]["test_fairness"], "effort": review["judge"]["effort"]}


# ---------------------------------------------------------------- static gates (no model)
def private_api(test_code: str, patch: str) -> list[str]:
    """Private names that the solution adds and the tests use. A test like that only accepts one
    implementation (OpenAI's 'tests may reject valid solutions', 61.1% of SWE-bench samples)."""
    added = set(re.findall(r"^\+\s*(?:def|class)\s+(_[A-Za-z]\w*)", patch, re.M)) | set(re.findall(r"^\+.*\bself\.(_[A-Za-z]\w*)\s*=", patch, re.M))
    return sorted(n for n in added if not n.startswith("__") and re.search(rf"\b{re.escape(n)}\b", test_code))


def leakage(instruction: str, patch: str, n: int = 8) -> list[str]:
    """Code from the reference patch that appears word for word in the instruction (SWE-Bench+ found
    the solution leaked in the issue text for 32.67% of solved SWE-bench tasks). Signature lines are
    allowed, since the Interface section states them on purpose."""
    words = re.findall(r"\w+|[^\w\s]", instruction)
    have = {" ".join(words[i:i + n]) for i in range(len(words) - n + 1)}
    leaks = []
    for line in patch.splitlines():
        body = line[1:].strip()
        if not line.startswith("+") or line.startswith("+++") or body.startswith(("def ", "class ", "#", '"', "'", "@")) or ":" in body[-1:] or re.match(r"^\w+\s*:\s*[^=]+(=[^,]+)?,?$", body):
            continue
        toks = re.findall(r"\w+|[^\w\s]", body)
        if any(" ".join(toks[i:i + n]) in have for i in range(len(toks) - n + 1)):
            leaks.append(body)
    return leaks
