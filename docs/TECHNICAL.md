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

## 7. Limits and next steps

- 6 of 28 mutants survive. A next step is an extra model call that sees the surviving mutant and adds a test that kills it, repeated until the tests catch every mutant or a limit is hit.
- The pipeline targets click. Moving to zod or jsoncpp means a new image template, a new API map and the right test runner (vitest, ctest). The rest of the loop is not specific to click.
- Two of seven ideas failed. More attempts per idea, or a stronger model for the repair round, would raise the yield at the cost of more calls.
