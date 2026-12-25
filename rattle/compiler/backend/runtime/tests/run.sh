#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: it also runs programs that run out of something.

# run.sh EXAMPLE: runs the programs that the example links.
set -euo pipefail

program=$TEST_TMPDIR/program
"$1" "$program"

status=0
output=$("$program") || status=$?
[[ $status == 42 && $output == ok ]] || { echo "it printed '$output', and exited with $status"; exit 1; }

# says WORDS RSP RAX: what a program says that goes to `_overflow` with these registers, counted from the stack's
# limit. There are 4096 bytes below it.
says() {
    status=0
    "$1" "$program.$3.$4" "$3" "$4"
    said=$("$program.$3.$4" 2>&1) || status=$?
    [[ $status == 133 && $said == "$2" ]] || { echo "with $3 and $4 it said '$said', and exited with $status"; exit 1; }
}

unknown='ran out of stack or memory, or needed a type that is too large or nests too deeply'

# A check has found `rsp`, or an address in `rax`, to be too low.
for registers in '-16 0' '-3072 64' '-65536 0' '-8 -8' '0 -16' '8 -8' '64 -4000' '4096 -4095'; do
    says "$1" 'ran out of stack' $registers
done

# A function that nothing checks has called it from just below the limit. Its frame's addresses may be in `rax`.
for registers in '-24 0' '-24 -16' '-3064 -1000'; do
    says "$1" "$unknown" $registers
done

# `rax` leads to a place in the stack, or to one below it, as of a thread's or a large frame's. A block may end just
# where the reserve begins.
for registers in '64 0' '64 8' '64 4096' '64 -4096' '64 -4104' '8 -8192' '64 -67108864'; do
    says "$1" "$unknown" $registers
done
