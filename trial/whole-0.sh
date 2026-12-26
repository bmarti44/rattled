#!/bin/bash
# Stage 0 as today, but for frame pointers.
source trial/prepare.sh
stage_0
mkdir -p "$OUT/stage0"
tar -c build/cargo/release/antt build/compiler build/mounts build/call-table build/HEADERS 2> /dev/null | zstd -q -3 -T0 > "$OUT/stage0/stage0.tar.zst" || true
ls -l "$OUT/stage0"
