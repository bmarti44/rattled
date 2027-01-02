#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# These are the bootstrap's own functions. Each release compiles its own Rattle sources.
# The Rust side is identical in these revisions. Build it just once, with the trial observer.
set -euo pipefail
unset RUN_UNDER ANTT_CACHE_DIR PROCESS_MEMORY
export JOBS=4
cd "$1/rattle"
source bootstrap/steps.sh
export ANTT_CACHE_DIR=$PWD/build/antt-cache
case $2 in
  prover)
    (cd ../antt && rustup toolchain install && rustup target add "$musl")
    build_antt --config profile.release.lto=false --config profile.release.codegen-units=16 --config profile.release.opt-level=0
    cp build/cargo/release/antt build/antt
    ;;
  objects)
    mkdir -p build/stage{2,3}
    generate_sources
    bootstrap/mounts/generate.sh
    compile_with_prover build/last build/stage2
    optimize build/last build/stage3
    step build/last build/stage3 rattle imports build/stage3/*.object
    ;;
  image)
    lay_out_image
    manifest=$PWD/$workspace/Cargo.toml
    (cd ../antt && cargo fetch --manifest-path "$manifest" --target "$musl")
    # Native tests of the trial reader, including corruption. Keep these out of the musl target.
    (cd ../antt
     unset RUSTFLAGS RUSTC_WRAPPER ANTT_CACHE_DIR
     CARGO_INCREMENTAL=0 CARGO_PROFILE_TEST_DEBUG=0 cargo test --manifest-path "$manifest" --lib -j 2 \
        check::question::door::tests -- --test-threads=1)
    build_image
    install "$image" ../common-image
    ;;
  link)
    link build/last build/stage3 rattle --image "$3"
    install build/stage3/rattle build/rattle
    ;;
  *) exit 2 ;;
esac
