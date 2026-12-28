#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Runs the tests of foreign.txt on macOS. Only Apple's linker can make a program's library, so there are two parts:
#
#   foreign.sh build FOLDER   on Linux, with a build/rattle that writes programs for macOS. It puts each test there, with
#                             the source of its program's shims and the arguments for the linker.
#   foreign.sh run FOLDER     on one of GitHub's Macs. It makes each program's library beside it, and runs the test.

set -euo pipefail
part=$1
if [ "$part" = run ] && [ "${GITHUB_ACTIONS:-}" != true ]; then
  echo "error: this tests macOS itself with code from a port, so it runs only on GitHub's Macs, by the workflow macos.yml" >&2
  exit 1
fi
mkdir -p "$2"
folder=$(cd "$2" && pwd)
cd "$(dirname "$0")/../../.."

tests() {
  grep '^//' targets/aarch64-macos/tests/foreign.txt
}

build() {
  local options=(--noshow_progress --define=target=aarch64-macos --define=library=macos) targets=() test program variant
  for test in $(tests); do
    program=${test%_test}
    targets+=("$test" "$program.baseline_test" "$program.imports" "$program.baseline.imports" "$program.shims")
  done
  bazelisk build "${options[@]}" "${targets[@]}"

  if bazelisk build "${options[@]}" //tests/ffi/called 2> "$folder/said"; then
    echo "error: //tests/ffi/called can be built now, so correct foreign.txt"
    exit 1
  fi
  grep -F "by its name on this target" "$folder/said" || { cat "$folder/said"; exit 1; }

  for test in $(tests); do
    program=${test#//} program=${program%_test}
    for variant in "$program" "$program.baseline"; do
      local from=bazel-bin/${variant/://} to=$folder/${variant/://}
      mkdir -p "$to"
      cp -RL "$from"_test.sh.runfiles/_main "$to/test"
      cp -L "$from.imports.o" "$to/imports"
      cp -L "bazel-bin/${program/://}.shims.rs" "$to/shims.rs"
    done
  done
}

# make_library SOURCES FOLDER NAME OUTPUT. Makes the library of the program NAME, whose shims are in FOLDER.
make_library() {
  local options=(-C "link-arg=@$2/imports" -C "link-arg=$folder/libprobes.a") source
  local sources=("$1/$3.c")
  [ -f "${sources[0]}" ] || sources=("$1"/*.c)
  for source in "${sources[@]}"; do
    [ -f "$source" ] || continue
    # (the definitions are for <ucontext.h>)
    clang -O2 -D_XOPEN_SOURCE -D_DARWIN_C_SOURCE -Wno-deprecated-declarations -c "$source" -o "$2/$(basename "$source").o"
    options+=(-C "link-arg=$2/$(basename "$source").o")
  done
  for source in "$1"/*.rs; do
    [ -f "$source" ] || continue
    rustc --edition 2024 -O --crate-type rlib --out-dir "$2" "$source"
    options+=(-L "$2" --extern "$(basename "$source" .rs)")
  done
  rustc --edition 2024 -O --crate-type cdylib --crate-name shims "${options[@]}" -o "$4" "$2/shims.rs"
}

run() {
  export MACOSX_DEPLOYMENT_TARGET=15.0
  chmod -R u+rwx "$folder" # an artifact doesn't keep that
  clang -O2 -c tests/ffi/probes/probes.c -o "$folder/probes.o" # which some programs call
  ar rcs "$folder/libprobes.a" "$folder/probes.o"

  local test program variant wrong=0
  for test in $(tests); do
    program=${test#//} program=${program%_test}
    for variant in "$program" "$program.baseline"; do
      local path=${variant/://} at=$folder/${variant/://} said
      said=$(mktemp -d)
      if make_library "${program%:*}" "$at" "${program#*:}" "$at/test/${program/://}.dylib" &&
        (cd "$at/test" && TEST_TMPDIR=$said perl -e 'alarm 120; exec @ARGV' "./${path}_test.sh" < /dev/null); then
        echo "PASS //${variant}_test"
      else
        cat "$said"/*
        echo "FAIL //${variant}_test"
        wrong=1
      fi
    done
  done

  # Whoever moves a program without its library should learn that from macOS.
  local alone status=0
  alone=$(mktemp -d)
  cp "$folder/tests/ffi/exit/exit/test/tests/ffi/exit/exit" "$alone/moved"
  "$alone/moved" > "$alone/said" 2>&1 || status=$?
  if [ $status = 134 ] && grep -F "Library not loaded: @loader_path/exit.dylib" "$alone/said"; then
    echo "PASS a program without its library doesn't start"
  else
    cat "$alone/said"
    echo "FAIL a program without its library ended with $status"
    wrong=1
  fi
  return $wrong
}

case $part in
  build | run) "$part" ;;
  *) echo "error: the part is build or run"; exit 2 ;;
esac
