#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
work=$1 out=$2
for arm in A B; do
    rev=$3
    if [[ $arm == B ]]; then rev=$4; fi
    python3 -IB trial/bench.py "$work/micro-$arm" "$rev"
    (cd antt && rustc --edition 2024 -Copt-level=3 -Coverflow-checks=on -Ccodegen-units=1 \
        "$work/micro-$arm/main.rs" -o "$work/hash-$arm")
done
for turn in A1 B1 B2 A2; do
    "$work/hash-${turn:0:1}" > "$out/$turn.hash"
    grep '^answer ' "$out/$turn.hash" > "$work/$turn.answers"
    cmp "$work/A1.answers" "$work/$turn.answers"
done
grep -q '^together ' "$out/B2.hash"
