#!/usr/bin/env bash
# Throwaway: reads and proves std with macOS's files, by a compiler for x86-64 whose logic has macOS's calls.
set -uo pipefail
mkdir -p difference
report=$PWD/difference
cd rattle
cp -rL library build/library-new
rm -rf library; mv build/library-new library
rm -rf library/std/src/os/linux library/std/src/os/linux.rt
rm -f library/std/proofs/System/Linux/{Attributes,Extended,Header,Vectored}.antt
own=targets/os/macos/std
cp -r $own/src $own/specs $own/proofs library/std/
grep -rl RattleMacosSignatures library/std | xargs sed -i 's/RattleMacosSignatures/RattleLinuxSignatures/g'
git -C .. add -A
bazelisk build --noshow_progress --verbose_failures=false --output_groups=code //library/std > "$report/code.txt" 2>&1; echo "code $?" | tee -a "$report/summary.txt"
bazelisk build --noshow_progress --keep_going //library/std > "$report/proofs.txt" 2>&1; proved=$?; echo "proofs $proved" | tee -a "$report/summary.txt"
# The author's trial goes on past a list that doesn't load, so one run shows more.
if [ "$proved" != 0 ]; then
  bazelisk run --noshow_progress //library/std:std.dev > "$report/dev.txt" 2>&1; echo "dev $?" | tee -a "$report/summary.txt"
fi
LC_ALL=C sed -E $'s/\x1b\\[[0-9;]*[A-Za-z]//g' "$report/code.txt" "$report/proofs.txt" | head -c 100000
exit 0
