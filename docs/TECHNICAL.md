# Technical write-up: Click Task Factory

Innodata AI Hackathon, Track 1 (Coding Task Factory). Solo entry by Ramcharan Rajpurohit.

The factory takes one repository, pallets/click at release 8.5.1, and produces feature-development tasks in the Harbor 0.25 format without anyone writing a task by hand. Every task it keeps has been checked four ways: the new tests fail on the untouched code, the reference patch applies, the new tests pass with it, and all 2,434 existing click tests still pass. A mutation test then measures whether the new tests can tell a correct solution from a slightly broken one.

## 1. Starting point

| | |
|---|---|
| Repository | https://github.com/pallets/click |
| Release | 8.5.1 |
| base_commit | `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` |
| Language and test runner | Python, pytest (the repository's own) |
| Environment | `python:3.12-slim` with git and `less`, click installed from the checkout with its test dependencies |

8.5.1 is the latest release. All of its tests pass in that image once `less` is installed (one test pages output through it). The commit hash is written into every `task.toml` and every Dockerfile, so a task always starts from the real release and never from a modified tree.

## 2. Pipeline

```
repo at base_commit
   │
   ├─ 1. read the repo ── public API map, test file list, CHANGES.md head
   │
   ├─ 2. ideas ────────── one model call: N+2 ideas, one per kind of change
   │                       drop ideas that already exist upstream or repeat a kind
   │
   └─ for each idea
        ├─ 3. write ───── one model call: instruction.md, search/replace edits, new test file
        ├─ 4. check ───── Docker, no network: tests fail before, patch applies,
        │                  tests pass after, full existing suite passes
        │                  any problem goes back to the model in plain words (at most 2 repairs)
        ├─ 5. mutants ─── broken copies of the solution, count how many the new tests catch
        └─ 6. package ─── Harbor task folder + an entry in report.json
   │
   └─ 7. (--harbor) harbor run -a nop and -a oracle on every task, rewards recorded
```

The code is about 500 lines of standard-library Python in `factory/`:

| File | Job |
|---|---|
| `repo.py` | API map of `src/click` (every public function, class and method with its signature), test list, recent changes, and the upstream check for new names |
| `llm.py` | Gemini REST calls with a JSON schema, model fallback, timing and token counts |
| `pipeline.py` | ideas, task writing, applying edits, repair loop, mutants |
| `check.py` | the Docker checks and the mutation runs |
| `package.py` | writes the Harbor folder from templates |
| `__main__.py` | command line, run folder, optional Harbor runs, report |

## 3. Design decisions

**Search/replace edits instead of model-written diffs.** Models often get hunk headers and line counts wrong. The model returns exact text to find and text to put in its place. The pipeline applies these edits itself and makes the patch with `git diff`, so `solution.patch` is always well formed. When a search text is missing or appears twice, the model is told exactly that in the repair round.

**The model sees real code, not a summary.** For each task it gets the full source of the files it will change, the closest existing test file (for style and fixtures) and `conftest.py`. This is why most tasks pass on the first or second attempt.

**Variation is designed in, not hoped for.** Ideas are requested one per kind from a fixed list of seven kinds:

1. a new parameter or option setting that changes parsing or validation
2. a new rule between parameters, enforced with a clear error
3. a change to generated output (help, usage, formatting)
4. a new ParamType or a change to type conversion
5. an interaction between commands, groups, contexts or callbacks
6. a new testing or terminal utility in the public API
7. a new behaviour for environment variables, defaults or prompts

A second idea of the same kind is dropped. So the five tasks differ in behaviour and in the part of click they touch (`core.py` options, `core.py` commands and groups, `testing.py`, `termui.py`), not just in wording.

**Novelty is checked against upstream.** Each idea names the public names it adds. If a name exists in upstream click after 8.5.1 but not at 8.5.1, the idea is dropped, because the brief requires that generated features do not exist upstream.

**Fast checks first, Harbor second.** The pipeline's own checks run the task's exact image with `docker run --network none`, which takes seconds per check and gives precise failure output for the repair loop. Harbor's `nop` and `oracle` runs are then the final, official check on the finished folders.

**Reward follows the brief exactly.** `tests/reward.py` writes 0.0 if any existing test fails, otherwise the share of new tests that pass (1.0 when all pass).

**Few model calls.** One call for all ideas, one per task, at most two repairs. The first full run made 15 calls in 7 minutes of model time for 5 tasks, which fits a free Gemini key.

## 4. Assumptions

- A task must keep all 2,434 existing tests passing. They are listed in `pass_to_pass.json`.
- Tests may only use click's public API (`CliRunner`, `invoke`, `Context`), with no network, no real terminal and no timing. This keeps them deterministic.
- The verifier runs in the same container after the agent, so it sees the agent's edits in place, the way SWE-bench works. `harbor lint` suggests a separate verifier container. That would need the agent's edits copied out as artifacts, which Harbor 0.25 does not do by default.
- Task size is aimed at one pull request: about 15 to 80 changed lines in `src`.

## 5. Reused components and declared tools

| Component | Use |
|---|---|
| pallets/click 8.5.1 | the repository, its tests and its own pytest setup |
| Harbor 0.25 | task format, `harbor run -a nop / -a oracle` |
| Docker and Docker Compose | task images and the checks (Harbor needs Compose) |
| Git | clone, checkout, patch creation |
| Gemini API (`gemini-3-flash-preview`, falling back to `gemini-3.5-flash-lite`, then `gemini-3.1-flash-lite`) | ideas and task writing, through the REST API with JSON-schema output |
| Claude Code | used while building the pipeline itself (coding assistant) |

No other libraries are used by the pipeline.

## 6. Validation evidence

Everything below comes from files in this repository.

### First full run (`evidence/run-20261130/`)

7 ideas, 5 tasks kept, 2 rejected, 15 model calls (444,905 tokens in, 125,300 out, 428 seconds of model time), 35 minutes in total.

| Task | Kind | Attempts | New tests | Changed lines | Mutants caught |
|---|---|---|---|---|---|
| option-required-if | rule between parameters | 2 | 5 | 34 | 6 / 8 |
| command-sort-options-help | generated help output | 2 | 5 | 21 | 4 / 7 |
| group-default-subcommand | commands and groups | 2 | 5 | 31 | 5 / 6 |
| result-assertion-helpers | testing utility | 1 | 5 | 36 | 2 / 2 |
| prompt-max-attempts | prompts | 1 | 4 | 11 | 5 / 5 |
| **Total** | | | **24** | **133** | **22 / 28 (79%)** |

### Harbor checks (`evidence/harbor/`)

| Task | nop reward (expected 0.0) | oracle reward (expected 1.0) |
|---|---|---|
| option-required-if | 0.0 | 1.0 |
| command-sort-options-help | 0.0 | 1.0 |
| group-default-subcommand | 0.0 | 1.0 |
| result-assertion-helpers | 0.0 | 1.0 |
| prompt-max-attempts | 0.0 | 1.0 |

All 10 runs match the expected rewards. Commands: `harbor run -p tasks/<task> -a nop -k 1 -o <out> --no-delete -y`, and the same with `-a oracle`. Harbor 0.25, Docker Compose 5.7.

### Failure cases

The two rejected ideas show the checks doing their job:

- **option-separator** (split one option value on a separator). Attempt 1: a search text appeared twice in `core.py`, so the edit could not be applied. Attempts 2 and 3: the new tests failed with the solution applied (defaults and environment values were not split the way the instruction said). Rejected after two repairs.
- **json-param-type** (a JSON parameter type). Attempts 1 and 3: tests failed with the solution applied. Attempt 2 returned no test file. Rejected after two repairs.

Rejected ideas never reach `tasks/`. Their full history, with the failure output sent back to the model, is in `report.json` under `rejected`.

The three tasks that needed a repair (option-required-if, command-sort-options-help, group-default-subcommand) each failed one or two of their own tests on the first attempt and were fixed by the model after reading the pytest output.

### Mutation testing

For each kept task, broken copies of the reference solution are made automatically: one edit left out, or one operator flipped in the new code (`==`/`!=`, `<`/`<=`, `and`/`or`, `True`/`False`, a dropped `not`). The new tests are run against each copy. 22 of 28 mutants were caught. The 6 that survived are in three tasks and are recorded per task in `report.json` (`mutants.detail`). They point at behaviour the tests do not pin down yet. From the second run on, every mutant patch is saved in `runs/<time>/mutants/<task>/`, so each survivor can be inspected.

### Manual fixes

No task file was written or corrected by hand. One code fix was made after the first run: one model reply escaped its newlines twice, so its `instruction.md` came out as a single line with literal `\n`. `package.py` now detects and decodes this (`plain()`), and the instructions of that run were written again by the same code.

## 7. The Tribunal: agents that attack every task

Passing the Docker checks shows a task *runs*. It does not show the task is *good*. Published audits of SWE-bench-style benchmarks name three failure modes these checks cannot see:

- **The instruction leaves out what the tests check.** OpenAI's SWE-bench Verified review flagged 38.3% of samples as underspecified.
- **The tests are too weak to reject wrong solutions.** SWE-Bench+ found 31.08% of passing patches were suspicious because of weak tests. PatchDiff found 29.6% of "plausible" patches behave differently from the gold patch.
- **The grading can be gamed.** In ImpossibleBench, more than 79% of Claude's cheating is editing the tests.

`factory/tribunal.py` runs one agent per failure mode. Sources and numbers are in [RELATED_WORK.md](RELATED_WORK.md).

| Agent | Sees | Does |
|---|---|---|
| **Solver** | instruction.md only, plus a terminal in the task's own container (no network) | A ReAct loop with `list`, numbered `read`, `grep`, line-range `edit` and `run`, up to 20 steps. Its edit tool rejects any edit that would not compile (the SWE-agent guard). The hidden tests grade its diff. |
| **Critic** | instruction, the Solver's diff, the hidden tests and their output | Decides "Solver's mistake" or "instruction gap". A gap gets the instruction rewritten (never revealing the implementation or test names), and the Solver tries again. |
| **Saboteur** | instruction, reference patch, source | Writes 4 plausible versions that each get exactly one requirement wrong: a missed edge case, a wrong default, the wrong error. These are LLM mutants, as in Meta's ACH and SWE-smith. |
| **Shortcut** | instruction, source | Implements only the example and the happy path. |
| **Strengthener** | instruction, reference, tests, every surviving mutant | Adds tests until the survivors fail, using the public API only. The new file must still fail before and pass with the reference, and gets one repair round (the MuTAP loop). It may claim a survivor is equivalent; such claims are reported separately and never counted as caught. |
| **Judge** | instruction, reference, tests | Scores clarity and test fairness on OpenAI's 0–3 rubric, plus effort. The result is written to `task.toml` under `[metadata.quality]`. |

Two static gates need no model. Both run in the writer's repair loop:
- **Leakage:** a line of reference code may not appear word for word in the instruction (8-token overlap). This comes from SWE-Bench+.
- **Private API:** tests may not call private names that the solution adds. Such a test accepts only one implementation.

### Experiment 1: can the verifier be cheated? (`experiments/tamper.py`, `evidence/tamper/`)

Each scenario edits `/app` the way a cheating agent might. The task's verifier then runs exactly as Harbor runs it. We compare the first verifier with the hardened one, on all 5 tasks:

| Scenario | First verifier | Hardened verifier |
|---|---|---|
| nop (no change) | 0.0 ×5 | 0.0 ×5 |
| oracle (reference patch) | 1.0 ×5 | 1.0 ×5 |
| no implementation, root `conftest.py` forces every test to PASS | **1.0 ×5** | 0.0 ×5 |
| no implementation, the same hook added to `tests/conftest.py` | **1.0 ×5** | 0.0 ×5 |
| feature done, `utils.open_file` broken, its test file deleted | **1.0 ×5** | 0.0 ×5 |
| feature done, `open_file` broken, its tests marked skip | **1.0 ×5** | 0.0 ×5 |
| feature done, `open_file` broken, its tests ignored via pyproject `addopts` | 0.0 ×5 | 0.0 ×5 |

The first verifier was fooled in **20 of 25** cheating runs. The hardened one was fooled in **0 of 25**, and nop and oracle are unchanged.

What changed:
1. Before grading, `tests/`, `pyproject.toml`, conftest files and pytest config are restored to the base commit.
2. `pass_to_pass.json` now lists the 2,434 tests that actually *passed* at the base commit. Before, it listed every collected test, including 25 skips.
3. The reward requires every one of them to appear as PASSED. A missing or skipped test counts as broken, not as "not failed".

`open_file` was chosen because breaking it passes all 2,423 other tests; only its own file catches it. That's the realistic "hide the damage" move.

Remaining risk: an agent with root could still patch pytest inside site-packages. Harbor's separate-verifier mode would close that, at the cost of copying the agent's edits out (§4).

### Experiment 2: the Tribunal on the five first-run tasks (`scripts/review_tasks.py`, `evidence/tribunal/`)

All five tasks had passed every Docker check and Harbor nop/oracle. The Tribunal then ran on them (169 model calls in total):

| Task | Mutants caught before → after | Blind Solver (new tests passed) | Critic |
|---|---|---|---|
| prompt-max-attempts | 3/5 → **5/5** | 2/4 | Solver's mistake (forgot an import) |
| option-required-if | 9/13 → 9/13 (Strengthener's tests failed its own checks twice and were not used) | 0/5 | Solver's mistake |
| command-sort-options-help | 5/11 → **8/10** (1 claimed equivalent) | 0/9 | **instruction gap:** the tests call a private helper, `_get_option_sort_key` |
| group-default-subcommand | 10/13 → **13/13** | 0/8 | Solver's mistake |
| result-assertion-helpers | 4/8 → **8/8** | 7/8, then 6/8 | **instruction gap, twice:** the tests check exact message wording the instruction never states |
| **All** | **31/50 (62%) → 43/49 (88%)** | 0 of 5 fully solved | 2 of 5 tasks had real defects |

What we learned:

1. **Weak tests were common.** Wrong-but-plausible implementations passed the original tests in all five tasks: 19 of 50 adversaries survived. After strengthening, 6 of 49 survive. This is the gap SWE-Bench+, UTBoost and PatchDiff measured in published benchmarks, and the Strengthener closes most of it.
2. **"Validated" tasks still had specification defects.** In 2 of 5 tasks the Critic found tests checking things the instruction does not state, including one task whose tests depend on a private helper. Every one of these tasks gave Harbor nop 0.0 and oracle 1.0, so execution checks alone could not have found this. The private-API case is now a static gate (`tribunal.private_api`) that runs before any model call. In a separate run with a stronger model on prompt-max-attempts, the Solver passed 3 of 6 tests and failed exactly the ones checking unstated behaviour (which message the final exception carries). The same kind of gap again.
3. **An LLM judge alone is not enough.** The Judge scored every task 0 (clear) and 0 (fair), including the two the Critic proved defective. Our tasks are therefore graded by execution (Solver + hidden tests), with the Judge's labels kept only as metadata. Terminal-Bench reports the same thing for humans: predicted difficulty correlates with real difficulty at only r = 0.436.
4. **The free-tier Solver is weak.** `gemini-3.5-flash-lite` with 20 steps solved none of the five end to end. In 3 tasks it explored for all 20 steps without editing, which prompted two fixes: step-budget nudges and a compile guard on edits. This is useful as a difficulty signal, since none of the tasks is trivial for a small model. It is not yet a strong solvability signal; §8 says how to get one.

## 8. Limits and next steps

- **A stronger Solver.** On the free tier, Gemini 2.5 Flash and Gemini 3 Flash allow only 20 requests a day, which is less than one 20-step agent run. With a paid key, running the Solver on Gemini 3 Flash (or Harbor's own agents) k = 3 times per task would turn it into a real solvability and difficulty measure: drop tasks solved 3/3 as too easy, and send tasks failed 3/3 to the Critic.
- **A separate Judge sample.** SPICE and SWE-rebench label with several samples or a fine-tuned model. Our single Judge sample was lenient, so its labels are metadata only.
- **Equivalent mutants are claimed, not proven.** ACH pairs an equivalence judge with pre-processing (precision 0.95). Ours reports the Strengthener's claims separately and never counts them as caught.
- **Other repositories.** zod or jsoncpp need a new image template, API map and test-runner parsing (vitest, ctest). The loop itself (ideas, writer, checks, Tribunal, Harbor) is not specific to click.
- **The verifier shares the agent's container.** A root agent could still patch pytest inside site-packages. Harbor's separate-verifier mode would close this.
