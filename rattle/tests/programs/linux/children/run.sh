#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# run.sh PROGRAM: becomes the program, which then has this shell's two children. The first ends with status 7
# once it can read a line from descriptor 3, and the second one sleeps.
set -euo pipefail

mkfifo "$TEST_TMPDIR/line"
exec 3<> "$TEST_TMPDIR/line"
(read -r <&3; exit 7) &
first=$!
sleep 60 &
exec "$1" $first $!
