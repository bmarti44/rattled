#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Trial by the Rattled project. Run only stages 0 and 1, with a timer.

# Builds the compiler, as build/rattle.
#
#   Stage 0 is antt, which Cargo builds.
#   Stage 1 is a slow compiler with no prover, which antt builds with the reference and a proved backend.
#   It then compiles itself once, since that takes less time than it saves in stage 2.
#   Stage 2 is the whole compiler, which stage 1 builds.
#   Stage 3 is a dev build of the same, which stage 2 builds. It is fast enough to run O3.
#   Stage 4 is the same at O3, which stage 3 builds. A checked-in profile guides it; nothing is measured.
#   Stage 5 is that again, which stage 4 builds. The two have to be equal, byte for byte.
#
# Given a compiler, as in `./bootstrap.sh build/rattle`, it has that build stage 1, which is much faster.
# That compiler is then trusted, and no stage has a theorem. `./bootstrap.sh --seed` does the same with the one that
# bootstrap/seed pins, a stage 1 that was built from nothing.
# Changed by the Rattled project: a wrong argument is refused before the old build is removed,
# build/rattle stays until the new one is complete, antt may take huge pages, and stage 1 compiles itself.

set -euo pipefail

seed=
if [ "$*" = --seed ]; then
  seed=yes
  set -- "$(dirname "$0")/build/seed"
  "$(dirname "$0")/bootstrap/seed.sh" "$1"
fi
given=${1:+$(realpath -- "$1")}
if [ $# -gt 1 ] || { [ $# = 1 ] && [[ ! -f $given || ! -x $given ]]; }; then
  echo "usage: $0 [--seed | COMPILER], where COMPILER is an executable file" >&2
  exit 2
fi
cd "$(dirname "$0")"
if [[ $given = "$(realpath -m build)"/stage[1-5]/* ]]; then
  echo "error: a build empties the folders of its stages, so first copy $given to another place" >&2
  exit 2
fi
source bootstrap/steps.sh

if [ "$given" ]; then
  echo "This build starts from ${seed:+the seed, }$given, and trusts it. Its SHA-256 is $(sha256sum < "$given" | cut -d ' ' -f 1)."
else
  echo "This build starts from nothing, and trusts no earlier compiler."
fi

rm -rf build/stage{1..5}
mkdir -p build/stage{1..5}

# antt trusts its cache, and two builds that share one overwrite each other's modules.
export ANTT_CACHE_DIR=$PWD/build/stage1/antt-cache
# Each of its thousands of processes fills fresh memory, which is faster in huge pages, where the system gives them unasked.
export ANTT_HUGE_PAGES=1

echo "Stage 0"
# Optimizing antt at link time takes longer than it saves in stage 1. With a compiler given, antt has next to nothing to do,
# so what counts is only how soon it is built.
build_antt --config profile.release.lto=false --config profile.release.codegen-units=16 ${given:+--config profile.release.opt-level=0}
generate_sources
bootstrap/mounts/generate.sh

echo "Stage 1"
export TIME="/usr/bin/time -f TRIAL/%e/%U/%S/%M"
if [ ! "$given" ]; then
  given=build/stage1/by-antt
  compile_with_antt $given
  sha256sum $given
fi
