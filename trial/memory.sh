#!/bin/bash
# memory.sh TESTS RATTLE CORE WORK: how far the session's peak passes its limit in the cases that check it, for some sizes of
# the large edit, and the levels at which its memory stays on the way.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd) tests=$1 work=$4
export RATTLE=$2
mkdir -p "$work"
python3 -B "$here/trees.py" "$tests" "$3" "$work/tree" && python3 -B "$here/margins.py" "$work/tree" || exit
one() { # one NAME CASES [VARIABLE=VALUE..]
    local name=$1 cases=$2; shift 2
    mkdir -p "$work/$name"
    env CASES="$cases" "$@" bash "$work/tree/tests/unproved/kept_sessions.sh" "$work/$name/work" > "$work/$name/log" 2>&1
    grep '^edit of\|^  the check\|^in the case\|ended in' "$work/$name/log" || tail -5 "$work/$name/log"
}
echo '== with the levels'
for edit in ${TRACED-72 144}; do
    one "traced-$edit" 'check 1 any; margins' EDITS="$edit" TRACE=1
    cat "$work/traced-$edit"/trace-* 2> /dev/null
done
echo '== the first answer waits for a line'
for ((it = 1; it <= ${TURNS-10}; it++)); do one "waits-$it" 'check 1 any; margins' EDITS="${SIZES-72 72 72 96 128 144}"; done
echo '== idle'
for ((it = 1; it <= ${IDLE-3}; it++)); do one "idle-$it" 'idle_margins' EDITS="${IDLE_SIZES-72 144}"; done
