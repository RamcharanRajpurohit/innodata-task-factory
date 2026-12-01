#!/bin/bash
# The reference implementation, applied as a patch to the repository.
set -e
cd /app
git apply --whitespace=nowarn /solution/solution.patch
