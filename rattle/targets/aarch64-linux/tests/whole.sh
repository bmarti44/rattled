#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# whole.sh: makes the whole compiler for ARM64 on x86-64, with build/rattle, which has to be ours for x86-64. No
# theorem covers it.
#
#   build/rattle    is another one afterwards. It runs on x86-64 too, and writes programs for ARM64.
#   build/whole     runs on ARM64. The one before has built it.
#   build/image     is the prover with musl for ARM64, which is in that one. Cargo builds it.
#
# Beside `build/rattle` and `build/whole` it makes `build/rattle.ordered` and `build/whole.ordered`. They write programs that
# load in order, which the proof about threads needs (../../BUILD.bazel). Most of both kinds is the same, so the second takes
# seconds.
#
# It leaves the prover's image for each processor in build/images/{x86-64,arm64}, with the two files that went into it. If
# build/earlier has one of these folders, and it was made from the same two files, that image serves again. This never writes
# to build/earlier: whoever does has to know that all else the image is made of is the same too.
#
# whole.sh aarch64-macos makes only what runs on x86-64: build/rattle and build/rattle.ordered, which write programs for
# macOS, and build/images/x86-64.
# whole.sh aarch64-linux --cross-only stops at the same point for Linux.
#
# On ARM64, with build/whole as build/rattle and with the same build/image, Bazel builds the target `rattle.whole` again.

set -euo pipefail
cd "$(dirname "$0")/../../.."
if (( $# > 2 )); then echo "usage: whole.sh [TARGET [--cross-only]]" >&2; exit 2; fi
target=${1:-aarch64-linux}
case ${2-} in
  '' | --cross-only) ;;
  *) echo "error: unknown option $2" >&2; exit 2 ;;
esac

build() {
  bazelisk build --noshow_progress --norun_validations "--define=target=$target" "$@"
}

# compiler FILE: makes it, and FILE.ordered. FILE is replaced last, since it is what builds the other one.
compiler() {
  local whole=//targets/aarch64-linux/tests:rattle.whole made=bazel-bin/targets/aarch64-linux/tests/rattle.whole
  build "$whole"
  install "$made" "$1.new"
  build --define=loads=ordered "$whole"
  install "$made" "$1.ordered"
  mv "$1.new" "$1"
}

# image PROCESSOR COMMAND: puts its image where it belongs. The command builds one and sets `image` to its path.
image() {
  local own=build/images/$1 earlier=build/earlier/$1 image
  build //compiler/cli/rattle:rattle.imports //compiler/antt:antt.shims
  mkdir -p build/stage2 "$own"
  cp -Lf bazel-bin/compiler/cli/rattle/rattle.imports.o build/stage2/rattle.imports
  cp -Lf bazel-bin/compiler/antt/antt.shims.rs build/stage2/antt.shims
  install -m 644 build/stage2/{antt.shims,rattle.imports} "$own"
  if [ -f "$earlier/image" ] && cmp "$earlier/antt.shims" "$own/antt.shims" &&
    cmp "$earlier/rattle.imports" "$own/rattle.imports"; then
    echo "The image is kept from an earlier build"
    image=$earlier/image
  else
    "$2"
  fi
  install "$image" "$own/image"
  install "$image" build/image
  sha256sum "$own"/*
}

by_bazel() {
  build //compiler/cli/rattle:rattle_image
  image=bazel-bin/compiler/cli/rattle/rattle_image
}

# As in ../../../bootstrap.sh, but for the target.
image_for_arm64() (
  set +u # steps.sh is written without it
  source bootstrap/steps.sh
  host=$musl musl=aarch64-unknown-linux-musl
  lay_out_image
  manifest=$PWD/$workspace/Cargo.toml
  cd ../antt
  rustup toolchain install
  rustup target add "$host" "$musl"
  cargo fetch --manifest-path "$manifest" --target "$host" --target "$musl"
  cd "$OLDPWD"
  build_image
)

by_cargo() {
  bazelisk shutdown # it takes memory that this build needs
  image_for_arm64
  image=build/cargo/aarch64-unknown-linux-musl/release/image
}

echo "== the compiler for $target that runs here"
image x86-64 by_bazel
compiler build/rattle
[ "$target" = aarch64-linux ] || exit 0
[ "${2-}" != --cross-only ] || exit 0

echo "== its image for ARM64"
image arm64 by_cargo

echo "== the compiler for ARM64 that runs there"
compiler build/whole
sha256sum build/image build/whole* # and not build/rattle, since tools/ci/ready.py takes that for the compiler of the run
