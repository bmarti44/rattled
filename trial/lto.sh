#!/bin/bash
# What the optimization of AnTT itself is worth: AnTT built in four ways, and each does the same work: the theorem's check,
# syntax and names of core, and a sample of its MIR.
source trial/prepare.sh
export RUSTFLAGS=${RUSTFLAGS% -Cforce-frame-pointers=yes} PERF_NAMES='^$'
(cd ../antt && rustup toolchain install > /dev/null 2>&1 && rustup target add "$musl" > /dev/null 2>&1)
mkdir -p build/trial/app
echo 'fn main() -> u8 { 7 }' > build/trial/app/main.rt
printf '%s\n' "core $PWD/library/core/src/lib.rt" "app $PWD/build/trial/app/main.rt" > build/trial/crates
stage0=$PWD/reference/stage0/stage0.sh
sed 's|^done . each translate$|done > batches; return 0|; s|\$(realpath "\$0")|'"$stage0"'|' "$stage0" > build/trial/part.sh
grep -q 'return 0' build/trial/part.sh
rattle=$PWD
TIMEFORMAT='%R s on the clock, %U s of the processor, %S s of the system'

options() {
  case $1 in
    fat) ;;
    off) echo --config profile.release.lto=false --config profile.release.codegen-units=16 ;;
    thin) echo --config 'profile.release.lto="thin"' ;;
    thin16) echo --config 'profile.release.lto="thin"' --config profile.release.codegen-units=16 ;;
  esac
}
use() {
  export REAL_ANTT=$rattle/build/trial/$1/antt ANTT=$TRIAL/antt-timed
  export ANTT_CACHE_DIR=$rattle/build/trial/$1/cache WORK=$rattle/build/trial/$1/work
}
sample() {
  awk 'NR % 13 == 5' batches | head -n 48 > sample
  while read -r start _; do rm -f "Mir$start" "src/Mir$start.antt" "src/StepMir$start.antt"; done < sample
  export USAGE=$OUT/usage-$1-$2-$3.txt
  time JOBS=$2 each translate < sample
  python3 -I "$TRIAL/usage.py" "$USAGE" | tail -n 1
}

for variant in off fat thin16 thin; do
  echo "######## $variant"
  rm -rf build/cargo
  time build_antt $(options $variant) 2>&1 | tail -n 2
  mkdir -p "build/trial/$variant"
  cp build/cargo/release/antt "build/trial/$variant/antt"
  ls -l "build/trial/$variant/antt"
  [ -e build/mounts ] || { generate_sources; bootstrap/mounts/generate.sh; }
  use $variant
  (
    export JOBS=4 USAGE=$OUT/usage-$variant-prepare.txt
    time source build/trial/part.sh --unproved build/trial/crates build/trial/program
    python3 -I "$TRIAL/usage.py" "$USAGE"
    sample $variant 1 a
    sample $variant 3 a
  )
done
echo "######## once more"
for variant in thin fat off thin16; do
  use $variant
  (
    echo "== $variant"
    export JOBS=4 USAGE=$OUT/usage-$variant-again.txt
    sed 's/^"$ANTT" check .*Theorem.antt" > proof.log 2>&1 ||$/true ||/' build/trial/part.sh > build/trial/again.sh
    grep -q '^true ||$' build/trial/again.sh
    source build/trial/again.sh --unproved build/trial/crates build/trial/program > /dev/null 2>&1
    sample $variant 1 b
    sample $variant 3 b
  )
done
for file in "$OUT"/usage-*-prepare.txt; do echo "$file"; python3 -I "$TRIAL/usage.py" "$file"; done
