#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Makes the whole compiler that runs on macOS. No theorem covers it. Only Apple's linker can make its library, so there
# are two parts. A third makes the compilers for macOS that run on Linux, as ../../../verdict.sh takes them:
#
#   whole.sh linux     on Linux, with our own build/rattle for x86-64. Afterwards build/rattle is one for macOS, and so is
#                      build/rattle.ordered, whose programs load in order, which the proof about threads needs.
#   whole.sh build     on Linux, with a build/rattle that writes programs for macOS. It leaves these in build/whole:
#                        rattle          the compiler, which loads the library beside it
#                        rattle.imports  the arguments for the linker
#                        antt.shims      the source of the functions that the compiler calls
#   whole.sh library   on a Mac, with that folder. Cargo builds the prover as the library, and then build/rattle and
#                      build/rattle.dylib are the compiler, with which Bazel works on that Mac.

set -euo pipefail
part=$1
cd "$(dirname "$0")/../../.."

linux() {
  local whole=//targets/aarch64-linux/tests:rattle.whole made=bazel-bin/targets/aarch64-linux/tests/rattle.whole
  local build=(bazelisk build --noshow_progress --norun_validations --define=target=aarch64-macos)
  "${build[@]}" //compiler/cli/rattle:rattle_image
  install bazel-bin/compiler/cli/rattle/rattle_image build/image
  "${build[@]}" "$whole"
  install "$made" build/rattle.new
  "${build[@]}" --define=loads=ordered "$whole"
  install "$made" build/rattle.ordered
  mv build/rattle.new build/rattle # last, since it is what builds the other one
}

build() {
  bazelisk build --noshow_progress --norun_validations --define=target=aarch64-macos --define=library=macos \
    //targets/aarch64-linux/tests:rattle.whole //compiler/cli/rattle:rattle.imports //compiler/antt:antt.shims
  mkdir -p build/whole
  cp -Lf bazel-bin/targets/aarch64-linux/tests/rattle.whole build/whole/rattle
  cp -Lf bazel-bin/compiler/cli/rattle/rattle.imports.o build/whole/rattle.imports
  cp -Lf bazel-bin/compiler/antt/antt.shims.rs build/whole/antt.shims
}

# As build_image in ../../../bootstrap/steps.sh, but with Apple's linker.
library() {
  set +u # steps.sh is written without it
  source bootstrap/steps.sh
  local target=aarch64-apple-darwin at=$PWD/$workspace
  lay_out_image
  cp build/whole/{antt.shims,rattle.imports} "$at"
  (
    cd ../antt # its toolchain
    rustup toolchain install
    cargo fetch --manifest-path "$at/Cargo.toml" --target $target
    env -i PATH="$PATH" HOME="$HOME" ${CARGO_HOME:+"CARGO_HOME=$CARGO_HOME"} ${RUSTUP_HOME:+"RUSTUP_HOME=$RUSTUP_HOME"} \
      RUSTFLAGS="$RUSTFLAGS" MACOSX_DEPLOYMENT_TARGET=15.0 \
      cargo rustc --release --offline --target $target --target-dir "$CARGO_TARGET_DIR" --manifest-path "$at/Cargo.toml" \
      --example rattle -- "-Clink-arg=@$at/rattle.imports" -Clink-arg=-Wl,-install_name,@rpath/rattle.dylib
  )
  require_same_crates "$at/Cargo.lock"
  install "build/cargo/$target/release/examples/librattle.dylib" build/rattle.dylib
  install build/whole/rattle build/rattle
  shasum -a 256 build/rattle build/rattle.dylib
}

case $part in
  linux | build | library) "$part" ;;
  *) echo "error: the part is linux, build or library"; exit 2 ;;
esac
