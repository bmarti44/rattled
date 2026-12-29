#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Each step gets its own process and empty folder. The only file from the first run is a list of small
# sums of inequalities. Each result must be the one the compiler gives without the list.
source "$(dirname "$0")/steps.sh"

made=$(dirname "$0")/../made/core
app=$work/app.rt
base=(theorem --crate-name app --proved --library-crates core --threads 4 "${logic[@]}"
  --interface "$made/core.interface" --contracts "$made/core.contracts" "$app")
theorem=("${base[@]}" --checked-logic "$CHECKED_LOGIC")

program() {
  cat > "$app" <<RT
pub fn stable(x: u8) -> u8 requires { 12 ≤ x } ensures { 10 ≤ result } { x }
pub fn low(x: u8) -> u8 requires { x < 100 } ensures { $2 } { $1 }
pub fn high(x: u8) -> u8 requires { x < 100 } ensures { x < result } { low(x) }
RT
}

passes() {
  local tag=$1
  shift
  "$RATTLE" "${theorem[@]}" --output "$work/$tag.theorem" --save-proofs "$work/$tag.proofs" "$@" 2> "$work/$tag.said" ||
    { cat "$work/$tag.said"; exit 1; }
  cat "$work/$tag.said"
  [ "$(head -1 "$work/$tag.proofs")" = 'rattled arithmetic 1' ]
  [ "$(wc -l < "$work/$tag.proofs")" -gt 1 ]
  "$RATTLE" "${theorem[@]}" --output "$work/$tag.fresh"
  cmp "$work/$tag.theorem" "$work/$tag.fresh"
}

fails_as_fresh() {
  local tag=$1
  fails "$RATTLE" "${theorem[@]}" --output "$work/$tag.fresh"
  cp "$work/errors" "$work/$tag.expected"
  fails "$RATTLE" "${theorem[@]}" --output "$work/$tag.theorem" --suggested-proofs "$work/imported" \
    --save-proofs "$work/$tag.proofs"
  [ ! -e "$work/$tag.theorem" ]
  [ ! -e "$work/$tag.proofs" ]
  diff "$work/$tag.expected" "$work/errors"
  [ -s "$work/errors" ]
}

program 'x + 1' 'x < result'
passes first
grep -E 'arithmetic proofs used 0, refused 0, unused 0, available [1-9]' "$work/first.said"
cp "$work/first.proofs" "$work/imported"
passes same --suggested-proofs="$work/imported"
grep -E 'arithmetic proofs used [1-9][0-9]*, refused 0,' "$work/same.said"
cmp "$work/first.proofs" "$work/same.proofs"

program 'x + 2' 'x < result'
passes body --suggested-proofs "$work/imported"
grep -E 'arithmetic proofs used [1-9][0-9]*, refused 0,' "$work/body.said"
program 'x + 2' 'x + 1 < result'
passes contract --suggested-proofs "$work/imported"
grep -E 'arithmetic proofs used [1-9][0-9]*, refused 0,' "$work/contract.said"

# The new contract leaves high's claim unproved. Then low's own claim fails.
program 'x + 1' 'x ≤ result'
fails_as_fresh stale
program 'x' 'x < result'
fails_as_fresh wrong

# Keep every lookup key. No question in this example has 256 inequalities, so the sums cannot check.
awk 'NR == 1 {print; next} {print $1, 256}' "$work/first.proofs" > "$work/invalid"
program 'x + 1' 'x < result'
passes invalid --suggested-proofs "$work/invalid"
grep -E 'arithmetic proofs used 0, refused [1-9]' "$work/invalid.said"
cmp "$work/first.proofs" "$work/invalid.proofs"

head -c 30 "$work/first.theorem" > "$work/foreign"
fails "$RATTLE" "${theorem[@]}" --suggested-proofs "$work/foreign" --output "$work/other"
grep -F 'not a file of arithmetic proofs' "$work/errors"

# Every supplied list of libraries must still apply, even though the logic is checked again.
mkdir "$work/outdated"
printf 'other\n' > "$work/outdated/libraries"
fails "$RATTLE" "${base[@]}" --checked-logic "$work/outdated" --suggested-proofs "$work/imported" --output "$work/outdated-input"
grep -F 'is out of date' "$work/errors"

ln -s imported "$work/link"
fails "$RATTLE" "${theorem[@]}" --suggested-proofs "$work/link" --output "$work/linked"
grep -F 'must be an ordinary file' "$work/errors"
mkdir "$work/old.cache"
echo keep > "$work/old.cache/marker"
fails "$RATTLE" "${theorem[@]}" --suggested-proofs "$work/imported" --output "$work/old"
grep -F 'create a fresh folder' "$work/errors"
grep -x keep "$work/old.cache/marker"
fails "$RATTLE" "${theorem[@]}" --suggested-proofs "$work/imported" --output "$work/imported"
grep -F 'would overwrite an input' "$work/errors"
cmp "$work/first.proofs" "$work/imported"
fails "$RATTLE" "${theorem[@]}" --save-proofs "$work/imported" --output "$work/no-overwrite"
grep -F "can't save" "$work/errors"
[ ! -e "$work/no-overwrite" ]
[ ! -e "$work/imported.writing" ]
cmp "$work/first.proofs" "$work/imported"

for option in --incremental --keeps-proofs --trial --untracked --unchecked --sliced --tests --unproved-module=low; do
  fails "$RATTLE" "${theorem[@]}" --suggested-proofs "$work/imported" "$option" --output "$work/disallowed"
  grep -F 'need one full, tracked theorem step' "$work/errors"
done
fails "$RATTLE" verdict --crate-name app --proved --save-proofs "$work/never" --output "$work/disallowed" "$work/first.theorem"
grep -F 'need one full, tracked theorem step' "$work/errors"
[ ! -e "$work/never" ]
