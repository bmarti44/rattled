#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# One instance of each original share on one runner. Do not use it to compare elapsed times.
set -euo pipefail
export LC_ALL=C CARGO_INCREMENTAL=0
root=$PWD out=$PWD/out work=${RUNNER_TEMP:?}/census
mkdir -p "$work" "$out"
cd antt
par=tools/par-tests/par_tests.py
if [[ $1 == read ]]; then
  cp "$work/pids" "$out/"
  python3 -B "$root/trial/census.py" read "$work" "$out"
  exit
fi
[[ $1 == run ]]
git restore --source=51d203163d8ddfee8e1acf7bab4550d4b9fff04a --worktree -- .
rustup toolchain install
export CARGO_TARGET_DIR=$work/target CARGO_BUILD_BUILD_DIR=$work/build
python3 -B "$root/trial/census.py" plant "$work" "$out"
python3 -B "$par" build "$work/list" --times "$out/build.tsv" -- --locked --workspace
bad=0
for part in 1 2 3; do
  export ANTT_CACHE_DIR=$work/cache-$part
  python3 -B "$par" run "$work/list" --times "$out/$part.tsv" --ignored tools/par-tests/landing-skip-tests.txt \
      --share "$part/3" --account "$out/$part.account" || bad=1
done
python3 -B "$par" account "$out"/*.account
exit "$bad"
