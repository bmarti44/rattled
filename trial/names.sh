#!/bin/bash
# Names of the whole compiler with each crate's indexes in a module of their own, then a sample of the MIR in three forms:
# Old, as today; New, with the indexes apart; Flat, where also a crate is found by a balanced search. Then larger batches.
source trial/prepare.sh
stage_0 --config profile.release.lto=false --config profile.release.codegen-units=16
timed_antt

for crate in $(crates compiler/cli/bootstrap); do
  echo "$(name "$crate") $PWD/$(root "$crate")" $(for dependency in $(dependencies "$crate"); do name "$dependency"; done)
done > build/trial/crates
export WORK=$PWD/build/trial/work JOBS=4 PERF_NAMES='^(StepCrate_(ids|cli|bootstrap)|StepEnds)$'
source "$TRIAL/stage0-split.sh" --unproved build/trial/crates build/trial/program
wc -l batches
report
mkdir -p "$OUT/names"
cp batches "$OUT/"
grep -E ' (StepCrate|StepPart|StepImported|StepEnds)' "$USAGE" > "$OUT/usage-names.txt"
ls -lS Crate_*.own Crate_*.indexes src/Crate_* src/Index_* | awk '{ print $5, $NF }' > "$OUT/sizes.txt"
awk '{ s = $2 ~ /\.own$/ ? "own" : $2 ~ /\.indexes$/ ? "indexes" : "modules"; sum[s] += $1 } END { for (s in sum) print s, sum[s] }' "$OUT/sizes.txt"

# search LOW HIGH: a balanced search among the crates `near`, whose first ids are `first`.
balanced() {
  local middle=$((($1 + $2) / 2))
  if (($1 == middle)); then echo "(then_named (λ _. no_item) ${near[middle]} id)"; return; fi
  echo "(elim (id < ${first[middle]}) [ true ↦ $(balanced "$1" $middle) | false ↦ $(balanced $middle "$2") ])"
}
first_of() { head -c 200 "$1" | sed -En '1s/^[^=]*= \[\]; count = ([0-9]+).*/\1/p'; }

for crate in "${crates[@]}"; do
  tr -d '\n' < "$crate" | sed 's/ {s = [^{}]*}//g' | with_strings | define "Full${crate#Crate}" Named
done
while read -r name root dependencies || [ "$name" ]; do
  every='(λ _. no_item)' near=() first=()
  for crate in ${below[$name]}; do
    every="(then_named $every Full${crate#Crate})" near+=("$crate") first+=("$(first_of "$crate")")
  done
  echo "items_of $every Full_$name" | define "Old_$name" Items $(printf 'Full%s ' $(sed 's/Crate//g' <<< "${below[$name]}"))
  echo "items_of (λ id. $(balanced 0 ${#near[@]})) Index_$name" | define "Flat_$name" Items ${below[$name]} "Index_$name"
done < "$manifest"
date +%T

export PERF_NAMES='^$'
echo "== what loading takes: for each crate the first time, with the check, and once more"
for form in Old Seen Flat; do
  echo "${form}_bootstrap.count" | evaluate "First${form}_bootstrap" ℕ "${form}_bootstrap"
  for name in core std types typeck elaborate bootstrap; do
    echo "${form}_$name.count" | evaluate "Load${form}_$name" ℕ "${form}_$name"
  done
done
grep -E 'Step(First|Load)' "$USAGE"

one() { echo "translate_batch $1_$4 $2 $3" | step "Mir$1_$2_$3" Translated "$1_$4"; }
export -f one
sum() { awk -v of="$1" '$6 " " $7 ~ of { n++; wall += $1; cpu += $2 + $3; if ($4 > most) most = $4 } END { printf "%s: %d processes, %.0f s on the clock, %.0f s of the processor, at most %.2f GiB\n", of, n, wall, cpu, most / 2^20 }' "$USAGE"; }
awk 'NR % 40 == 20' batches > sample
export JOBS=3
for form in Seen Old Flat Seen2; do
  [ $form != Seen2 ] || { rm -f MirSeen_* src/MirSeen_* src/StepMirSeen_*; form=Seen; sed -i 's/ StepMirSeen_/ StepMirSeenBefore_/' "$USAGE"; }
  began=$SECONDS
  sed "s/^/$form /" sample | each one
  echo "$form: $((SECONDS - began)) s for $(wc -l < sample) batches"
done
for form in SeenBefore Old Flat Seen; do sum "^nf StepMir${form}_"; done
same=0
while read -r start end _; do
  for form in Old Flat; do
    cmp "MirSeen_${start}_$end" "Mir${form}_${start}_$end" && same=$((same + 1))
  done
done < sample
echo "$same of $((2 * $(wc -l < sample))) results are the same as Seen's"

echo "== larger batches"
# Every 300th batch, and the seven after it, if they are of one crate.
awk '{ start[NR] = $1; end[NR] = $2; name[NR] = $3 }
  END { for (i = 130; i + 7 <= NR; i += 230) if (name[i] == name[i + 7]) for (size = 1; size <= 8; size *= 2) for (j = i; j < i + 8; j += size) print size, start[j], end[j + size - 1], name[j] }' batches > windows
large() { echo "translate_batch Flat_$4 $2 $3" | step "MirOf$1x_$2_$3" Translated "Flat_$4"; }
export -f large
for size in 1 2 4 8; do
  began=$SECONDS
  awk -v size=$size '$1 == size' windows | each large
  echo "batches of $size: $((SECONDS - began)) s"
  sum "^nf StepMirOf${size}x_"
done

echo "== profiles"
export PERF_NAMES='^StepMirProfile'
profiled() { echo "translate_batch $1_$4 $2 $3" | step "MirProfile$1_$2_$3" Translated "$1_$4"; }
awk 'NR % 9 == 5' sample | while read -r start end name; do
  for form in Old Flat; do profiled $form "$start" "$end" "$name"; done
done
report
cat errors || true
cd "$PERF_DIR"
for kind in nf.StepCrate nf.StepEnds nf.StepMirProfileOld nf.StepMirProfileFlat; do
  ls "$kind"*.data > /dev/null 2>&1 || continue
  python3 -I "$TRIAL/profile.py" "$PERF" "$kind"*.data > "$OUT/profile-$kind.txt" 2>&1 || true
  echo "######## $kind"
  head -n 70 "$OUT/profile-$kind.txt"
done
rm -rf "$PERF_DIR"
date +%T
