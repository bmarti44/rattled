#!/bin/bash
# AnTT without link-time optimization, and with frame pointers, so that perf sees who calls whom.
source trial/common.sh
(cd ../antt && rustup toolchain install && rustup target add "$musl") > /dev/null 2>&1
RUSTFLAGS+=" -Cforce-frame-pointers=yes"
time build_antt --config profile.release.lto=false --config profile.release.codegen-units=16 2>&1 | grep -E 'Finished|error'
mkdir -p build/trial/off
cp build/cargo/release/antt build/trial/off/antt
generate_sources
bootstrap/mounts/generate.sh
