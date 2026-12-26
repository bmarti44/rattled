#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# run.sh PROGRAM: becomes the program, which then has this shell's two children. The first ends with status 7
# once it can read a line from descriptor 3, and the second one sleeps. This happens twice, the second time with
# SIGCHLD blocked.
set -euo pipefail

become() {
  local line first
  line=$(mktemp -u "$TEST_TMPDIR/line.XXXXXX")
  mkfifo "$line"
  exec 3<> "$line"
  (read -r <&3; exit 7) &
  first=$!
  sleep 60 &
  exec "$@" $first $!
}

env --block-signal=CHLD grep -q '^SigBlk:.*[13579bdf][0-9a-f]\{4\}$' /proc/self/status

(become "$1")
(become env --block-signal=CHLD "$1")
