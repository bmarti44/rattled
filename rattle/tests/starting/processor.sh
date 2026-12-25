#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# processor.sh PROCESSOR HELLO HOSTED JOINED: each starts here, and says what is missing on a lesser processor.
set -euo pipefail

processor=$1 hello=$2 hosted=$3 joined=$4
needs="this program needs a processor with AVX2 and the rest of x86-64-v3, and a system that enables them"

# ends STATUS OUTPUT ERRORS LEAF REGISTER KEEP PROGRAM
ends() {
    local status=0 output=$TEST_TMPDIR/output errors=$TEST_TMPDIR/errors
    "$processor" "${@:4}" > "$output" 2> "$errors" || status=$?
    if [[ $status != "$1" || $(< "$output") != "$2" || $(< "$errors") != "$3" ]]; then
        echo "${*:4} exited with $status, printed '$(< "$output")', and said '$(< "$errors")'"
        exit 1
    fi
}

starts() { ends 0 started "" "$@"; }
refuses() { ends 127 "" "$needs" "$@"; }
without() { echo $((~(1 << $1) & 0xffffffff)); }

for program in "$hello" "$hosted" "$joined"; do
    starts 1 c 0xffffffff "$program"
    refuses 7 b "$(without 5)" "$program" # AVX2
done

# SSSE3, FMA, SSE4.1, SSE4.2, POPCNT, OSXSAVE and AVX
for bit in 9 12 19 20 23 27 28; do refuses 1 c "$(without $bit)" "$hello"; done
# BMI1 and BMI2
for bit in 3 8; do refuses 7 b "$(without $bit)" "$hello"; done
# LZCNT
refuses 0x80000001 c "$(without 5)" "$hello"
# The lower and the upper halves of the vector registers, which the system has to save
for bit in 1 2; do refuses xcr0 a "$(without $bit)" "$hello"; done
# No leaf 7
refuses 0 a 6 "$hello"

# It needs no more than those. The compiler uses no SSE3, CMPXCHG16B, MOVBE, F16C or LAHF.
starts 1 c 0x18981200 "$hello"
starts 7 b 0x128 "$hello"
starts 0x80000001 c 0x20 "$hello"
starts xcr0 a 6 "$hello"
