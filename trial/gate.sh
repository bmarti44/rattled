#!/usr/bin/env bash
# gate.sh gate K      the gate's part K, with the unit tests and the two largest oracles in pieces
# gate.sh level3 K    the test programs at opt-level 3 with the same checks and no incremental cache, and share K of 2 of them
# gate.sh build N     only the build, at opt-level N and with no incremental cache
set -euo pipefail
PATH=$(echo /opt/hostedtoolcache/Python/3.13.*/x64/bin):$PATH # one of the gate's checks needs this version's Unicode
export CARGO_UNSTABLE_SECTION_TIMINGS=true # in cargo's report: how long each crate took in the front end, in LLVM and in the linker
root=$PWD
mkdir -p kept
(cd antt && rustup toolchain install)
if [[ $1 == gate ]]; then
  status=0
  tools/ci/measure.py "antt-$2" antt/devloop.sh --part="$2" 2>&1 | tee "kept/log" || status=$?
  # (part 3 builds no test programs, so it has no report of cargo's)
  for file in "antt-$2.json" ~/.cache/antt-devloop/*/{times.tsv,account.json,target/cargo-timings/cargo-timing.html}; do
    cp "$file" kept || true
  done
  exit "$status"
fi

work=$HOME/.cache/antt-trial
export CARGO_TARGET_DIR=$work/target CARGO_BUILD_BUILD_DIR=$work/build ANTT_CACHE_DIR=$work/antt-cache CARGO_INCREMENTAL=0
[[ $1 == level3 ]] && level=3 || level=$2
export CARGO_PROFILE_DEV_OPT_LEVEL=$level
mkdir -p "$work"
cd antt
tests=tools/par-tests
began=$SECONDS
python3 $tests/par_tests.py build "$work/programs.json" --times "$root/kept/times.tsv" -- --workspace
echo "BUILD level $level took $((SECONDS - began)) s"
cp "$CARGO_TARGET_DIR/cargo-timings/cargo-timing.html" "$root/kept"
du -sh "$work"/*
if [[ $1 == level3 ]]; then
  status=0
  python3 $tests/par_tests.py run "$work/programs.json" --times "$root/kept/times.tsv" \
    --ignored $tests/landing-skip-tests.txt --share "$2/2" --account "$root/kept/account.json" > "$root/kept/log" 2>&1 || status=$?
  grep -A 20 'failures:$\|^TEST PROGRAMS FAILED' "$root/kept/log" | tail -n 200 || true
  tail -n 8 "$root/kept/log"
fi
python3 $tests/times.py "$root/kept/times.tsv" --rows 60
# What it would cost to hand the programs to another job.
began=$SECONDS
python3 -c 'import json, sys; print("\n".join(p["program"] for p in json.load(open(sys.argv[1]))))' "$work/programs.json" |
  tar -cPf - -T - | zstd -T0 --long=27 -q -o "$work/programs.tar.zst"
echo "PACKED in $((SECONDS - began)) s: $(stat -c %s "$work/programs.tar.zst") bytes"
exit "${status:-0}"
