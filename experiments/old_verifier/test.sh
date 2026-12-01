#!/bin/bash
# The verifier: the new feature tests and the repository's existing suite, then the reward.
mkdir -p /logs/verifier
cd /app
cp /tests/{test_name} {test_path}
python -m pytest -p no:cacheprovider -q --junitxml=/logs/verifier/feature.xml {test_path} > /logs/verifier/feature.log 2>&1
python -m pytest -p no:cacheprovider -q --junitxml=/logs/verifier/regression.xml tests --ignore={test_path} > /logs/verifier/regression.log 2>&1
python /tests/reward.py
