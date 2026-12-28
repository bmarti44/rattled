#!/bin/bash
# How soon antt can print the one table that a build from the seed needs from it, and where that time goes.
set -uo pipefail
top=$PWD
cd patched/rattle
source bootstrap/steps.sh
TIMEFORMAT='TIME %R s on the clock, %U s of user, %S s of system'
folder=$(cd ../antt && pwd -P) lock=$PWD/build/cargo/antt/Cargo.lock
export ANTT_HUGE_PAGES=1

echo "#### the other parts of stage 0"
echo "hash_logic:"; time hash_logic > /dev/null
echo "hash_compiler:"; time hash_compiler > /dev/null
rm -rf build/mounts build/x86-model
echo "mounts:"; time bootstrap/mounts/generate.sh

variant() { # LABEL OPTION..
  local label=$1 target=$top/target-$1
  shift
  echo
  echo "#### antt $label: $*"
  time (cd "$folder" && cargo build --release --package antt --target $musl -Z trim-paths --config 'profile.release.trim-paths="all"' \
    --config "resolver.lockfile-path='$lock'" --config "patch.crates-io.mimalloc.path='$folder/target/for-antt'" \
    --config profile.release.lto=false --config profile.release.codegen-units=16 --timings --target-dir "$target" "$@") 2>&1 | grep -E 'Finished|error|warning' | tail -3
  python3 -I ../trial/units.py "$target"/cargo-timings/cargo-timing.html || true
  antt=$target/$musl/release/antt
  echo "its table:"
  for i in 1 2; do time "$antt" nf --whole --no-cache compiler/backend/abi/tables/assembly/src/Print.antt text 2> /dev/null | sha256sum; done
}

variant plain --config profile.release.opt-level=0
if [ -n "${PERF:-}" ]; then
  "$PERF" record -q -e cpu-clock -F 499 -o "$top/perf.data" -- "$antt" nf --whole --no-cache compiler/backend/abi/tables/assembly/src/Print.antt text > /dev/null 2>&1
  "$PERF" report -i "$top/perf.data" --stdio --no-children -g none --percent-limit 0 --sort symbol 2> /dev/null | grep -v '^#' | grep . > "$top/perf.txt"
  head -40 "$top/perf.txt" | cut -c1-180
  python3 -I ../trial/by_crate.py "$top/perf.txt" | tee "$top/hot.txt"
fi
# The crates that the table spends its time in, but for the one that takes longest to build.
hot=()
for crate in $(grep -oE '\bantt_[a-z_]+ [0-9]+%' "$top/hot.txt" 2> /dev/null | awk '$2 + 0 >= 3 { print $1 }' | tr _ - | grep -vx antt-elab); do
  hot+=(--config "profile.release.package.$crate.opt-level=3")
done
RUSTFLAGS="$RUSTFLAGS -Zthreads=4" variant threads --config profile.release.opt-level=0
variant hot --config profile.release.opt-level=0 "${hot[@]}"
RUSTFLAGS="$RUSTFLAGS -Zthreads=4" variant hot-threads --config profile.release.opt-level=0 "${hot[@]}"
