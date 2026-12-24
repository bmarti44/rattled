#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# seeds.sh PROGRAM: a map walks its keys in another order in each run, unless the program fixes the seeds.
set -euo pipefail

for run in 1 2 3 4 5 6; do
  "$1" >> "$TEST_TMPDIR/random"
  "$1" fixed >> "$TEST_TMPDIR/fixed"
done
[ "$(sort -u "$TEST_TMPDIR/random" | wc -l)" -gt 1 ]
[ "$(sort -u "$TEST_TMPDIR/fixed" | wc -l)" = 1 ]
# Each line has the keys twice.
[ "$(head -1 "$TEST_TMPDIR/random" | tr ' ' '\n' | sort -n | uniq -c | grep -c ' 2 ')" = 100 ]
