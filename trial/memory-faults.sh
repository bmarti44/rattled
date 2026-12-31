#!/bin/bash
# memory-faults.sh TESTS RATTLE CORE WORK: the two cases that check a session's memory, with a compiler that has the faults of
# triggers.patch. Without one both have to be green. With `unread` the session says that it has reached its limit though it
# has read only the start of the large edit. With `holds` it says so too, and keeps its memory. Both have to be red for that.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd) tests=$1 work=$4 wrong=0
export RATTLE=$2
mkdir -p "$work"
python3 -B "$here/trees.py" "$tests" "$3" "$work/tree" || exit
# Say also how far the peak went past the limit where all is well.
python3 - "$work/tree/tests/unproved/kept_sessions.sh" << 'END' || exit
import sys
path, old = sys.argv[1], "total - files < cap) exit 0"
text = open(path).read()
assert text.count(old) == 1
said = '{ print "MARGIN", int((peak - limit) / 1048576), "MiB, peak", peak, "limit", limit, "held", held > "/dev/stderr"; exit 0 }'
open(path, "w").write(text.replace(old, old.replace("exit 0", said)))
END
[[ $(uname) == Linux ]] || python3 -B "$here/margins.py" "$work/tree" || exit
for plant in '' unread holds; do
    for cases in 'check 1 any; meanwhile' idle_limit; do
        name=${plant:-none}-${cases##* }
        mkdir -p "$work/$name"
        env CASES="$cases" PLANT="$plant" bash "$work/tree/tests/unproved/kept_sessions.sh" "$work/$name/work" > "$work/$name/log" 2>&1
        status=$?
        echo "${plant:-no fault}, ${cases##* }: ended with $status, $(tail -n 1 "$work/$name/log")"
        grep '^in the case\|^peak\|^MARGIN' "$work/$name/log" | sort | uniq -c
        if [[ -z $plant ]]; then [[ $status == 0 ]]; else grep -q 'did not cross the limit and release its memory' "$work/$name/log"; fi || wrong=1
    done
done
exit $wrong
