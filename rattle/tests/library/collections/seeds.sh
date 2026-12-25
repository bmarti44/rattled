#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# seeds.sh PROGRAM: a map and a set each walk their keys in another order in each run, unless the program fixes
# the seeds.
set -euo pipefail

for run in 1 2 3 4 5 6; do
  "$1" >> "$TEST_TMPDIR/random"
  "$1" fixed >> "$TEST_TMPDIR/fixed"
done
# The odd lines are the map's, and the even ones the set's.
for line in 1 2; do
  [ "$(sed -n "$line~2p" "$TEST_TMPDIR/random" | sort -u | wc -l)" -gt 1 ]
  [ "$(sed -n "$line~2p" "$TEST_TMPDIR/fixed" | sort -u | wc -l)" = 1 ]
  # It has each key once.
  [ "$(sed -n "${line}p" "$TEST_TMPDIR/random" | grep -o '[0-9]*' | sort | uniq -u | wc -l)" = 100 ]
done
