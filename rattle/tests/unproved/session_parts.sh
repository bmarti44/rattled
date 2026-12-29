#!/bin/bash
# TRIAL, never merged: for each part of the rules that this compiler can leave out, runs the cases that are about it, and then all
# of these with the whole compiler. Each has to fail, and the last one not.
set -uo pipefail
here=$(realpath -s "$(dirname "$0")")
export RATTLE=$(realpath -s "$RATTLE")
mkdir -p "$1"
cd "$1"
status=0
one() {
    CASES=$3 RATTLE_TRIAL_WITHOUT=$2 timeout 1200 bash "$here/kept_sessions.sh" "$PWD/part$1" > "part$1.log" 2>&1
    echo $? > "part$1.status"
    rm -rf "part$1"
}
parts=("the end with the session" "both nets" "the looks at what is given" "paths where nothing was" "files that nobody could read" "the sources of what fits" "the end of a save at an edit" "the pause before a save" "one save for each build" "the end of saves in vain" "saying each thing once" "the save at the end" "the compiler's name in a save" "a build without an error" "notes at the end" "the limit" "what an earlier save wrote" "going on after a mistake" "the lists of damaged files" "going on after a crate that has no code" "two texts of one file" "what a killed process had looked at" "the compiler's name" "the end of the old program" "the end if there is nothing to watch" "the look before an answer" "the look before an answer" "what was there before a file was read" "silence about an error that is gone" "the end of notes about older code" "the text of a young file" "the text of a young file" "the short wait" "the look after a line" "nothing")
cases=("long_program" "left_behind" "past --watch empty" "past --watch empty" "past --watch empty" "past --watch full" "long_program" "pauses" "pauses" "in_vain" "of_no_use" "pauses" "replaced" "pauses" "said_once" "past --watch empty" "long_program" "pauses" "damaged" "in_vain" "replaced" "replaced" "replaced" "past --watch empty" "replaced" "gone" "replaced" "gone" "gone" "gone" "gone" "replaced" "gone" "pauses" "pauses; in_vain; damaged; said_once; of_no_use; past --watch empty; past --watch full; left_behind; replaced; long_program; gone")
for at in "${!parts[@]}"; do
    while [[ $(jobs -rp | wc -l) -ge 3 ]]; do wait -n; done
    one "$at" "${parts[at]}" "${cases[at]}" &
done
wait
for at in "${!parts[@]}"; do
    # Only a case that failed shows something. A test that ends by itself, or hangs, says nothing about the part.
    failed=$(grep -cE '^in the case|^it ended in' part$at.log)
    if [[ $failed != 0 ]]; then
        echo "red without ${parts[at]}: $failed failures, the first: $(grep -m 1 -E '^in the case|^it ended in' part$at.log)"
        [[ ${parts[at]} != nothing ]] || { status=1; tail -60 part$at.log; }
    elif [[ $(< part$at.status) == 0 ]]; then
        echo "GREEN without ${parts[at]}: $(tail -1 part$at.log)"
        [[ ${parts[at]} == nothing ]] || status=1
    else
        echo "NOTHING SHOWN without ${parts[at]}: it ended with the status $(< part$at.status), and no case failed"
        tail -60 part$at.log
        status=1
    fi
done
echo "in all: $status"
exit 1 # so that Bazel prints all this
