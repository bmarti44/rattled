#!/bin/bash
# run.sh WORK: the test of the takeover with the compiler that has the race (WORK/own) and with the mended one (WORK/mended).
# The first has to be red each time, and the second green.
set -uo pipefail
work=$1 here=$(cd "$(dirname "$0")/.." && pwd) wrong=0
say() { echo "$*" | tee -a "$work/summary.txt"; }
for form in own mended; do
    tree=$work/$form/tree
    mkdir -p "$tree/library/core" "$tree/tests/unproved"
    for kind in rti rtc rtg rts; do ln -sf "$work/$form/core/core.$kind" "$tree/library/core/core.$kind"; done
    cp "$here/rattle/tests/unproved/"{takeover.py,kept_sessions.sh,kept_crates.sh} "$tree/tests/unproved/"
done
clean() { env -i HOME="$HOME" PATH="$PATH" "$@"; }
for form in own mended; do
    red=0 turns=10
    for ((it = 1; it <= turns; it++)); do
        rm -rf "$work/there"
        clean RATTLE="$work/$form/rattle" python3 -B "$work/$form/tree/tests/unproved/takeover.py" "$work/there" > "$work/log" 2>&1 || { red=$((red + 1)); tail -n 1 "$work/log"; }
    done
    say "takeover.py with $form: red $red of $turns times"
    [[ $form$red == own$turns || $form$red == mended0 ]] || wrong=1
done
tail -n 8 "$work/log"
# The compiler with the race also counts the sleeps of its pause. So the two cases of the pause have to be red with it each time.
for form in own mended; do
    clean python3 -B "$here/trial/pause.py" "$work/$form/tree" "$work/$form/rattle" "$work/$form/core" "$work/there" 5 > "$work/log" 2>&1 || wrong=1
    sed "s/^/pause with $form: /" "$work/log" | tee -a "$work/summary.txt"
    rm -rf "$work/there"
    if [[ $form == own ]]; then grep -q '^10 red of 10$' "$work/log"; else grep -q '^0 red of 10$' "$work/log" && ! grep -q "^with \[.*missed" "$work/log"; fi || wrong=1
done
for files in 20 400; do
    clean python3 -B "$here/trial/quick.py" $files "$work/there" "$work/own/rattle" "$work/mended/rattle" | tee -a "$work/summary.txt"
    [[ ${PIPESTATUS[0]} == 0 ]] || wrong=1
done
rm -rf "$work/there"
# handover.py fails if an edit got no answer, if the last one isn't about it, or if the program isn't that of the edit. That
# must not be with either compiler. The first has to give two answers at 0.2 ms, or this shows nothing, and the second never.
for form in own mended; do
    for waits in "0.0002" "0 0.0001 0.0003 0.0005 0.001 0.002 0.005 0.02"; do
        say "$form, edits so many seconds after the takeover: $waits"
        clean WAITS="$waits" python3 -B "$here/trial/handover.py" "$work/$form/rattle" "$work/$form/core" "$work/there" 400 | tee "$work/log" | tee -a "$work/summary.txt"
        [[ ${PIPESTATUS[0]} == 0 ]] || wrong=1
        if grep -q ': [2-9] answers' "$work/log"; then [[ $form == own ]] || wrong=1
        elif [[ $form == own && $waits == 0.0002 ]]; then wrong=1; fi
    done
done
rm -rf "$work/there"
clean RATTLE="$work/mended/rattle" python3 -B "$here/trial/restore.py" "$work/mended/tree/tests/unproved" "$work/there" | tee "$work/log"
[[ ${PIPESTATUS[0]} == 0 ]] || wrong=1
say "restore: $(tail -n 1 "$work/log")"
# trial/session-memory has the tests of the branch `session-memory`, which changes how the two cases of the limit are checked.
bash "$here/trial/memory-faults.sh" "$here/trial/session-memory" "$work/mended/rattle" "$work/mended/core" "$work/memory" | tee "$work/log"
[[ ${PIPESTATUS[0]} == 0 ]] || wrong=1
sed 's/^/memory: /' "$work/log" >> "$work/summary.txt"
for part in first within past; do
    clean RATTLE="$work/mended/rattle" bash "$work/mended/tree/tests/unproved/kept_sessions.sh" "$work/sessions-$part" $part > "$work/log" 2>&1
    status=$?
    say "kept_sessions.sh $part with mended: $status, $(tail -n 1 "$work/log")"
    [[ $status == 0 ]] || { wrong=1; tail -n 60 "$work/log"; }
done
sed 's/^/    /' "$work/summary.txt" >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
exit $wrong
