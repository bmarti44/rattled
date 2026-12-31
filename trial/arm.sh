#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# arm.sh FOLDER [PATCH|-CFLAG...]: builds the replay in FOLDER/run, with AnTT's everyday kernel of the parent and these patches.
# It gets the profile, flags, linker, allocator and memory functions of the compiler's own image.
set -euo pipefail
export LC_ALL=C
root=$PWD folder=$1
shift
mkdir -p "$folder"
git archive HEAD^ antt/kernels/judge antt/Cargo.toml antt/Cargo.lock antt/rust-toolchain.toml rattle/bootstrap/image \
    rattle/third_party/llvm-libc/bootstrap/image | tar -xf - -C "$folder"
flags=$(grep -o -- '-C[^"]*' rattle/bazel/rust.bzl | xargs)
cd "$folder"
for it; do
    case $it in
        -C*) flags+=" $it" ;;
        *) (cd "$folder" && GIT_CEILING_DIRECTORIES=$(dirname "$folder") git apply --whitespace=nowarn "$root/trial/$it") ;;
    esac
done
cp -R "$root/trial/replay" antt/replay
sed -i.old -e 's|^members = .*|members = ["kernels/judge", "replay"]|' -e '/^\[profile.release.package.antt-appendvec\]/,$d' antt/Cargo.toml
cd antt
env -i PATH="$PATH" HOME="$HOME" ${CARGO_HOME:+"CARGO_HOME=$CARGO_HOME"} ${RUSTUP_HOME:+"RUSTUP_HOME=$RUSTUP_HOME"} \
    RUSTFLAGS="$flags" RUSTC_WRAPPER="$root/rattle/bootstrap/for-musl.sh" CARGO_PROFILE_RELEASE_DEBUG=line-tables-only \
    cargo build --release --offline --jobs "${JOBS:-2}" -p replay --target x86_64-unknown-linux-musl --target-dir "$folder/target"
cp "$folder/target/x86_64-unknown-linux-musl/release/replay" "$folder/run"
rm -rf "$folder/target"
sha256sum "$folder/run"
