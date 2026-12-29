#!/bin/bash
# old-seed.sh CHECKOUT COMPILER OUT: the stage 1 that a build from nothing of CHECKOUT ends with. Any correct compiler gets there
# in two steps: what it makes behaves as CHECKOUT's sources say, so what that makes in turn has the bytes that every stage 1 of
# these sources makes. The third step has to repeat them.
set -euo pipefail
from=$(realpath "$2") out=$(realpath -m "$3")
cd "$1/rattle"
source bootstrap/steps.sh
export ANTT_CACHE_DIR=$PWD/build/antt-cache
# Two of the small compiler's crates are generated, and one of those by antt.
(cd ../antt && rustup toolchain install && rustup target add "$musl")
build_antt --config profile.release.opt-level=0 --config profile.release.lto=false --config profile.release.codegen-units=16
generate_sources
bootstrap/mounts/generate.sh
for step in 1 2 3; do
  rm -rf "build/seed$step"
  mkdir -p "build/seed$step"
  compile "$from" "build/seed$step" compiler/cli/bootstrap
  link "$from" "build/seed$step" bootstrap
  sha256sum "build/seed$step/bootstrap"
  from=$PWD/build/seed$step/bootstrap
done
cmp build/seed2/bootstrap build/seed3/bootstrap
cp build/seed2/bootstrap "$out"
