#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# A trial: what sandboxes in memory save in processor time, on one machine, with the same steps each time.
set -euo pipefail
cd "$(dirname "$0")/../../rattle"
targets=(//tests/language/... //compiler/backend/abi/... //library/std/tests/collections/...)
antt=()
[ ! -f build/antt ] || antt=(--//bazel:antt=//:build/antt)
build() { bazelisk test --noshow_progress --test_output=errors "${antt[@]}" "$@" "${targets[@]}" > log 2>&1 || grep -aE "^(ERROR|error)|FAILED TO BUILD|NO STATUS" log | cut -c1-400 | head -12; grep -a "^Executed" log; }
cpu() { awk '/^cpu /{print $2+$3, $4, $6}' /proc/stat; } # user, system, waiting for the disk, in hundredths of a second
bazelisk fetch "${targets[@]}" > /dev/null 2>&1 || true
round() {
  local name=$1
  shift
  bazelisk clean > /dev/null 2>&1
  bazelisk shutdown
  sync
  local before after start=$SECONDS
  before=$(cpu)
  build --profile="$PWD/../sandbox-$name.gz" "$@"
  after=$(cpu)
  echo "ROUND $name: $((SECONDS - start)) s, $(paste -d ' ' <(echo "$before") <(echo "$after") | awk '{printf "user %d s, system %d s, disk %d s", ($4-$1)/100, ($5-$2)/100, ($6-$3)/100}')"
}
df -h /dev/shm
sudo mount -o remount,size=20G /dev/shm
round default-1
round memory-1 --sandbox_base=/dev/shm
round stashes-1 --experimental_inmemory_sandbox_stashes
round both-1 --sandbox_base=/dev/shm --experimental_inmemory_sandbox_stashes
round default-2
round memory-2 --sandbox_base=/dev/shm
# How much of a seed's time is the load of its program?
bazelisk build --noshow_progress "${antt[@]}" //tests/library/locks/... > log 2>&1 || tail -20 log
cd bazel-bin/tests/library/locks
mkdir -p /tmp/seeds
for test in *_interpreter_test; do
  [ -x "$test" ] && [ -d "$test.runfiles" ] || continue
  cd "$test.runfiles/_main"
  for seed in 0 1 2; do
    echo "SEED $test $seed $( { TIMEFORMAT='%U user %S system %R clock'; time TEST_TMPDIR=/tmp/seeds "./tests/library/locks/$test" $seed > /tmp/seeds/said 2>&1; } 2>&1 ) $(tr '\n' ' ' < /tmp/seeds/outcome$seed | cut -c1-120)"
  done
  cd - > /dev/null
done
