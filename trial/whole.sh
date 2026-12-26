#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Throwaway. Links the whole compiler for ARM64, on x86-64, where build/rattle writes for ARM64.
set -euo pipefail
cd "$(dirname "$0")/../rattle"
define=--define=target=aarch64-linux
build() { ../tools/ci/measure.py "$1" bazelisk build --noshow_progress --norun_validations $define "${@:2}" 2>&1 | grep -v '^  bazel-bin'; }
build crates --output_groups=code //compiler/cli/rattle:rattle.crate
build imports //compiler/cli/rattle:rattle.imports //compiler/antt:antt.shims
mkdir -p build/stage2
cp -L bazel-bin/compiler/cli/rattle/rattle.imports.o build/stage2/rattle.imports
cp -L bazel-bin/compiler/antt/antt.shims.rs build/stage2/antt.shims
readelf -hW build/stage2/rattle.imports | grep Machine
bazelisk shutdown
(
  set +u; source bootstrap/steps.sh; set -u
  host=$musl musl=aarch64-unknown-linux-musl image=build/cargo/$musl/release/image
  (cd ../antt && rustup toolchain install && rustup target add "$host" "$musl")
  lay_out_image
  (cd ../antt && cargo fetch --manifest-path "$OLDPWD/$workspace/Cargo.toml" --target "$musl" --target "$host")
  ../tools/ci/measure.py image bash -c "source bootstrap/steps.sh; musl=$musl image=$image; build_image" 2>&1 | tail -40
)
image=build/cargo/aarch64-unknown-linux-musl/release/image
file $image; ls -l $image
../trial/replay.py write $image ../whole
