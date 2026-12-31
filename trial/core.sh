#!/bin/bash
# core.sh RATTLE SOURCES OUT: core's four files for the unproved tests, by single steps.
set -euo pipefail
r=$1 lib=$2/library/core/src/lib.rt out=$3
mkdir -p "$out"; cd "$out"
w=(--proved --crate-name core --library-crates core)
"$r" interface "${w[@]}" --output core.rti --codegen-output core.rtc "$lib"
"$r" bodies "${w[@]}" --output core.rtb --export-output core.rtg "$lib"
"$r" object --crate-name core --output core.rts core.rtb
