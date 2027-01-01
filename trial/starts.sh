#!/usr/bin/env bash
# starts.sh RATTLE SOURCES FOLDER: fails unless a program that this compiler makes starts here. SOURCES is the repository's rattle/.
set -euo pipefail
compiler=$1 sources=$2 work=$3
mkdir -p "$work"
cd "$work"
options=(--proved --crate-name core --library-crates core)
"$compiler" interface "${options[@]}" --output core.rti --codegen-output core.rtc "$sources/library/core/src/lib.rt"
"$compiler" bodies "${options[@]}" --output core.rtb --export-output core.rtg "$sources/library/core/src/lib.rt"
"$compiler" object --crate-name core --output core.rts core.rtb
echo '#![allow(unproved_code)] fn main() -> u8 { 7 }' > app.rt
"$compiler" build --unproved --crate-name app --output app core=core.rti app=app.rt,core
status=0
./app || status=$?
[[ $status == 7 ]] || { echo "error: the program ends with $status, and not 7"; exit 1; }
echo 'A program that this compiler makes starts here.'
