#!/bin/bash
# Where the time of a process goes: syntax, names and MIR of core, each kind of step under perf, then batches side by side.
source trial/prepare.sh
# With ANTT_HUGE set, this antt takes huge pages if the system gives them.
sed -i 's/^    antt_process_sys::no_huge_pages();/    if std::env::var_os("ANTT_HUGE").is_none() { antt_process_sys::no_huge_pages(); }/' ../antt/crates/antt-cli/src/lib.rs
grep -q ANTT_HUGE ../antt/crates/antt-cli/src/lib.rs
stage_0 --config profile.release.lto=false --config profile.release.codegen-units=16
timed_antt

mkdir -p build/trial/app
echo 'fn main() -> u8 { 7 }' > build/trial/app/main.rt
printf '%s\n' "core $PWD/library/core/src/lib.rt" "app $PWD/build/trial/app/main.rt" > build/trial/crates
stage0=$PWD/reference/stage0/stage0.sh
sed 's|^done . each translate$|done > batches; return 0|; s|\$(realpath "\$0")|'"$stage0"'|' "$stage0" > build/trial/part.sh
grep -q 'return 0' build/trial/part.sh
export WORK=$PWD/build/trial/work JOBS=4
export PERF_NAMES='^(Theorem|(Step)?Syntax10[0-2]_core|Step(Part|Imported|Crate|Ends).*)$'
date +%T
source build/trial/part.sh --unproved build/trial/crates build/trial/program
date +%T
wc -l batches
report

echo "== batches of MIR one at a time, under perf"
export PERF_NAMES='^StepMir'
awk 'NR % 40 == 20' batches > some
while read -r start end name; do translate "$start" "$end" "$name"; done < some
report

echo "== nothing to compute: what loading takes at least"
export PERF_NAMES='^StepNothing'
for n in 1 2 3; do echo Seen_core.count | evaluate "Nothing$n" ℕ Seen_core; done
report | grep Nothing

echo "== the same batches with 1 to 4 at once"
export PERF_NAMES='^$'
awk 'NR % 13 == 5' batches | head -n 48 > sample
for JOBS in 4 3 2 1; do
  export JOBS
  while read -r start _; do rm -f "Mir$start" "src/Mir$start.antt" "src/StepMir$start.antt"; done < sample
  cp -a "$ANTT_CACHE_DIR" "$ANTT_CACHE_DIR.kept"
  USAGE=$OUT/usage-$JOBS.txt
  began=$(date +%s.%N)
  each translate < sample
  echo "JOBS=$JOBS: $(echo "$(date +%s.%N) - $began" | bc) s on the clock"
  python3 -I "$TRIAL/usage.py" "$USAGE" | tail -n 2
  rm -rf "$ANTT_CACHE_DIR" && mv "$ANTT_CACHE_DIR.kept" "$ANTT_CACHE_DIR"
done
echo "== the same with huge pages"
cat /sys/kernel/mm/transparent_hugepage/{enabled,defrag}
export JOBS=3
for huge in no yes no yes; do
  [ $huge = yes ] && { echo always | sudo tee /sys/kernel/mm/transparent_hugepage/enabled > /dev/null; export ANTT_HUGE=1; } || unset ANTT_HUGE
  while read -r start _; do rm -f "Mir$start" "src/Mir$start.antt" "src/StepMir$start.antt"; done < sample
  USAGE=$OUT/usage-huge-$huge.txt
  began=$(date +%s.%N)
  each translate < sample
  echo "huge pages: $huge: $(echo "$(date +%s.%N) - $began" | bc) s on the clock"
  python3 -I "$TRIAL/usage.py" "$USAGE" | tail -n 2
done
cat errors || true

cd "$PERF_DIR"
for kind in 'check.Theorem' 'nf.StepSyntax' 'check.Syntax' 'nf.StepPart' 'nf.StepImported_core' 'nf.StepCrate_core' 'nf.StepEnds' 'nf.StepMir' 'nf.StepNothing'; do
  ls "$kind"*.data > /dev/null 2>&1 || continue
  python3 -I "$TRIAL/profile.py" "$PERF" "$kind"*.data > "$OUT/profile-$kind.txt" 2>&1 || true
  echo "######## $kind"
  head -n 60 "$OUT/profile-$kind.txt"
done
du -sh "$PERF_DIR" "$ANTT_CACHE_DIR"
rm -rf "$PERF_DIR"
