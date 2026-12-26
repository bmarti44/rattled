#!/bin/bash
# Time and memory of AnTT with and without huge pages, alternating on one machine.
set -euo pipefail
export TRIAL=$PWD/trial OUT=$PWD/out
export PERF= PERF_DIR=$OUT/perf USAGE=$OUT/usage.txt
mkdir -p "$PERF_DIR"
cd rattle
source bootstrap/steps.sh
mkdir -p build/stage1 build/trial
export ANTT_CACHE_DIR=$PWD/build/stage1/antt-cache
thp=/sys/kernel/mm/transparent_hugepage
echo "GitHub's machine has:"; cat $thp/{enabled,defrag}; uname -r

# arm off|on|unasked: today's form, the new one, and the new one where the system is left as it is
arm() {
  case $1 in
    off) echo madvise | sudo tee $thp/enabled > /dev/null; unset ANTT_HUGE_PAGES ;;
    on) echo always | sudo tee $thp/enabled > /dev/null; export ANTT_HUGE_PAGES=1 ;;
    unasked) echo madvise | sudo tee $thp/enabled > /dev/null; export ANTT_HUGE_PAGES=1 ;;
  esac
}
counters() { awk '/^(thp_fault_alloc|thp_fault_fallback|compact_stall|compact_fail|pswpout) / { printf "%s ", $2 }' /proc/vmstat; }

# measured NAME ARM COMMAND...: time, processor time and the machine's memory
measured() {
  local name=$1 arm=$2 began before after sampler
  shift 2
  arm "$arm"
  export USAGE=$OUT/usage-$name-$arm.txt
  : > "$USAGE"
  sync
  python3 -I "$TRIAL/sample.py" "$OUT/sample.json" & sampler=$!
  before=$(counters) began=$(date +%s.%N)
  "$@"
  after=$(date +%s.%N)
  kill -TERM $sampler; wait $sampler || true
  python3 -I "$TRIAL/row.py" "$name" "$arm" "$(echo "$after - $began" | bc)" "$USAGE" "$OUT/sample.json" "$before" "$(counters)" | tee -a "$OUT/rows.txt"
}

(cd ../antt && rustup toolchain install > /dev/null 2>&1 && rustup target add "$musl" > /dev/null 2>&1 && cargo fetch --locked > /dev/null 2>&1)
quick=(--config profile.release.lto=false --config profile.release.codegen-units=16)
cargo_builds() { rm -rf build/cargo ../antt/target; build_antt "${quick[@]}" 2>&1 | tail -n 1; sha256sum build/cargo/release/antt; }
measured cargo on cargo_builds
measured cargo off cargo_builds
arm off
generate_sources
bootstrap/mounts/generate.sh
export REAL_ANTT=$PWD/build/cargo/release/antt ANTT=$TRIAL/antt-timed

mkdir -p build/trial/app
echo 'fn main() -> u8 { 7 }' > build/trial/app/main.rt
printf '%s\n' "core $PWD/library/core/src/lib.rt" "app $PWD/build/trial/app/main.rt" > build/trial/crates
stage0=$PWD/reference/stage0/stage0.sh
sed 's|^done . each translate$|done > batches; return 0|; s|\$(realpath "\$0")|'"$stage0"'|' "$stage0" > build/trial/part.sh
grep -q 'return 0' build/trial/part.sh
export WORK=$PWD/build/trial/work JOBS=3
date +%T
source build/trial/part.sh --unproved build/trial/crates build/trial/program
date +%T
awk 'NR % 13 == 5' batches | head -n 48 > sample
each translate < sample # so that every step's module is there, and cached
cut -d' ' -f1 sample | sed 's/^/StepMir/' > small
limits=(--step-limit 400000000000 --memory-limit 256GiB)

nf() { mkdir -p "$OUT/printed/$3"; "$ANTT" nf --whole --step-limit 400000000000 --memory-limit 256GiB ${2:+--process-memory $2} "src/$1.antt" value > "$OUT/printed/$3/$1"; }
export -f nf
batches() { xargs -a small -P 3 -I {} bash -c "nf {} 4GiB $1"; }
alone() { nf StepImported_core "" "$1-alone"; }
three() { local pids=() n; for n in 1 2 3; do nf StepImported_core "" "$1-$n" & pids+=($!); done; for n in "${pids[@]}"; do wait "$n"; done; }
proof() { "$ANTT" check --no-cache "${limits[@]}" "$here/../../bootstrap/proof/src/Theorem.antt" > "$OUT/printed/theorem-$1" 2>&1; }
warm() { local n; for n in 1 2 3 4 5; do "$ANTT" check "${limits[@]}" "$here/../../bootstrap/proof/src/Theorem.antt" > "$OUT/printed/warm-$1" 2>&1; done; }
mkdir -p "$OUT/printed"

for round in 1 2 3; do for a in off on; do measured batches $a batches $a; done; done
measured batches unasked batches unasked
for round in 1 2; do
  for a in off on; do
    measured alone $a alone $a
    measured three $a three $a
    measured proof $a proof $a
    measured warm $a warm $a
  done
done

echo "== with a page cache that fills the memory"
fill() { sudo cat /mnt/more-swap > /dev/null; grep -E '^(MemFree|Cached)' /proc/meminfo; grep Normal /proc/buddyinfo; }
for round in 1 2; do for a in off on; do fill; measured batches-full $a batches $a; done; done
for a in off on; do fill; measured three-full $a three $a; done

echo "== the same results?"
cd "$OUT/printed"
for a in on unasked; do diff -r off $a && echo "the batches print the same: off, $a, $(ls off | wc -l) files"; done
sha256sum {off,on}-{alone,1,2,3}/* theorem-* warm-*
