#!/bin/bash
# The verifier: the new feature tests and the repository's existing suite, then the reward.
# Anything the agent did to the existing tests or the pytest setup is undone first, so a task
# cannot be passed by deleting, skipping or rewriting tests.
mkdir -p /logs/verifier
cd /app
git checkout -q {base_commit} -- tests pyproject.toml
git clean -fdq tests
find . -name conftest.py -not -path "./tests/*" -not -path "./.git/*" -delete
rm -f pytest.ini tox.ini setup.cfg
cp /tests/{test_name} {test_path}
python -m pytest -p no:cacheprovider -q -rA {test_path} > /logs/verifier/feature.log 2>&1
python -m pytest -p no:cacheprovider -q -rA tests --ignore={test_path} > /logs/verifier/regression.log 2>&1
python /tests/reward.py
