#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
#
# crash.sh MODE GOOD LEAST SECONDS LIMIT: repeats the step that crashed on main, the contracts of `std`, with that run's own files.
#   bazel    Bazel runs it in its sandbox, with nothing beside it, as when it crashed. Memory is kept short from outside.
#   core     directly, beside the theorem of `core`, which is repeated too
#   kept     directly, with memory kept short from outside, and with a library that keeps all of its memory if it crashes
#   watched  directly, under lldb, with memory kept short from outside
# KEEP and MOST say how much memory stays free, and how much is taken for that at most, in MiB.
set -euo pipefail
mode=$1 good=$2 least=$3 seconds=$4 limit=$5
out=$PWD/crash
rm -rf "$out" && mkdir -p "$out"
sw_vers; sysctl -n hw.ncpu hw.memsize machdep.cpu.brand_string
shasum -a 256 rattle/build/rattle rattle/build/rattle.dylib
clang -g -O0 -o "$out/sig" trial/sig.c
clang -O1 -o "$out/short" trial/short.c
clang -O1 -dynamiclib -o "$out/keep.dylib" trial/keep.c
clean=(env -i HOME="$HOME" PATH=/usr/bin:/bin:/usr/sbin:/sbin)

"${clean[@]}" "$out/sig" || echo "The crasher ended with $?"
if [ "$mode" = kept ]; then
    env -i HOME="$HOME" DYLD_INSERT_LIBRARIES="$out/keep.dylib" KEEP_AT="$out/sig.core" "$out/sig" || true
    if [ "$(tail -c 4 "$out/sig.core")" != end ]; then echo "RESULT RED: the crasher's memory wasn't kept, so nothing was run"; exit 1; fi
    LC_ALL=C head -2 "$out/sig.core"; rm "$out/sig.core"
fi
if [ "$mode" = watched ]; then
    DevToolsSecurity -status || true
    "${clean[@]}" perl -e 'alarm 300; exec @ARGV' lldb --batch --no-lldbinit -o "process launch" \
        -k "command script import $PWD/trial/crash.py" -k "crash $out/sig.core" -- "$out/sig" > "$out/sig.log" 2>&1 || true
    if ! grep -q '^CRASH' "$out/sig.log" || ! [ -s "$out/sig.core" ]; then
        tail -60 "$out/sig.log"
        echo "RESULT RED: the debugger didn't catch the crasher, so nothing was run"
        exit 1
    fi
    echo "The debugger catches a crash and keeps its memory."
    rm "$out/sig.core"
fi

[ ! -f rattle/build/antt ] || grep -qs antt rattle/user.bazelrc || tools/ci/use-antt
chmod +x rattle/build/rattle
trial/step.sh 2>&1 | tail -4
cp "$out/profile.gz" "$out/profile-first.gz"
# step.args and core.args: the words of the two steps
(cd rattle && bazelisk aquery --noshow_progress --output=jsonproto \
    'mnemonic("RattleContracts", //library/std:std) + mnemonic("RattleTheorem", //library/core:core)') > "$out/aquery" 2> "$out/aquery.log"
python3 -I - "$out" <<'P'
import json, sys
from pathlib import Path
out = Path(sys.argv[1])
for step, crate in (("contracts", "std"), ("theorem", "core")):
    found = [it["arguments"] for it in json.loads((out / "aquery").read_text())["actions"] if it["mnemonic"] == f"Rattle{step.title()}"]
    found = [it for it in found if it[it.index("--crate-name") + 1] == crate]
    assert len(found) == 1, (step, len(found))
    (out / f"{crate}.args").write_bytes(b"\0".join(it.encode() for it in found[0]))
    print(step, "of", crate, "has", len(found[0]), "words")
P
rm "$out/aquery"
root=$(cd rattle && bazelisk info execution_root 2> /dev/null)
printf '%s' "$PWD/trial/step.sh" > "$out/bazel.args"

keep=${KEEP:-300} most=${MOST:-2560} step=$out/std.args
case $mode in
    bazel) step=$out/bazel.args; words=(--bazel "$root/bazel-out/darwin_arm64-fastbuild/bin/library/std/std.contracts") ;;
    core) most=0; words=(--beside "$out/core.args") ;;
    watched) words=(--watched) ;;
    kept) words=(--keep "$out/keep.dylib" "$PWD/rattle/build/rattle") ;;
    *) exit 2 ;;
esac
[ "$mode" = bazel ] || (cd rattle && bazelisk shutdown)
"$out/short" "$keep" "$most" > "$out/memory.txt" &
short=$!
trap 'kill $short 2> /dev/null || true' EXIT
status=0
python3 -I trial/repeat.py "$step" "$root" "$out" --good "$good" --least "$least" --seconds "$seconds" --limit "$limit" "${words[@]}" \
    > >(tee "$out/runs.txt") 2>&1 || status=$?
kill -0 $short || { echo "What keeps memory short has ended"; status=1; }
kill $short 2> /dev/null || true

sleep "${WAIT:-30}" # macOS writes its reports a little later
mkdir -p "$out/reports"
find ~/Library/Logs/DiagnosticReports /Library/Logs/DiagnosticReports -name '*.ips' -newer "$out/sig" \( -name 'rattle*' -o -name 'sig*' \) \
    -exec cp {} "$out/reports/" \; 2> /dev/null || true
reports=$(find "$out/reports" -name 'rattle*' | wc -l | tr -d ' ')
rm -rf "$out/step" "$out/beside"
find "$out" -name core -type f -exec zstd -T0 -6 --rm -q {} \;
du -sh "$out"
python3 -I - "$out/memory.txt" <<'P'
import re, sys
rows = [{name: int(number) for name, number in re.findall(r"([a-z]+) (\d+)", line)} for line in open(sys.argv[1])]
for name in ("used", "free", "files", "compressed", "swap", "here"):
    of = sorted(it[name] for it in rows)
    print(f"memory: {name} from {of[0]} to {of[-1]} MiB, half the time {of[len(of) // 4]} to {of[3 * len(of) // 4]}")
print(f"memory: swapped in {rows[-1]['in'] - rows[0]['in']} pages and out {rows[-1]['out'] - rows[0]['out']}, in {len(rows)} rows")
P
[ "$reports" = 0 ] || status=1
echo "$(grep '^RESULT' "$out/runs.txt" || echo 'RESULT RED: no counts') | mode $mode, macOS's reports of rattle: $reports, exit $status"
exit "$status"
