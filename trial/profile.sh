#!/bin/bash
# Where single steps spend their time, alone on the machine, after a whole stage 1 that left all of its files.
source trial/common.sh
use off
export USAGE=$OUT/usage-alone.txt PERF_DIR=$OUT/perf
mkdir -p "$PERF_DIR"
rattle=$PWD
export imports=$rattle/reference/stage0/imports
cd build/trial/off/by-antt.work
source "$rattle/bootstrap/modules.sh"
nf=(nf --whole --step-limit 400000000000 --memory-limit 256GiB --process-memory 13GiB)

# one LABEL NAME: a step's file, once by the clock and, if PERF_IT is set, once under perf.
one() {
  if "$ANTT" "${nf[@]}" "src/$2.antt" value > printed 2> said; then
    echo "$1: $(tail -n 1 "$USAGE") printed $(wc -c < printed)"
  else
    echo "$1: FAILED: $(head -c 600 said)"
    return 0
  fi
  [ -z "${PERF_IT:-}" ] || "$PERF" record -q -e cpu-clock -F 299 -g -o "$PERF_DIR/$2.data" -- "$REAL_ANTT" "${nf[@]}" "src/$2.antt" value > /dev/null 2>&1 || echo "perf failed"
}

mirs=($(cut -d' ' -f1 batches))
count=${#mirs[@]}
say "larger MIR batches: 1, 2, 4 and 8 neighbours in one process"
for crate in core std resolve elaborate driver; do
  mine=($(awk -v c=$crate '$3 == c { print $1 }' batches))
  ends=($(awk -v c=$crate '$3 == c { print $2 }' batches))
  middle=$((${#mine[@]} / 3))
  one "$crate alone 0" "StepMir${mine[middle]}"
  for n in 1 2 4 8; do
    ((middle + n <= ${#mine[@]})) || continue
    echo "translate_batch Seen_$crate ${mine[middle]} ${ends[middle + n - 1]}" | define "StepWide$crate$n" Translated "Seen_$crate"
    one "$crate x$n" "StepWide$crate$n"
  done
  # The same batches one by one, to compare with.
  for n in 0 1 2 3 4 5 6 7; do
    ((middle + n < ${#mine[@]})) && one "$crate single $n" "StepMir${mine[middle + n]}"
  done
done

say "larger surveys"
cat _1019_a* > sample-items
for n in 1 100 500 1000 2000 4000; do
  echo "survey Whole [ $(head -n $n sample-items | paste -sd,) ]" | define "StepWideSurvey$n" 'List String' Whole
  one "survey $n of $(wc -l < sample-items)" "StepWideSurvey$n"
done

say "several pieces of code in one process"
for n in 1 2 4; do
  { for ((i = 40; i < 40 + n; i++)); do printf 'piece Whole Statics Layout %d ∷ ' $i; done; echo '[]'; } |
    define "StepWidePiece$n" 'List (Option (List ℕ))' Whole Statics Layout
  one "pieces x$n" "StepWidePiece$n"
done
for i in 40 41 42 43; do one "piece $i" "StepPiece$i"; done

say "profiles"
PERF_IT=yes
for at in $((count / 5)) $((count * 3 / 5)) $((count * 4 / 5)) $((count - 12)); do one MIR "StepMir${mirs[at]}"; done
for name in StepNamed_driver StepSurvey_1019_aa StepSurvey_1042_aa StepPiece40 StepPiece110; do one "$name" "$name"; done
python3 -I "$TRIAL/profile.py" "$PERF" "$PERF_DIR"/*.data > "$OUT/profile.md" || true
head -c 30000 "$OUT/profile.md"
rm -rf "$PERF_DIR"
