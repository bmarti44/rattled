#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
#
# heap.sh SECONDS LEAST_BLOCKS LEAST_RUNS: tries what our heap assumes of macOS, and our heap itself, with memory kept short from outside.
# Before that it measures two things that say which kinds of fault the crash can have been:
#   - which signal macOS sends for each kind of bad access. The last line tells whether that is as on macOS 26, but it makes nothing red.
#   - how much of the main thread's stack the step that crashed uses at most. If the step fails there, the job is red.
# Then it plants a wrong word twice and sees that it is noticed. KEEP and MOST are as in crash.sh.
set -euo pipefail
out=$PWD/crash
rm -rf "$out" && mkdir -p "$out"
sw_vers; sysctl -n hw.ncpu hw.memsize machdep.cpu.brand_string
shasum -a 256 rattle/build/rattle rattle/build/rattle.dylib
clang -O1 -Wall -o "$out/remap" trial/remap.c
clang -O1 -o "$out/short" trial/short.c
clang -O1 -Wall -Wno-infinite-recursion -o "$out/signals" trial/signals.c
clang -O1 -Wall -dynamiclib -o "$out/stack.dylib" trial/keep.c trial/stack.c
[ ! -f rattle/build/antt ] || grep -qs antt rattle/user.bazelrc || tools/ci/use-antt
chmod +x rattle/build/rattle
(cd rattle && bazelisk build --noshow_progress --norun_validations //library/heap/tests/stress:stress) 2>&1 | tail -3
cp rattle/bazel-bin/library/heap/tests/stress/stress "$out/stress"
trial/step.sh 2>&1 | tail -3
(cd rattle && bazelisk aquery --noshow_progress --output=jsonproto 'mnemonic("RattleContracts", //library/std:std)') > "$out/aquery" 2> "$out/aquery.log"
root=$(cd rattle && bazelisk info execution_root 2> /dev/null)
(cd rattle && bazelisk shutdown)

"$out/signals" "$out/empty" | tee "$out/signals.txt"
# The first six kinds gave SIGSEGV on macOS 26, and none of the others did.
if [ "$(grep -n 'Segmentation fault' "$out/signals.txt" | cut -d : -f 1 | xargs)" = "1 2 3 4 5 6" ] && [ "$(wc -l < "$out/signals.txt" | xargs)" = 12 ]; then
    signals="signals as on macOS 26"
else
    signals="SIGNALS UNLIKE macOS 26"
fi

status=0
python3 -I trial/stack.py "$out" "$root" "$PWD/rattle/build/rattle" "$out/stack.dylib" "$out/aquery" > "$out/stack.log" 2>&1 || status=$?
cat "$out/stack.log"
rm -rf "$out/step" "$out/aquery"
[ ! -f "$out/core" ] || zstd -T0 -6 --rm -q "$out/core"
if [ "$status" != 0 ]; then
    echo "RESULT RED: the step that crashed failed, or its stack wasn't measured, so nothing else was run | $signals"
    exit 1
fi

for plant in new stamp; do
    status=0
    "$out/remap" 10 3 16 "$plant" > "$out/planted" 2>&1 || status=$?
    if [ "$status" != 1 ] || ! grep -q "^WRONG a $plant" "$out/planted"; then
        cat "$out/planted"
        echo "RESULT RED: a planted wrong word ($plant) wasn't noticed, status $status, so nothing was run"
        exit 1
    fi
done
echo "Both planted wrong words are noticed."

"$out/short" "${KEEP:-300}" "${MOST:-2560}" > "$out/memory.txt" &
short=$!
trap 'kill $short 2> /dev/null || true' EXIT
status=0
python3 -I trial/heap.py "$out/remap" "$out/stress" "$1" "$2" "$3" > "$out/runs.txt" 2>&1 || status=$?
kill -0 $short || { echo "What keeps memory short has ended"; status=1; }
kill $short 2> /dev/null || true
grep -v '^RESULT' "$out/runs.txt" | tail -40
sed -n '1p;$p' "$out/memory.txt"
rm "$out/stress" "$out/remap" "$out/short" "$out/signals" "$out/empty" "$out/stack.dylib"
echo "$(grep '^RESULT' "$out/runs.txt" || echo 'RESULT RED: no counts') | $signals | $(grep '^STACK' "$out/stack.log"), exit $status"
exit "$status"
