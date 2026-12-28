#!/bin/bash
# How antt finds the symbols under which a normal form unfolds: as it is, by the same walk with a bit for each term, and
# over what each item mentions. On every 28th step of a whole stage 1 that run 52391472842 kept, three at once as there.
# One program has all three ways. It takes the kept build's checked files as its own ($ANTT_TRIAL_STAMP).
source trial/common.sh
use off
stamp=$("$REAL_ANTT" --version | sed -E 's/.*\(build (.*)\)$/\1/')
say "$(grep -m1 'model name' /proc/cpuinfo); the kept build is $stamp"
export programs=$PWD/build/trial/programs ANTT_TRIAL_STAMP=$stamp OUT
mkdir -p "$programs"
(cd ../antt && rustup toolchain install && rustup target add "$musl") > /dev/null 2>&1

# program NAME [FLAG...]
program() (
  export RUSTFLAGS="$RUSTFLAGS -Cforce-frame-pointers=yes ${*:2}"
  time build_antt --config profile.release.lto=false --config profile.release.codegen-units=16 2>&1 | grep -E 'Finished|^error|^warning: unused' -A12
  cp build/cargo/release/antt "$programs/$1"
  "$programs/$1" --version
)

cd build/trial/off/by-antt.work
ls src | sed -n 's/^\(Step.*\)\.antt$/\1/p' | grep -v StepSurveyMain | sort > "$OUT/all-steps"
awk 'NR % 28 == 14' "$OUT/all-steps" > "$OUT/steps"
cd - > /dev/null
say "$(wc -l < "$OUT/steps") of $(wc -l < "$OUT/all-steps") steps"

step() { # PASS PROGRAM WAY STEP
  local said=/tmp/said-$BASHPID printed=/tmp/printed-$BASHPID
  ANTT_TRIAL_WALK=$3 /usr/bin/time -o "$said.time" -f "%e %U %S %M %x" "$programs/$2" nf --whole --step-limit 400000000000 \
    --memory-limit 256GiB --process-memory 13GiB "src/$4.antt" value > "$printed" 2> "$said" || true
  echo "$1 $2 $3 $4 $(tail -n 1 "$said.time") $(sha256sum < "$printed" | cut -c1-16) $(stat -c %s "$printed") $(sed -n 's/^walk .* \([0-9.]*\) s$/\1/p' "$said" | awk '{ s += $1 } END { print s + 0 }') $(sed -n 's/^walk [a-z]*: \(.*\), \([0-9]*\) symbols.*/\1 \2/p' "$said" | tail -n 1 | tr ' ' '_')" >> "$OUT/times"
  rm -f "$said" "$said.time" "$printed"
}
export -f step
pass() { # NUMBER PROGRAM WAY
  (cd build/trial/off/by-antt.work && time xargs -a "$OUT/steps" -P 3 -I {} bash -euo pipefail -c "step $1 $2 $3 {}")
  say "pass $1, $2, $3"
}

say "the program"
program plain
say "warming up"
pass 0 plain old
pass 1 plain old
pass 2 plain bits
pass 3 plain mentions
pass 4 plain mentions
pass 5 plain bits
pass 6 plain old
python3 -I "$TRIAL/walk.py" "$OUT/times"
say "the program for this machine's processor"
program native -Ctarget-cpu=native
pass 7 native mentions
pass 8 plain mentions
pass 9 native mentions
python3 -I "$TRIAL/walk.py" "$OUT/times"

if [ "${PERF:-}" ]; then
  say "what is left"
  mkdir -p "$OUT/perf"
  cd build/trial/off/by-antt.work
  for step in $(awk 'NR % 6 == 3' "$OUT/steps"); do
    ANTT_TRIAL_WALK=mentions "$PERF" record -q -e cpu-clock -F 299 -g -o "$OUT/perf/$step.data" -- "$programs/plain" nf --whole \
      --step-limit 400000000000 --memory-limit 256GiB --process-memory 13GiB "src/$step.antt" value > /dev/null 2>&1 || echo "perf failed"
  done
  python3 -I "$TRIAL/profile.py" "$PERF" "$OUT"/perf/*.data > "$OUT/profile.md" || true
  head -c 16000 "$OUT/profile.md"
  rm -rf "$OUT/perf"
fi
