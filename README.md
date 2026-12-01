# Click Task Factory

A pipeline that reads the [pallets/click](https://github.com/pallets/click) repository at a fixed release and produces realistic **feature-development tasks** in the [Harbor](https://www.harborframework.com/) 0.25 format. Each task is checked before it is kept: its new tests must fail on the untouched repository and pass with the reference solution, and the repository's own 2,434 tests must still pass.

Built for the Innodata AI Hackathon, Track 1 (Coding Task Factory).

## Run it

You need Docker (with `docker compose` for the Harbor checks), Git, Python 3.10 or newer and a Gemini API key.

```bash
git clone https://github.com/pallets/click.git repos/click
python3 -m venv .venv && .venv/bin/pip install "harbor==0.25.*"
export GEMINI_API_KEY=...            # free key from https://aistudio.google.com/apikey
.venv/bin/python -m factory --n 5 --harbor
```

The tasks are written to `tasks/`, and everything the run did is in `runs/<time>/`: `factory.log`, `ideas.json` and `report.json`.

| Option | Default | |
|---|---|---|
| `--n` | 5 | how many tasks to produce |
| `--commit` | `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` | the starting commit (click 8.5.1); its tests must pass |
| `--out` | `tasks` | where the task folders go |
| `--harbor` | off | also run `harbor run -a nop` and `-a oracle` on every task and record the rewards |
| `FACTORY_MODELS` | `gemini-3-flash-preview,gemini-3.5-flash-lite,gemini-3.1-flash-lite` | models tried in order |

To check one task by hand:

```bash
.venv/bin/harbor run -p tasks/<task> -a nop    -k 1 -o out/nop    --no-delete -y   # reward 0.0
.venv/bin/harbor run -p tasks/<task> -a oracle -k 1 -o out/oracle --no-delete -y   # reward 1.0
```

## Results

| | |
|---|---|
| Starting commit | click 8.5.1, `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, 2,434 existing tests pass |
| Tasks in `tasks/` (first full run) | 5 kept from 7 ideas, 24 new tests, mutants caught 22 / 28 |
| Harbor checks | 10 / 10 as expected: `nop` 0.0 and `oracle` 1.0 on all 5 tasks |
| Model use | 15 calls for the whole run, on a free Gemini key |

Full details, the design decisions, assumptions, models, variation strategy and every failure case are in **[docs/TECHNICAL.md](docs/TECHNICAL.md)**.

## Evidence

```
evidence/
  run-20261130/        first full run: factory.log, ideas.json, report.json (every attempt, problem and model call)
  harbor/              harbor run -a nop and -a oracle logs for every task in tasks/
  RUN2/                 second full run, recorded for the demo video (with mutant patches and Harbor results)
```

`python3 scripts/summary.py evidence/run-20261130/report.json` prints a run as a table.

Demo video: VIDEO_LINK

## What a task contains

```
tasks/<slug>/
  instruction.md            the only thing the coding agent sees
  task.toml                 repository, base_commit (40 characters), licence, difficulty
  environment/Dockerfile    click cloned and checked out at base_commit, installed with pytest
  solution/solution.patch   the reference implementation
  solution/solve.sh         applies the patch (used by the oracle agent)
  tests/test_feature_*.py   the new feature tests
  tests/fail_to_pass.json   the new tests: fail before the change, pass after it
  tests/pass_to_pass.json   the repository's existing tests, which must keep passing
  tests/test.sh             runs both sets and writes /logs/verifier/reward.txt
  tests/reward.py           0.0 if any existing test fails, otherwise the share of new tests that pass
```

## How it works

1. **Read the repository.** The public API of `src/click` (every public function, class and method with its signature), the list of test files and the start of `CHANGES.md`, so the model knows what already exists.
2. **Propose features (one model call).** N+2 feature ideas, each of a different kind (parsing options, parameter rules, help output, types, command and context interaction, utilities, defaults and prompts), each naming the files it touches and the new names it adds. An idea whose new names were added upstream after the starting commit is dropped, and so is a second idea of the same kind.
3. **Write the task (one call per task).** The model gets the full source of the files it will change, the closest existing test file for style and `conftest.py`. It returns the instruction, the solution as search/replace edits and a new test file. The pipeline applies the edits itself and produces the patch with `git diff`, so a patch is never malformed.
4. **Check in Docker and repair.** In the task's own image, with no network: the new tests are run on the untouched code (all must fail), the patch is applied (it must apply cleanly), the new tests are run again (all must pass) and the full existing suite is run (it must pass). Any problem is described in plain words and sent back to the model with its previous attempt, at most twice.
5. **Mutation testing.** Broken versions of the solution are made automatically (one edit left out, or one operator flipped in the new code: `==`/`!=`, `<`/`<=`, `and`/`or`, `True`/`False`, a dropped `not`) and the new tests are run against each. The share that the tests catch is recorded per task.
6. **Package and record.** The task folder is written and its result goes into `report.json`: attempts, problems found, number of tests, lines changed, mutants caught, and every model call with its time and tokens.

## Choices and assumptions

- **click 8.5.1** is the starting commit: the latest release, and all of its tests pass in `python:3.12-slim` once `less` is installed (one test uses the pager).
- **Shared verifier.** The tests run in the same container after the agent, so they see its edits in place, the way SWE-bench works. `harbor lint` suggests a separate verifier container; that would need the agent's edits copied out as artifacts.
- **Search/replace edits, not diffs from the model.** Models often write diffs with wrong line counts. Exact-text edits either apply or fail with a clear message that goes into the repair round.
- **No network in the checks.** The tests are run with `--network none`, so no task can depend on the internet.
- **Few model calls.** One call for all ideas, one per task, at most two repairs: about 6 to 15 calls for 5 tasks, which fits a free Gemini key.

## Tools and models

Gemini (`gemini-3-flash-preview`, falling back to `gemini-3.5-flash-lite` and `gemini-3.1-flash-lite`) through the REST API; Harbor 0.25 for the task format and the nop/oracle checks; Docker; Git. The pipeline itself uses only the Python standard library.
