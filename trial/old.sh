#!/bin/bash
# The build from the seed as it is, with a line for each of the compiler's processes.
set -euo pipefail
top=$PWD
echo "fa05c823f8fc06f4b84e2ccec85deaad887f106b1888ab3a33191a9860458e31 7853089f550fca0121d75e9e7a58a58c39535666 none" >> src/rattle/bootstrap/seed
python3 -I src/trial/sample.py out/old.samples &
sampler=$!
trap 'kill $sampler' EXIT
export SEED_URL=file://$top/seed/seed.zst RUN_UNDER=$top/bin/trace TRACE=$top/out/old.trace
src/tools/ci/measure.py old src/rattle/bootstrap.sh --seed 2>&1 | python3 -I src/trial/stamp.py out/old.log
(cd src/rattle/build && find . -type f -printf '%s %p\n' > "$top/out/old.sizes")
