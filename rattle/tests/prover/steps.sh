# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: a step says that its crate has a proof.

# What the scripts here share. Each sources it, with a scratch folder and each library's name and folder as arguments.
set -euo pipefail

work=$1
shift
libraries=()
while (($#)); do
  libraries+=(--logic "$1=$2")
  shift 2
done
logic=(--logic-hashes "$LOGIC_HASHES" "${libraries[@]}")
mkdir -p "$work"

# step STEP CRATE ARGUMENT..., where $library names the crates that count as the library's.
step() {
  "$RATTLE" "$1" --crate-name "$2" --proved --library-crates "$library" --threads 8 --output "$work/$2.$1" "${@:3}"
}

# fails COMMAND...: it has to exit with 1, and not for a fault of the compiler's. Its errors go to $work/errors.
fails() {
  local status=0
  "$@" 2> "$work/errors" || status=$?
  [ $status = 1 ] && ! grep -q "compiler bug." "$work/errors"
}

# Bazel runs a test with a `shard_count` as so many parts side by side. In each part all cases ask `is_mine` in the same
# order, and each is some part's. $mine keeps the last answer.
cases=0
is_mine() {
  cases=$((cases + 1)) mine=false
  ! ((cases % ${TEST_TOTAL_SHARDS:-1} == ${TEST_SHARD_INDEX:-0})) || mine=true
  $mine
}

# all_cases NUMBER: each part ends with this, so it is red if a case is lost. Bazel refuses a part that never comes here.
all_cases() {
  [ $cases = "$1" ] || { echo "this part has met $cases cases and not $1; correct the number if you add or remove one"; exit 1; }
  [ -z "${TEST_SHARD_STATUS_FILE:-}" ] || touch "$TEST_SHARD_STATUS_FILE"
}
