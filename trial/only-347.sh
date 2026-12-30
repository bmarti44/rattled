#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -eu -o pipefail
mkdir measurements
lscpu | grep -E 'Model name|^CPU\(s\):'
df -h .
sudo sysctl --quiet --write kernel.core_pattern=core
tools/ci/measure.py "part-$PART" python3 -B trial/only-347.py test "$PART"
cp "profile-$PART.gz" "proofs-$PART.json.gz" "part-$PART.json" "results-$PART-of-17.json" measurements/
python3 -B trial/only-347.py compare "$PART"
df -h .
