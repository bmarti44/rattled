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
# The folder build/for-arm64 keeps the image with the two files that go into it. If it has one that was made from the same
# two, that one serves again. Whoever puts one there has to know that all else it is made of is the same too.
#
# On ARM64, with build/whole as build/rattle and with the same build/image, Bazel builds the target `rattle.whole` again.

set -euo pipefail
cd "$(dirname "$0")/../../.."

build() {
  bazelisk build --noshow_progress --norun_validations --define=target=aarch64-linux "$@"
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

echo "== the compiler for ARM64 that runs here"
build //compiler/cli/rattle:rattle_image
install bazel-bin/compiler/cli/rattle/rattle_image build/image
compiler build/rattle

echo "== its image for ARM64"
build //compiler/cli/rattle:rattle.imports //compiler/antt:antt.shims
mkdir -p build/stage2
cp -Lf bazel-bin/compiler/cli/rattle/rattle.imports.o build/stage2/rattle.imports
cp -Lf bazel-bin/compiler/antt/antt.shims.rs build/stage2/antt.shims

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
  install "build/cargo/$musl/release/image" build/stage2/image
)

kept=build/for-arm64
if [ -f $kept/image ] && cmp $kept/antt.shims build/stage2/antt.shims && cmp $kept/rattle.imports build/stage2/rattle.imports; then
  echo "It is kept from an earlier build"
else
  bazelisk shutdown # it takes memory that this build needs
  image_for_arm64
  mkdir -p $kept
  install build/stage2/{image,antt.shims,rattle.imports} $kept
fi
install $kept/image build/image

echo "== the compiler for ARM64 that runs there"
compiler build/whole
sha256sum build/image build/whole* # and not build/rattle, since tools/ci/ready.py takes that for the compiler of the run
