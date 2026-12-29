#!/usr/bin/env bash
# A trial. BASE is batch 29, HEAD_ the commit under test.
set -uo pipefail
repo=$1
cd "$repo/rattle"
BASE=$(git rev-parse HEAD~2) HEAD_=$(git rev-parse HEAD~1) # without order 15 and with it
out=/tmp/out
mkdir -p $out
options=(--noshow_progress)
[ ! -f build/antt ] || options+=(--//bazel:antt=//:build/antt)
[ ! -d build/checked ] || options+=(--define=checked=keep)
echo "PROCESSOR $(lscpu | sed -n 's/^Model name: *//p'), $(nproc)"
sudo sysctl --quiet --write kernel.core_pattern=core

side() { # base|head: the sources of that side
  local commit=$HEAD_
  [ "$1" = head ] || commit=$BASE
  git checkout -q "$commit" -- . || exit 1
}
cpu() { awk '/^cpu /{print ($2+$3+$4)/100}' /proc/stat; }
# timed NAME COMMAND...: clock and processor seconds of the whole machine
timed() {
  local name=$1 before start status=0
  shift
  before=$(cpu) start=$(date +%s.%N)
  "$@" > $out/last.log 2>&1 || status=$?
  echo "TIMED $name: status $status, clock $(echo "$(date +%s.%N) - $start" | bc | cut -c1-7) s, processor $(echo "$(cpu) - $before" | bc) s" | tee -a $out/times.txt
  [ $status = 0 ] || tail -40 $out/last.log
  return $status
}
run_test() { bazelisk test "${options[@]}" --nocache_test_results "$@"; }
# fails NAME WORDS TARGET: with a planted fault the test has to fail, and its log to say WORDS
fails() {
  if run_test "$3" > $out/planted.log 2>&1; then echo "PLANTED $1: NOT NOTICED"; return; fi
  if grep -aqE -- "$2" $out/planted.log; then echo "PLANTED $1: noticed: $(grep -aE -m 2 -- "$2" $out/planted.log | cut -c1-250 | tr '\n' ' ')"
  else echo "PLANTED $1: FAILED FOR ANOTHER REASON"; tail -30 $out/planted.log; fi
}
