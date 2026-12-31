#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
#
# crash.sh MODE SECONDS LIMIT COPIES: repeats the step that crashed on main, the contracts of `std`, with that run's own files.
# MODE is plain or watched. Without a debugger that works, watched is plain too.
set -euo pipefail
mode=$1 seconds=$2 limit=$3 copies=$4
top=$PWD out=$PWD/crash
mkdir -p "$out"
sw_vers; sysctl -n hw.ncpu hw.memsize machdep.cpu.brand_string
shasum -a 256 rattle/build/rattle rattle/build/rattle.dylib

clang -g -O0 -o "$out/sig" trial/sig.c
if [ "$mode" = watched ]; then
    DevToolsSecurity -status || true
    env -i HOME="$HOME" PATH=/usr/bin:/bin:/usr/sbin:/sbin perl -e 'alarm 300; exec @ARGV' lldb --batch --no-lldbinit -o "process launch" \
        -k "command script import $top/trial/crash.py" -k "crash $out/sig.core" -- "$out/sig" > "$out/sig.log" 2>&1 || true
    if grep -q '^CRASH' "$out/sig.log" && [ -s "$out/sig.core" ]; then
        echo "The debugger catches a crash and keeps its memory."
        words=(--watched)
    else
        echo "::warning::The debugger didn't catch a crash. Going on without it."; tail -40 "$out/sig.log"
        words=()
    fi
    rm -f "$out/sig.core"
else
    "$out/sig" || echo "The crasher ended with $?"
    words=()
fi

cd rattle
chmod +x build/rattle
[ -f build/antt ] && ../tools/ci/use-antt
bazelisk build --noshow_progress --norun_validations //tests/maccrash:std 2>&1 | tail -20
bazelisk aquery --noshow_progress --output=jsonproto 'mnemonic("RattleContracts", //library/std:std)' > "$out/aquery.json" 2> /dev/null
python3 -I - "$out/aquery.json" "$out/args" <<'P'
import json, sys
from pathlib import Path
steps = [it["arguments"] for it in json.loads(Path(sys.argv[1]).read_text())["actions"] if it["mnemonic"] == "RattleContracts"]
steps = [it for it in steps if it[it.index("--crate-name") + 1] == "std"]
assert len(steps) == 1, len(steps)
print(len(steps[0]), "words:", *steps[0][:8])
Path(sys.argv[2]).write_bytes(b"\0".join(it.encode() for it in steps[0]))
P
root=$(bazelisk info execution_root 2> /dev/null)
bazelisk shutdown
rm "$out/aquery.json"
cd "$top"
python3 -I trial/repeat.py "$out/args" "$root" "$out" "$seconds" "$limit" "$copies" ${words[@]+"${words[@]}"}

sleep 30 # macOS writes its reports a little later
mkdir -p "$out/reports"
find ~/Library/Logs/DiagnosticReports /Library/Logs/DiagnosticReports -name '*.ips' -newer "$out/sig" \( -name 'rattle*' -o -name 'sig*' \) \
    -exec cp {} "$out/reports/" \; 2> /dev/null || true
ls -l "$out/reports"
rm -rf "$out"/copy*
for core in "$out"/crash-*/core; do [ -f "$core" ] && zstd -T0 -6 --rm -q "$core"; done
du -sh "$out"
found=$(find "$out" -name 'rattle*.ips' -o -name 'crash-*' -type d)
echo "Crashes kept: ${found:-none}"
[ -z "$found" ]
