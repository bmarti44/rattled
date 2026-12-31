#!/usr/bin/env bash
# parts.sh OUT: one part of a full run, as the branch runs it, then its comparison, then faults that this has to find, and last the
# whole part with separate (A) and with shared (B) verdict steps, as A B B A. All of it on this one machine.
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
out=$1 part=15 parts=17
mkdir -p "$out"
say() { echo "$*" | tee -a "$out/said.md" "$GITHUB_STEP_SUMMARY"; }
unset PROOF_TIMES
bin=rattle/bazel-out/k8-fastbuild/bin

# red WORDS COMMAND...: the command has to fail, and to say this.
red() {
  local words=$1 status=0
  shift
  "$@" > "$out/last.log" 2>&1 || status=$?
  if [ "$status" = 0 ] || ! grep -qF -- "$words" "$out/last.log"; then
    say "- NOT FOUND (status $status): $words"
    tail -40 "$out/last.log"
    bad=1
  else
    say "- found: $(grep -F -- "$words" "$out/last.log" | head -1)"
  fi
}
bad=0

say "### A part without such programs, and one that built none of its own"
echo "//tests/programs:variants_test" > targets
printf '%s\n' "--jobs=HOST_CPUS*2" "--define=twins=together" > options
tools/ci/twins.py 20 | tee "$out/none.log"
grep -q '^Compared none: ' "$out/none.log"
say "- $(tail -1 "$out/none.log")"
printf '%s\n' //tests/language/wide:wide //tests/language/wide:wide.baseline > targets
red "tests/language/wide/wide.baseline isn't there" tools/ci/twins.py 20
rm targets options

say "### What a run is to compare"
: > "$out/size"
begin=$SECONDS
GITHUB_OUTPUT=$out/size tools/ci/twins.py size
say "- against main: $(< "$out/size"), after $((SECONDS - begin)) s"
[ "$(< "$out/size")" = twins=all ] # this branch changes twins.py itself

# keep NAME: what a run of the part left, and the hash of each executable
keep() {
  mkdir -p "$out/$1"
  cp "results-$part-of-$parts.json" "proofs-$part.json.gz" "profile-$part.gz" "$out/$1/"
  (
    cd "$bin"
    find . \( -name '*.runfiles' -o -name '*.cache' \) -prune -o -type f -name '*.verdict' -print | sort | while read -r it; do
      sha256sum "$it"
      [ ! -f "${it%.verdict}" ] || sha256sum "${it%.verdict}"
    done
  ) > "$out/$1/sums"
}

say "### The part as the branch runs it"
tools/ci/measure.py "prove-$part" python3 tools/ci/shares.py prove "$part" "$parts"
tools/ci/measure.py "part-$part" tools/ci/tests.py "$part" "$parts" --define=checked=run
keep W
mv "prove-$part.json" "part-$part.json" costs-{prove,part}-"$part".json.gz "$out/W/"
begin=$SECONDS
tools/ci/measure.py "sample" tools/ci/twins.py 20 | tee "$out/sample.log"
grep -q '^Compared [1-9]' "$out/sample.log"
say "- $(grep '^Compared' "$out/sample.log"), in $((SECONDS - begin)) s"
mv sample.json costs-sample.json.gz "$out/W/"

say "### Faults"
# together LABELS: these again from their shared steps. Bazel leaves the folders of the separate ones, which no new machine has.
together() {
  local options label file
  mapfile -t options < options
  while read -r label || [ "$label" ]; do # the last line has no end
    file=${label#//} file=$bin/${file/://}
    rm -f "$file" "$file.verdict"
    rm -rf "$file.verdict.cache"
  done < "$1"
  (cd rattle && bazelisk build --noshow_progress --norun_validations "${options[@]}" --target_pattern_file="$1") > "$out/together.log" 2>&1 ||
    { tail -30 "$out/together.log"; exit 1; }
}
few=100000 all=$PWD/twins-targets small=$out/small
together "$all" # the sample above has separate ones now
tools/ci/twins.py $few | tee "$out/few.log"
cp twins-targets "$small"
cat "$small"
red "had a step of its own" tools/ci/twins.py $few
together "$small"
files=() pair=() several=()
last=
while read -r label; do
  file=${label#//} file=$bin/${file/://} program=${file%.baseline} program=${program%.o3} program=${program%.o3_crates}
  if [ "$program" != "$last" ]; then
    if [ ${#files[@]} = 2 ]; then pair=("${files[@]}"); elif [ ${#files[@]} -gt 2 ]; then several=("${files[@]}"); fi
    files=()
  fi
  files+=("$file") last=$program
done < <(cat "$small"; echo; echo //end:end)
echo "pair: ${pair[*]}; several: ${several[*]}"
[ ${#pair[@]} = 2 ] && [ ${#several[@]} -gt 2 ]

mv "${pair[0]}" kept-aside && mv "${pair[1]}" "${pair[0]}" && mv kept-aside "${pair[1]}"
red "${pair[1]#"$bin/"} differs" tools/ci/twins.py $few
grep -qF "${pair[0]#"$bin/"} differs" "$out/last.log" || bad=1
together "$small"

for ((i = 1; i < ${#several[@]}; i++)); do cmp -s "${several[0]}" "${several[i]}" || break; done
rm "${several[i]}" && cp "${several[0]}" "${several[i]}"
red "${several[i]#"$bin/"} differs" tools/ci/twins.py $few
together "$small"

rm "${several[-1]}"
red "${several[-1]#"$bin/"} isn't there" tools/ci/twins.py $few
together "$small"

cat > "$out/spoiled.py" <<'P'
import sys
sys.path.insert(0, "tools/ci")
import tests, twins
if sys.argv[1] == "sample": twins.chosen = lambda *_: []
else: tests.query = lambda *_, **__: []
sys.exit(twins.main("20"))
P
red "compared 0 executables" python3 "$out/spoiled.py" sample
red "and Bazel lists none for it" python3 "$out/spoiled.py" query
tools/ci/twins.py $few > "$out/few2.log" # and without a fault it is green again
say "- without a fault: $(grep '^Compared' "$out/few2.log")"

say "### A B B A"
for leg in A1 B1 B2 A2; do
  (cd rattle && bazelisk shutdown)
  how=()
  [[ $leg != A* ]] || how=(--define=twins=apart)
  # Without its file each verdict is made again, also in the second of two legs of one kind.
  mapfile -t made < <(find "$bin/" \( -name '*.runfiles' -o -name '*.cache' \) -prune -o -type f -name '*.verdict' -print)
  rm -f "${made[@]}"
  say "- $leg makes ${#made[@]} executables again"
  python3 trial/peaks.py "$out/peaks-$leg.json" & watcher=$!
  tools/ci/measure.py "leg-$leg" tools/ci/tests.py "$part" "$parts" --define=checked=run --cache_test_results=no "${how[@]}"
  kill -TERM "$watcher" && wait "$watcher" || true
  keep "$leg"
  mv "leg-$leg.json" "costs-leg-$leg.json.gz" "$out/$leg/"
done
python3 trial/compare.py "$out" | tee -a "$out/said.md" "$GITHUB_STEP_SUMMARY"
[ "${PIPESTATUS[0]}" = 0 ] || bad=1
exit "$bad"
