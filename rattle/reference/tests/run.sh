#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: a verdict counts only if AnTT ended well. Stage 0 may skip only what a list allows.
# Reuse identical assembly evaluations across the two lists, and account for every case.

# Checks each case against its "//=" lines. README.md says how to run this.

set -euo pipefail
: "${RUN_UNDER:?has to be a command that runs an unproved program}"
export LC_ALL=C ANTT=${ANTT:-antt} here
here=$(dirname "$(realpath "$0")")
scratch=$(mktemp -d)
trap 'wait; rm -r "$scratch"' EXIT
cd "$scratch"

# The programs are the modules of one crate, whose main reads which of them to run.
programs=("$here"/programs/*/*.rt)
verdicts=("$here"/verdicts/*/*.rt)
jobs=${JOBS:-8}
((jobs >= 1 && ${#programs[@]} <= 255))
# A separate walk supplies the expected account. Each worker records the case only after comparing it.
find "$here/programs" "$here/verdicts" -mindepth 2 -maxdepth 2 -name '*.rt' -print0 | sort -z > expected
mkdir cases
{
  for i in "${!programs[@]}"; do
    sed -E "s/^fn main/pub fn main/; s/\\bcrate::/&case$i::/g; s/pub\\(crate\\)/pub(in crate::case$i)/g" \
      "${programs[i]}" > "cases/case$i.rt"
    while read -r helper; do
      install -D -m 644 "$here/helpers/$helper.rt" "cases/case$i/$helper.rt"
    done < <(sed -En 's/^mod (\w+);.*/\1/p' "${programs[i]}")
    echo "mod case$i;"
  done
  echo 'fn main() -> u8 { let mut it = [255u8]; let _ = std::io::read(0, &mut it); match it[0] {'
  for i in "${!programs[@]}"; do echo "$i => case$i::main(),"; done
  echo '_ => 255 } }'
} > cases/main.rt

earlier=
for crate in core os access heap global alloc std; do
  echo "$crate $here/../../library/$crate/src/lib.rt$earlier"
  earlier+=" $crate"
done > crates
echo "declared $here/helpers/declared/lib.rt std" >> crates
echo "cases cases/main.rt os std declared" >> crates

# The list of uncompiled functions is checked after assembly. Changing that list changes no input to
# assembly. Both attempts use this invocation's private WORK, the very same compiler, sources, mounts and
# limits. Keep only successful nf results. Before running the program require all generated inputs to
# agree, including the text of every batch. Lib is just the registry, appended to in worker order.
assembly_inputs() {
  (
    cd work
    sha256sum antt-project.json statics
    find src -type f ! -path src/Lib.antt -print0 | sort -z | xargs -0 sha256sum
    grep -vxE 'pub mod [[:alnum:]_]+' src/Lib.antt && exit 1
    sort src/Lib.antt
  )
}

# modules.sh invokes TIME before nf. All other commands, including both checks of Target and Compiled,
# still run. Redo the first batch and first piece and compare their bytes. A different process budget
# (for example after a retry) always runs for itself.
assembly() {
  local file=${*: -2:1} name
  case "$file" in
    src/StepSurvey_*.antt|src/StepPiece[0-9]*.antt) name=${file#src/Step}; name=${name%.antt} ;;
    *) "$@"; return ;;
  esac
  if [[ $ASSEMBLY_ATTEMPT == first ]]; then
    cp "$file" "../first/$name.antt" || return
    printf '%s\0' "$@" > "../first/$name.args" || return
    "$@"
  elif ! cmp -s <(printf '%s\0' "$@") "../first/$name.args"; then
    "$@"
  elif [[ $name == Survey_1000_aa || $name == Piece0 ]] || ! cmp -s "$file" "../first/$name.antt"; then
    "$@"
  else
    cat "../first/$name"
  fi
}
export -f assembly

# compare CASE: prints a line unless the standard input is what the case expects, but for spaces.
compare() {
  local found expected
  found=$(cat) expected=$(sed -n 's|^//= ||p' "$1")
  [ "${found//[[:space:]]}" = "${expected//[[:space:]]}" ] || echo "${1#"$here"/} gave $found, expected $expected"
}

# A verdict reads the named crates and indexes, never the MIR or code. Use a snapshot at the first
# refusal. With a different step limit these workers need their own AnTT cache even for shared imports.
# The first judgment warms this cache. Divide the rest by index, with one account per worker.
judgments() {
  local part=$1 last=$2 i file began=$SECONDS
  export ANTT_CACHE_DIR=$PWD/judges/cache
  local name count n answer
  for ((i = part; i < last; )); do
    name=Batch$i
    count=0
    {
      sed '/^abbrev pub value : String$/d' "$here/Verdict.antt.in"
      for ((n = i; n < last && count < 12; n += jobs)); do
        printf 'abbrev pub value%d : String\n' "$count"
        sed -n "s/^value = /value$count = /p" "judges/src/Case$n.antt"
        count=$((count + 1))
      done
    } > "judges/src/$name.antt"
    "$ANTT" nf --step-limit 10000000000 --memory-limit 256GiB "judges/src/$name.antt" "@reference-$count" > "$name.out"
    [[ $(wc -l < "$name.out") == "$count" ]]
    n=0
    while IFS= read -r answer; do
      [[ $answer == "$n"$'\t'* ]]
      file=${verdicts[i]}
      printf '%s\n' "${answer#*$'\t'}" > "answer.$i"
      tr -d '"' < "answer.$i" | compare "$file"
      printf '%s\0' "$file" >> "ran.$part"
      if [[ -n ${REFERENCE_ANSWERS:-} ]]; then
        cp "answer.$i" "$REFERENCE_ANSWERS/$i"
      fi
      n=$((n + 1))
      i=$((i + jobs))
    done < "$name.out"
    [[ $n == "$count" ]]
  done
  echo "judgments worker $part took $((SECONDS - began)) s" >&2
}

echo "== Reference front end"
# Stage 0 can't lower an impl of skipped_impl.rt, and its caller `through` would trap. So it has to stop without a list for
# either, and go on with both.
for i in "${!programs[@]}"; do
  [[ ${programs[i]} != */skipped_impl.rt ]] || refused=cases::case$i
done
stage_0() { WORK=$PWD/work "$here/../stage0/stage0.sh" --unproved crates program; }
if SKIPPED='' UNCOMPILED='' stage_0 2>&1 | tee refusal >&2; then echo "error: stage 0 skips items that no list has" >&2; exit 1; fi
sed -n "s/^error: SKIPPED doesn't list $refused::_: /$refused::_: /p" refusal > own
[ "$(wc -l < own)" = 1 ] || { echo "error: stage 0 doesn't name the impl that it skips" >&2; exit 1; }
cat "$here/../../bootstrap/skipped" own > allowed
echo "$refused::through" > overflows
mkdir -p judges/src
cp work/antt-project.json judges/
cp work/src/{Every,Crate_*,Indexes_*}.antt judges/src/
for file in work/src/{Every,Crate_*,Indexes_*}.antt; do
  name=${file##*/}
  echo "pub mod ${name%.antt}"
done > judges/src/Lib.antt
for i in "${!verdicts[@]}"; do
  {
    cat "$here/Verdict.antt.in"
    echo "value = verdict [ $(od -An -v -tu1 "${verdicts[i]}" | xargs printf '%s, ')]"
  } > "judges/src/Case$i.antt"
  echo "pub mod Case$i"
done >> judges/src/Lib.antt

for ((part = 0; part < jobs; part++)); do
  for ((i = part; i < ${#verdicts[@]}; i += jobs * 12)); do
    echo "pub mod Batch$i"
  done
done >> judges/src/Lib.antt

# Reserve one slot for the first judgment while assembly starts. With a single slot stay sequential.
echo "== Reference assembly"
if ((jobs > 1)); then
  judgments 0 "${#verdicts[@]}" > failures.0 &
  warming=$!
  export JOBS=$((jobs - 1))
fi
mkdir first
if TIME=assembly ASSEMBLY_ATTEMPT=first SKIPPED=allowed UNCOMPILED='' stage_0 2>&1 | tee refusal >&2; then
  echo "error: stage 0 leaves functions uncompiled that no list has" >&2
  exit 1
fi
grep -qxF "error: UNCOMPILED doesn't list $refused::through" refusal ||
  { echo "error: stage 0 doesn't name the function that it leaves uncompiled" >&2; exit 1; }
assembly_inputs > first/inputs
cp work/{Survey_*_??,Piece[0-9]*,made} first/
echo "== Reference with both lists"
TIME=assembly ASSEMBLY_ATTEMPT=second SKIPPED=allowed UNCOMPILED=overflows stage_0
assembly_inputs > inputs
cmp first/inputs inputs
cmp first/made program
cmp work/Piece0 first/Piece0
cmp work/Survey_1000_aa first/Survey_1000_aa
for file in work/src/{Every,Crate_*,Indexes_*}.antt; do cmp "$file" "judges/src/${file##*/}"; done

echo "== Reference programs"
for i in "${!programs[@]}"; do
  printf '%b' "\\x$(printf %02x "$i")" > input
  # shellcheck disable=SC2086 # RUN_UNDER can include arguments
  { status=0; timeout 60 $RUN_UNDER "$PWD/program" < input || status=$?; echo "returns $status"; } |
    compare "${programs[i]}"
  printf '%s\0' "${programs[i]}" >> ran.programs
done > failures

# Stage 0 skips what it refuses, so a case could pass without the item that it is about.
{ grep ' cases::' work/skipped || :; } | { grep -vF -e '::unused: ' -f own || :; } >> failures
cmp -s overflows work/uncompiled || echo "stage 0 left other functions uncompiled than skipped_impl.rt's: work/uncompiled" >> failures

echo "== Reference judgments"
if ((jobs == 1)); then
  judgments 0 "${#verdicts[@]}" > failures.0
else
  wait "$warming"
fi
workers=()
for ((part = 1; part < jobs && part < ${#verdicts[@]}; part++)); do
  judgments "$part" "${#verdicts[@]}" > "failures.$part" &
  workers+=("$!")
done
for worker in "${workers[@]}"; do wait "$worker"; done
sort -z ran.* > actual
cmp expected actual
cat failures.* >> failures
cat failures
echo "$(wc -l < failures) of $((${#programs[@]} + ${#verdicts[@]})) cases fail"
[ ! -s failures ]
