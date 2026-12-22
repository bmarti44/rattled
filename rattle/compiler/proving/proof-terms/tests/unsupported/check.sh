#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: a case's exit status counts too.

# check.sh README SCRIPT...: each limit that the README lists has a case, and that still fails.
#
# A case starts with two comments. "Limit:" has the first sentence of its line in the README, and
# "Error:" has words from its error. Any other error fails the test. A third, "Wrong:", says why a
# program must never prove.
set -eu
readme=$1
shift

scripts=()
for script in "$@"; do
  state=$TEST_TMPDIR/$(basename "$script")
  RATTLE_DEV_STATE=$state "./$script" > "$state.log" 2>&1 &
  scripts[$!]=$script
done
# The compiler refuses each crate with status 1. Any other means that something else went wrong.
for pid in "${!scripts[@]}"; do
  status=0
  wait "$pid" || status=$?
  if [ $status != 1 ]; then
    cat "$TEST_TMPDIR/$(basename "${scripts[$pid]}").log"
    echo "${scripts[$pid]} ended with status $status, and should with 1"
    failed=1
  fi
done

here=$(dirname "$readme")/tests/unsupported
awk -f "$here/compare.awk" "$readme" "$here"/*/src/*.rt "$TEST_TMPDIR"/*.log || failed=1
exit ${failed:-0}
