#!/bin/bash
# The verifier: the new feature tests and the repository's existing suite, then the reward.
mkdir -p /logs/verifier
cd /app
cp /tests/test_feature_prompt_max_attempts.py tests/test_feature_prompt_max_attempts.py
python -m pytest -p no:cacheprovider -q --junitxml=/logs/verifier/feature.xml tests/test_feature_prompt_max_attempts.py > /logs/verifier/feature.log 2>&1
python -m pytest -p no:cacheprovider -q --junitxml=/logs/verifier/regression.xml tests --ignore=tests/test_feature_prompt_max_attempts.py > /logs/verifier/regression.log 2>&1
python /tests/reward.py
