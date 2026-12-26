#!/usr/bin/env bash
# Throwaway: derives the shapes of macOS's functions and checks the host's proofs.
set -uo pipefail
mkdir -p difference
report=$PWD/difference
cd rattle
source bootstrap/steps.sh
export ANTT_CACHE_DIR=$PWD/build/antt-cache
install -D build/kept/antt build/cargo/release/antt
bootstrap/mounts/generate.sh
cd logic/macos
antt fmt host/src/*.antt signatures/src/Signatures.antt
cp host/src/Proofs.antt host/src/Agrees.antt signatures/src/Signatures.antt "$report"
antt check host/src/Proofs.antt > "$report/proofs.txt" 2>&1; echo "proofs $?" | tee -a "$report/summary.txt"
antt nf --whole host/src/Proofs.antt derived_shapes > "$report/nf.txt" 2>&1
./generate.sh > "$report/generate.txt" 2>&1; echo "generate $?" | tee -a "$report/summary.txt"
cp signatures/src/Shapes.antt "$report"
antt check host/src/Agrees.antt > "$report/agrees.txt" 2>&1; echo "agrees $?" | tee -a "$report/summary.txt"
cd ../../library/std
git -C . add -A . ../../tests
./generate-calls.sh linux > "$report/linux.txt" 2>&1; echo "generate-calls linux $?" | tee -a "$report/summary.txt"
git diff --stat -- . ../../tests >> "$report/linux.txt"
git diff -- . ../../tests > "$report/linux.diff"; echo "lines that differ: $(wc -l < "$report/linux.diff")" | tee -a "$report/summary.txt"
./generate-calls.sh macos > "$report/macos.txt" 2>&1; echo "generate-calls macos $?" | tee -a "$report/summary.txt"
cp ../../targets/os/macos/std/src/os/macos.rt "$report/"; cp ../../targets/os/macos/std/proofs/System/Linux/Wrappers.antt "$report/MacosWrappers.antt"
for f in proofs generate agrees linux macos; do echo "== $f"; tail -n 30 "$report/$f.txt" | cut -c1-600; done | tee -a "$report/summary.txt"
exit 0
