#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# descriptors.sh STANDALONE.. -- HOSTED..: starts each program with some of its standard descriptors closed. The file
# that it opens must not take their place.
set -euo pipefail

cd "$TEST_TMPDIR"

fail() { echo "$1"; tail -n 5 file output errors; exit 1; }

# ends STATUS PROGRAM CLOSED [FILES]: runs it with these descriptors closed, and room for so many more files.
ends() {
    local status=0
    echo mine > file
    echo input > input
    # The braces hide what the shell itself says of a panic's signal.
    { (
        exec < input > output 2> errors
        for descriptor in $3; do
            case $descriptor in 0) exec 0<&- ;; 1) exec 1>&- ;; 2) exec 2>&- ;; esac
        done
        if [[ -n ${4:-} ]]; then ulimit -n "$4"; fi
        exec "$2" file
    ) || status=$?; } 2> /dev/null
    [[ $status == "$1" ]] || fail "$2 without '$3' exited with $status, not $1"
}

# is FILE TEXT
is() { [[ $(< "$1") == "$2" ]] || fail "$program without '$closed': $1 isn't '$2'"; }

programs=() standalone=0
for word in "$@"; do
    if [[ $word == -- ]]; then standalone=${#programs[@]}; else programs+=("$OLDPWD/$word"); fi
done

for program in "${programs[@]}"; do
    for closed in "" 0 1 2 "0 1" "0 2" "1 2" "0 1 2"; do
        ends 132 "$program" "$closed"
        is file $'mine\nkept'
        if [[ $closed == *0* ]]; then count=0; else count=6; fi
        if [[ $closed == *1* ]]; then is output ""; else is output "read $count"; fi
        if [[ $closed == *2* ]]; then is errors ""; else grep -q "the end" errors || fail "no panic's message"; fi
    done
done

# With no room for a descriptor, /dev/null can't be opened. A shared libc couldn't be either, and macOS's loader gives up
# before the program starts.
[[ $(uname) != Darwin ]] || exit 0
for program in "${programs[@]:0:standalone}"; do
    closed=1
    ends 127 "$program" "$closed" 0
    is errors "this program can't open /dev/null in place of a closed standard descriptor"
    is file mine
done
