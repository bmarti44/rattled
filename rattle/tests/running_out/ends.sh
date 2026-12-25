#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# ends.sh PROGRAM HOSTED JOINED LARGE..: what they say as they run out of stack, wherever standard error leads.
set -euo pipefail

program=$1 hosted=$2 joined=$3
tests=$(dirname "$0")/..

# ends STATUS STACK PROGRAM ERRORS [ARGUMENT]: runs it with a stack of this many KiB, and this descriptor or `-` as
# standard error.
ends() {
    local status=0
    (ulimit -s "$2"; exec 2>&"$4"; exec env --default-signal=PIPE "$3" "${@:5}") || status=$?
    [[ $status == "$1" ]] || { echo "$3 exited with $status, not $1, for $2 KiB and standard error $4"; exit 1; }
}

# says EXPECTED STACK PROGRAM [ARGUMENT]
says() {
    ends 133 "$2" "$3" 3 "${@:4}" 3> "$TEST_TMPDIR/errors"
    cmp "$tests/$1" "$TEST_TMPDIR/errors"
}

says stack_ran_out.txt 8192 "$program"
says stack_ran_out.txt 8192 "$hosted"
says stack_ran_out.txt 8192 "$joined"
says ran_out.txt 8192 "$joined" no-memory

# Where a large frame would end, there may be something else, and a frame of C's passes the limit unchecked. So these say
# that it was the stack, or the common line. Even for one program that can differ, since Linux moves the stack about.
for large in "${@:4}"; do
    ends 133 8192 "$large" 3 3> "$TEST_TMPDIR/errors"
    cmp "$tests/stack_ran_out.txt" "$TEST_TMPDIR/errors" || cmp "$tests/ran_out.txt" "$TEST_TMPDIR/errors"
done

ends 133 8192 "$program" -
ends 133 8192 "$hosted" -

# So little stack is refused before `main`, and before any stack has a limit.
says ran_out.txt 64 "$hosted"
ends 133 64 "$hosted" -

# A pipe whose reader has gone. A program ignores SIGPIPE, but not yet as it starts, and a library leaves that to its host.
exec 4> >(true)
wait $!
ends 133 8192 "$program" 4
ends 133 8192 "$hosted" 4
ends 141 64 "$hosted" 4
ends 141 8192 "$joined" 4
