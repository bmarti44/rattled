#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Throwaway. On ARM64: runs the whole compiler on a program, and has it compile itself.
set -uo pipefail
cd "$(dirname "$0")/../rattle"
uname -rm; getconf PAGESIZE; free -g
chmod +x ../whole/rattle
../whole/rattle --version
JOBS=3 ../trial/replay.py check ../whole
status=$?
echo "== a program, by the compiler that ARM64 has just built"
mkdir -p build/said
bin=$(ls -d bazel-out/*/bin)
for c in core os access heap global alloc std; do cp $bin/library/$c/$c.rto $bin/library/$c/$c.rts; done
for level in "" --baseline -O3; do
  build/linked/rattle build --unproved $level --crate-name hello --output build/said/hello \
    --library-crates core,os,access,heap,global,alloc,std \
    $(for c in core os access heap global alloc std; do echo $c=$bin/library/$c/$c.rti; done) \
    hello=tests/programs/hello/src/main.rt,core,std && build/said/hello
  echo "status $? $level"
done
exit $status
