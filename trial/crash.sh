#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
#
# crash.sh PART [NUMBER...]: a part of the trial. Each part is a step of the workflow with a limit of its own. What it makes is in crash/.
#   planted TIMES                      crashes small programs in each way, with and without the library, and checks what was kept
#   build                              makes what the contracts of `std` need, with the files of the run that crashed
#   once AFTER                         ends that step by a signal AFTER seconds, and checks what was kept
#   repeat GOOD LEAST SECONDS LIMIT    repeats the step with the library, while memory is kept short from outside
#   collect                            takes macOS's reports, and prints the counts
# KEEP and MOST say how much memory stays free, and how much is taken for that at most, in MiB.
set -euo pipefail
part=$1
shift
top=$PWD out=$PWD/crash
python=$(command -v python3)
clean=(env -i HOME="$HOME" PATH=/usr/bin:/bin:/usr/sbin:/sbin)
limited() { "$python" -I "$top/trial/limited.py" "$@"; }
mkdir -p "$out"

case $part in
planted)
    sw_vers; sysctl -n hw.ncpu hw.memsize machdep.cpu.brand_string; command -v zstd || echo "no zstd, so gzip packs the files"
    for it in sig sig-3; do limited 60 "compile $it" clang -g -O0 -Wall -o "$out/$it" "trial/$it.c"; done
    for it in keep keep-3; do limited 60 "compile $it" clang -O1 -Wall -dynamiclib -o "$out/$it.dylib" "trial/$it.c"; done
    limited 60 "compile short" clang -O1 -o "$out/short" trial/short.c
    limited 240 "planted crashes" "${clean[@]}" "$python" -I trial/planted.py "$out" "$1" 2>&1 | tee "$out/planted.txt"
    limited 60 "pack an example" sh -c 'zstd -T0 -3 --rm -q -f "$1" || gzip -1 -f "$1"' sh "$out/planted-example.core"
    ;;
build)
    shasum -a 256 rattle/build/rattle rattle/build/rattle.dylib
    [ ! -f rattle/build/antt ] || grep -qs antt rattle/user.bazelrc || tools/ci/use-antt
    chmod +x rattle/build/rattle
    limited 1080 "Bazel builds std" trial/step.sh 2>&1 | tail -6
    cp "$out/profile.gz" "$out/profile-first.gz"
    # std.args: the words of the step
    (cd rattle && limited 120 "Bazel says the step's words" bazelisk aquery --noshow_progress --output=jsonproto \
        'mnemonic("RattleContracts", //library/std:std)' > "$out/aquery" 2> "$out/aquery.log")
    python3 -I - "$out" <<'P'
import json, sys
from pathlib import Path
out = Path(sys.argv[1])
text = (out / "aquery").read_text()  # limited.py's own lines are around it
found = [it["arguments"] for it in json.loads(text[text.index("{"):text.rindex("}") + 1])["actions"] if it["mnemonic"] == "RattleContracts"]
found = [it for it in found if it[it.index("--crate-name") + 1] == "std"]
assert len(found) == 1, len(found)
(out / "std.args").write_bytes(b"\0".join(it.encode() for it in found[0]))
print("the contracts of std have", len(found[0]), "words")
P
    rm "$out/aquery"
    (cd rattle && bazelisk info execution_root 2> /dev/null) > "$out/root"
    (cd rattle && limited 60 "Bazel ends" bazelisk shutdown)
    ;;
once)
    limited 420 "the real step crashes once" "${clean[@]}" "$python" -I trial/once.py "$out/std.args" "$(cat "$out/root")" "$out" "$PWD/rattle/build/rattle" "$1" \
        2>&1 | tee "$out/once.txt"
    ;;
repeat)
    "$out/short" "${KEEP:-300}" "${MOST:-2048}" > "$out/memory.txt" &
    short=$!
    trap 'kill $short 2> /dev/null || true' EXIT
    status=0
    python3 -I trial/repeat.py "$out/std.args" "$(cat "$out/root")" "$out" --good "$1" --least "$2" --seconds "$3" --limit "$4" \
        --keep "$out/keep.dylib" "$PWD/rattle/build/rattle" 2>&1 | tee "$out/runs.txt" || status=$?
    kill -0 $short || { echo "What keeps memory short has ended"; status=1; }
    exit "$status"
    ;;
collect)
    pkill -KILL -f "$out/" || true # what a step that was cut off left running
    sleep "${WAIT:-30}" # macOS writes its reports a little later
    mkdir -p "$out/reports"
    find ~/Library/Logs/DiagnosticReports /Library/Logs/DiagnosticReports -name '*.ips' -newer "$out/sig" \( -name 'rattle*' -o -name 'sig*' \) \
        -exec cp {} "$out/reports/" \; 2> /dev/null || true
    reports=$(find "$out/reports" -name 'rattle*' | wc -l | tr -d ' ')
    expected=$(grep -c '^ONCE' "$out/once.txt" 2> /dev/null || true) # the crash that the trial planted in the compiler itself
    # A step that was cut off leaves its folder, and perhaps a file of the library.
    for it in "$out/step/core" "$out/once/core"; do [ ! -f "$it" ] || mv "$it" "$out/left-$(basename "$(dirname "$it")").core"; done
    rm -rf "$out/step" "$out/once"
    find "$out" -name '*core' -type f | while read -r it; do limited 300 "pack $(basename "$it")" sh -c 'zstd -T0 -3 --rm -q "$1" || gzip -1 "$1"' sh "$it"; done
    du -sh "$out"
    python3 -I - "$out/memory.txt" <<'P' || echo "no numbers of the memory"
import re, sys
rows = [{name: int(number) for name, number in re.findall(r"([a-z]+) (\d+)", line)} for line in open(sys.argv[1])]
rows = [it for it in rows if "out" in it]
for name in ("used", "free", "files", "compressed", "swap", "here"):
    of = sorted(it[name] for it in rows)
    print(f"memory: {name} from {of[0]} to {of[-1]} MiB, half the time {of[len(of) // 4]} to {of[3 * len(of) // 4]}")
print(f"memory: swapped in {rows[-1]['in'] - rows[0]['in']} pages and out {rows[-1]['out'] - rows[0]['out']}, in {len(rows)} rows")
P
    result=$(grep -a '^RESULT' "$out/runs.txt" || echo 'RESULT RED: no counts')
    status=0
    [[ $result == "RESULT green"* ]] && [ "$reports" -le "${expected:-0}" ] && ! [ -e "$out/left-step.core" ] && ! [ -e "$out/left-step.core.zst" ] || status=1
    echo "$result | macOS's reports of rattle: $reports, of which the trial planted ${expected:-0} | exit $status"
    exit "$status"
    ;;
*) exit 2 ;;
esac
