#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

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
if [ ! "$given" ]; then
  given=build/stage1/by-antt
  compile_with_antt $given
  sha256sum $given
fi
too_old() {
  echo "error: the seed didn't build stage 1. It may be too old for these sources. Look for a newer one in" \
    "rattle/bootstrap/seed on main, or start from nothing, with ./bootstrap.sh and no option." >&2
}
[ ! "$seed" ] || trap too_old EXIT # and not `|| too_old`, with which a step would go on after an error inside it
compile "$given" build/stage1 compiler/cli/bootstrap
link "$given" build/stage1 bootstrap
trap - EXIT
sha256sum build/stage1/bootstrap # what a seed is

echo "Stage 2"
compile_with_prover build/stage1/bootstrap build/stage2
build_image quick
link build/stage1/bootstrap build/stage2 rattle --image $quick_image
# This takes 10 minutes, nearly all of them on one thread. The stages prove nothing, so they run with the other image meanwhile.
# Each has its own process group. Even when one compiler is busy we can stop both builds.
stages='' optimized='' interrupted=''
stop_builds() {
  trap '' INT TERM
  trap - EXIT
  local pid groups=() waiting=()
  for pid in "$stages" "$optimized"; do
    if [ -n "$pid" ] && kill -- "-$pid" 2> /dev/null; then groups+=("$pid"); fi
  done
  # A child may be finishing its own cleanup after its group leader has already ended. Give both groups five seconds.
  for _ in {1..50}; do
    waiting=()
    for pid in "${groups[@]}"; do
      if kill -0 -- "-$pid" 2> /dev/null; then waiting+=("$pid"); fi
    done
    if [ "${#waiting[@]}" = 0 ]; then break; fi
    groups=("${waiting[@]}")
    sleep 0.1
  done
  for pid in "${waiting[@]}"; do
    kill -KILL -- "-$pid" 2> /dev/null || true
  done
  wait || true
}
trap stop_builds EXIT
# A child can already be running when the signal arrives, even before the assignment of its PID.
trap 'interrupted=130' INT
trap 'interrupted=143' TERM
set -m
(set +m; build_image) &
optimized=$!
if [ -n "$interrupted" ]; then exit "$interrupted"; fi
(
  set +m
  echo "Stage 3"
  optimize build/stage2/rattle build/stage3
  link build/stage2/rattle build/stage3 rattle --image $quick_image

  echo "Stage 4"
  optimize build/stage3/rattle build/stage4 -O3 --profile compiler/cli/rattle/profile.txt
  link build/stage3/rattle build/stage4 rattle --image $quick_image

  echo "Stage 5"
  optimize build/stage4/rattle build/stage5 -O3 --profile compiler/cli/rattle/profile.txt
) &
stages=$!
set +m
trap 'exit 130' INT
trap 'exit 143' TERM
if [ -n "$interrupted" ]; then exit "$interrupted"; fi
# An unqualified wait -n can miss a job that ended before the wait. Check both, even on Bash 4.4.
while kill -0 "$stages" 2> /dev/null && kill -0 "$optimized" 2> /dev/null; do sleep 0.2; done
if ! kill -0 "$optimized" 2> /dev/null; then
  wait "$optimized"
  optimized=
fi
wait "$stages"
stages=
echo "== the last two with the optimized image"
if [ -n "$optimized" ]; then wait "$optimized"; fi
trap - EXIT INT TERM
link build/stage3/rattle build/stage4 rattle --image $image
link build/stage4/rattle build/stage5 rattle --image $image

diff --recursive --brief build/stage4 build/stage5
install build/stage5/rattle build/rattle.new
mv build/rattle.new build/rattle
echo "Stages 4 and 5 are equal. The compiler is build/rattle, and no theorem covers it."
sha256sum build/rattle
