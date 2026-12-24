#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# ends.sh PROGRAM HOSTED JOINED: what they say as they run out of stack, wherever standard error leads.
set -euo pipefail

program=$1 hosted=$2 joined=$3
expected=$(dirname "$0")/../ran_out.txt

# ends STATUS STACK PROGRAM ERRORS: runs it with a stack of this many KiB, and this descriptor or `-` as standard error.
ends() {
    local status=0
    (ulimit -s "$2"; exec 2>&"$4"; exec env --default-signal=PIPE "$3") || status=$?
    [[ $status == "$1" ]] || { echo "$3 exited with $status, not $1, for $2 KiB and standard error $4"; exit 1; }
}

# says STACK PROGRAM
says() {
    ends 133 "$1" "$2" 3 3> "$TEST_TMPDIR/errors"
    cmp "$expected" "$TEST_TMPDIR/errors"
}

says 8192 "$program"
says 8192 "$hosted"
says 8192 "$joined"
ends 133 8192 "$program" -
ends 133 8192 "$hosted" -

# So little stack is refused before `main`.
says 64 "$hosted"
ends 133 64 "$hosted" -

# A pipe whose reader has gone. A program ignores SIGPIPE, but not yet as it starts, and a library leaves that to its host.
exec 4> >(true)
wait $!
ends 133 8192 "$program" 4
ends 133 8192 "$hosted" 4
ends 141 64 "$hosted" 4
ends 141 8192 "$joined" 4
