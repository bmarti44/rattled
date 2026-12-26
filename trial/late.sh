#!/bin/bash
# Huge pages late in stage 1, with all names there, and in the stages that no AnTT runs in.
set -euo pipefail
export TRIAL=$PWD/trial OUT=$PWD/out
export PERF= PERF_DIR=$OUT/perf USAGE=$OUT/usage.txt
mkdir -p "$PERF_DIR" "$OUT/printed"
tar --zstd -xf names/state.tar.zst -C rattle
rm names/state.tar.zst
cd rattle
source bootstrap/steps.sh
source "$TRIAL/measured.sh"
(cd ../antt && rustup toolchain install > /dev/null 2>&1 && rustup target add "$musl" > /dev/null 2>&1)
arm off
build_antt --config profile.release.lto=false --config profile.release.codegen-units=16 2>&1 | tail -n 1
export ANTT_CACHE_DIR=$PWD/build/stage1/antt-cache
generate_sources
bootstrap/mounts/generate.sh
export REAL_ANTT=$PWD/build/cargo/release/antt ANTT=$TRIAL/antt-timed JOBS=3
manifest=$PWD/build/stage1/bootstrap.crates stage0=$PWD/reference/stage0/stage0.sh root=$PWD
cd build/stage1/bootstrap.work
ls | wc -l; du -sh .
export imports=$root/reference/stage0/imports
source "$root/bootstrap/modules.sh"
crates=($(awk '{ print "Crate_" $1 }' "$manifest"))
sed -n '/^cuts=/,/| each translate$/p' "$stage0" | sed 's/^done | each translate$/done > batches/' > "$TRIAL/batches.sh"
grep -q '> batches' "$TRIAL/batches.sh"
source "$TRIAL/batches.sh"
wc -l batches
awk 'NR > 1500 && NR % 40 == 7' batches > sample
while read -r start end name; do echo "translate_batch Seen_$name $start $end" | define "StepMir$start" Translated "Seen_$name"; echo "StepMir$start"; done < sample > small
wc -l small

nf() { mkdir -p "$OUT/printed/$3"; "$ANTT" nf --whole --step-limit 400000000000 --memory-limit 256GiB ${2:+--process-memory $2} "src/$1.antt" value > "$OUT/printed/$3/$1"; }
export -f nf
batches() { xargs -a small -P 3 -I {} bash -c "nf {} $2 $1"; }
largest() { nf StepEnds "" "$1-largest"; }
date +%T
"$ANTT" check --step-limit 400000000000 "src/$(head -n 1 small).antt"
date +%T
measured prime off nf "$(head -n 1 small)" "" first # another build of AnTT made the cache, so this one fills its own
measured first off batches first 12GiB
date +%T
measured largest-first off largest first
for round in 1 2 3; do for a in off on; do measured batches $a batches $a 4GiB; done; done
for round in 1 2; do for a in off on; do measured largest $a largest $a; done; done

echo "== stages without AnTT"
cd "$root"
export PATH=$PWD/build/cargo/release:$PATH
last=$(gh release view toolchain --repo "$GITHUB_REPOSITORY" --json assets --jq '.assets | sort_by(.createdAt)[].name | select(endswith(".sha256")) | rtrimstr(".sha256")' | tail -n 1)
gh release download toolchain --repo "$GITHUB_REPOSITORY" --dir build/published --pattern "$last.*"
zstd -qdf "build/published/$last.zst" -o build/last
echo "$(cut -d ' ' -f 1 "build/published/$last.sha256")  build/last" | sha256sum --check
chmod +x build/last
unset JOBS
stage() { rm -rf "build/$1-stage$2"; mkdir -p "build/$1-stage$2"; optimize "$PWD/build/last" "build/$1-stage$2" "${@:3}"; (cd "build/$1-stage$2" && sha256sum *.object | sha256sum); }
for round in 1 2; do for a in off on; do
  measured dev $a stage $a 3
  measured O3 $a stage $a 4 -O3 --profile compiler/cli/rattle/profile.txt
done; done
diff -r build/off-stage3 build/on-stage3 && diff -r build/off-stage4 build/on-stage4 && echo "the stages are the same"

echo "== the same results?"
cd "$OUT/printed"
diff -r off on && echo "the batches print the same: $(ls off | wc -l) files"
cmp off-largest/StepEnds on-largest/StepEnds && echo "the largest prints the same"
