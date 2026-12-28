#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: a verdict counts only if AnTT ended well. Stage 0 may skip only what a list allows.

# Checks each case against its "//=" lines. README.md says how to run this.

set -euo pipefail
: "${RUN_UNDER:?has to be a command that runs an unproved program}"
export LC_ALL=C ANTT=${ANTT:-antt} here
here=$(dirname "$(realpath "$0")")
scratch=$(mktemp -d)
trap 'rm -r "$scratch"' EXIT
cd "$scratch"

# The programs are the modules of one crate, whose main reads which of them to run.
programs=("$here"/programs/*/*.rt)
mkdir cases
{
  for i in "${!programs[@]}"; do
    sed -E "s/^fn main/pub fn main/; s/\\bcrate::/&case$i::/g; s/pub\\(crate\\)/pub(in crate::case$i)/g" \
      "${programs[i]}" > "cases/case$i.rt"
    for helper in $(sed -En 's/^mod (\w+);.*/\1/p' "${programs[i]}"); do
      install -D -m 644 "$here/helpers/$helper.rt" "cases/case$i/$helper.rt"
    done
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
if SKIPPED=allowed UNCOMPILED='' stage_0 2>&1 | tee refusal >&2; then echo "error: stage 0 leaves functions uncompiled that no list has" >&2; exit 1; fi
grep -qxF "error: UNCOMPILED doesn't list $refused::through" refusal ||
  { echo "error: stage 0 doesn't name the function that it leaves uncompiled" >&2; exit 1; }
SKIPPED=allowed UNCOMPILED=overflows stage_0

# compare CASE: prints a line unless the standard input is what the case expects, but for spaces.
compare() {
  local found expected
  found=$(cat) expected=$(sed -n 's|^//= ||p' "$1")
  [ "${found//[[:space:]]}" = "${expected//[[:space:]]}" ] || echo "${1#"$here"/}:" $found", not" $expected
}

for i in "${!programs[@]}"; do
  printf "\\x$(printf %02x "$i")" > input
  { status=0; timeout 60 $RUN_UNDER "$PWD/program" < input || status=$?; echo "returns $status"; } |
    compare "${programs[i]}"
done > failures

# Stage 0 skips what it refuses, so a case could pass without the item that it is about.
{ grep ' cases::' work/skipped || :; } | { grep -vF -e '::unused: ' -f own || :; } >> failures
cmp -s overflows work/uncompiled || echo "stage 0 left other functions uncompiled than skipped_impl.rt's: work/uncompiled" >> failures

# judge CASE: takes it through the checks that stage 0 skips too.
judge() {
  local name
  name=Case$(md5sum <<< "$1" | cut -c -16)
  {
    cat "$here/Verdict.antt.in"
    echo "value = verdict [ $(od -An -v -tu1 "$1" | xargs printf '%s, ')]"
  } > "work/src/$name.antt"
  echo "pub mod $name" >> work/src/Lib.antt
  "$ANTT" nf --step-limit 10000000000 --memory-limit 256GiB "work/src/$name.antt" value 2> /dev/null | tr -d '"' | compare "$1" ||
    echo "${1#"$here"/}: antt ended with an error"
}
export -f compare judge

verdicts=("$here"/verdicts/*/*.rt)
# The first goes alone, so that the others find what they share in antt's cache.
judge "${verdicts[0]}" >> failures
printf '%s\n' "${verdicts[@]:1}" | xargs -P "${JOBS:-8}" -I {} bash -uo pipefail -c 'judge "$0"' {} >> failures

cat failures
echo "$(wc -l < failures) of $((${#programs[@]} + ${#verdicts[@]})) cases fail"
[ ! -s failures ]
