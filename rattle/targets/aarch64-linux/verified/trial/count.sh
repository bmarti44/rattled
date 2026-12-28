#!/bin/bash
# Throwaway: by-compiler/recheck.sh on a program, by the compiler that by-compiler/compiler.sh left. Nothing here is planted.
set -euo pipefail
shopt -s inherit_errexit
exec 2>&1
# count.sh TOOLS COMPILER FOLDER OUTPUT: TOOLS has what was built for Linux, and FOLDER is the program's.
tools=$(realpath "$1") compiler=$(realpath "$2") folder=$3 result=$(realpath "$4")
export ANTT=$tools/antt ANTT_CORE=$tools/antt-core LISTING=$tools/listing RUN_UNDER='' KERNEL=both JOBS=4 LC_ALL=C
name=${folder##*/} out=$(mktemp -d) rattle=$(realpath "$(dirname "$0")/../../../..")
say() { echo "== $(date +%T) $*"; }
cd "$rattle"
bootstrap/recheck/for-target.sh aarch64-linux linux "$out/system"
"$out/system/rattle/bootstrap/recheck/caches.sh" "$folder" > "$out/listed"
mapfile -t caches < "$out/listed"
"$out/system/rattle/bootstrap/recheck/mir.sh" "$LISTING" "$folder" > "$out/$name.mir"
say "the recheck of $name, by the compiler with this SHA-256"
cat "$compiler/verified.sha256"
export MIR=$out/$name.mir SAME_AS=$rattle/../${MADE:-proof/$folder}/$name.baseline
sha256sum "$SAME_AS"
COMPILER=$compiler WORK=$out/work bootstrap/recheck/by-compiler/recheck.sh aarch64-linux "$name" "$out/$name" "${caches[@]}"
say "$name is rechecked"
mkdir -p "$result/$name"
cp "$out/$name" "$MIR" "$result/$name"
