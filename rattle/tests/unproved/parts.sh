#!/bin/bash
# TRIAL, never merged: runs kept_crates.sh once for each part of the rules that this compiler can leave out, and once with
# all of them. Each has to fail, and the last one not.
set -uo pipefail
here=$(realpath -s "$(dirname "$0")")
export RATTLE=$(realpath -s "$RATTLE")
mkdir -p "$1"
cd "$1"
ln -s "$here" tests
status=0
one() {
    local folder=part$1
    local test=$here/kept_crates.sh
    # Its own way to sign a list has to leave the name out too, or the case with two swapped folders never comes.
    [[ $2 != "the folder's name" ]] || test=$here/kept_crates_nameless.sh
    RATTLE_TRIAL_WITHOUT=$2 bash "$test" "$PWD/$folder" > "$folder.log" 2>&1
    echo $? > "$folder.status"
    rm -rf "$folder"
}
parts=("the folder's name" "nothing")
for at in "${!parts[@]}"; do
    while [[ $(jobs -rp | wc -l) -ge 4 ]]; do wait -n; done
    one "$at" "${parts[at]}" &
done
wait
for at in "${!parts[@]}"; do
    # Only a case that failed shows something. A test that ends by itself, or hangs, says nothing about the part.
    failed=$(grep -cE '^in the case|^it ended in' part$at.log)
    if [[ $failed != 0 ]]; then
        echo "red without ${parts[at]}: $failed failures, the first: $(grep -m 1 -E '^in the case|^it ended in' part$at.log)"
        [[ ${parts[at]} != nothing ]] || { status=1; tail -40 part$at.log; }
    elif [[ $(< part$at.status) == 0 ]]; then
        echo "GREEN without ${parts[at]}: $(tail -1 part$at.log)"
        [[ ${parts[at]} == nothing ]] || status=1
    else
        echo "NOTHING SHOWN without ${parts[at]}: it ended with the status $(< part$at.status), and no case failed"
        tail -40 part$at.log
        status=1
    fi
done
echo "in all: $status"
exit 1 # so that Bazel prints all this
