#!/bin/bash
# run.sh NAME CHECKOUT COMPILER: a build from this compiler by the checkout's scripts, with a line for each of the compiler's
# processes and a sample of all others each second. It keeps what it made as compilers/NAME.
set -euo pipefail
top=$PWD given=$(realpath "$3")
grep -m1 'model name' /proc/cpuinfo
rm -rf "$2/rattle/build"
mkdir -p compilers
python3 -I src/trial/sample.py "out/$1.samples" &
sampler=$!
trap 'kill $sampler' EXIT
export RUN_UNDER=$top/bin/trace TRACE=$top/out/$1.trace
src/tools/ci/measure.py "$1" "$2/rattle/bootstrap.sh" "$given" 2>&1 | python3 -I src/trial/stamp.py "out/$1.log"
cd "$2/rattle/build"
sha256sum rattle stage1/bootstrap stage2/{antt.shims,rattle.imports} stage3/rattle
cp rattle "$top/compilers/$1"
mkdir -p "$top/files/$1"
cp stage2/{antt.shims,rattle.imports} "$top/files/$1"
