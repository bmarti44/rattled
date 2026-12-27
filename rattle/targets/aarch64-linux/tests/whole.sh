#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Makes the whole compiler for ARM64 on x86-64, with build/rattle, which has to be ours for x86-64. No theorem covers it.
#
#   build/rattle    is another one afterwards. It runs on x86-64 too, and writes programs for ARM64.
#   build/whole     runs on ARM64. The one before has built it.
#   build/image     is the prover with musl for ARM64, which is in that one. Cargo builds it.
#
# On ARM64, with build/whole as build/rattle and with the same build/image, Bazel builds the target `rattle.whole` again.

set -euo pipefail
cd "$(dirname "$0")/../../.."

build() {
  bazelisk build --noshow_progress --norun_validations --define=target=aarch64-linux "$@"
}

echo "== the compiler for ARM64 that runs here"
build //compiler/cli/rattle:rattle_image
install bazel-bin/compiler/cli/rattle/rattle_image build/image
build //targets/aarch64-linux/tests:rattle.whole
install bazel-bin/targets/aarch64-linux/tests/rattle.whole build/rattle

echo "== its image for ARM64"
build //compiler/cli/rattle:rattle.imports //compiler/antt:antt.shims
mkdir -p build/stage2
cp -Lf bazel-bin/compiler/cli/rattle/rattle.imports.o build/stage2/rattle.imports
cp -Lf bazel-bin/compiler/antt/antt.shims.rs build/stage2/antt.shims
bazelisk shutdown # it takes memory that the prover's build needs

# As in ../../../bootstrap.sh, but for the target.
(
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
  install "build/cargo/$musl/release/image" build/image
)

echo "== the compiler for ARM64 that runs there"
build //targets/aarch64-linux/tests:rattle.whole
install bazel-bin/targets/aarch64-linux/tests/rattle.whole build/whole
sha256sum build/image build/whole # and not build/rattle, since tools/ci/ready.py takes that for the compiler of the run
