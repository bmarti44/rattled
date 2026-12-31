#!/usr/bin/env bash
# elab.sh OUT BASE: three long tests of antt-elab as they are at BASE and here, one after another on this machine, and whether they count alike.
# Then both forms of the builder's test have to notice a mistake in the builder.
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
out=$1 base=$2 root=$PWD red=0
mkdir -p "$out"
tests=antt/crates/antt-elab/src/tests
# Only these tests may differ from BASE in this crate, or the times would be of something else too.
[[ -z $(git diff --name-only "$base" HEAD -- antt/crates antt/lib ":!$tests" ':!antt/crates/antt/tests') ]]
build() { # NAME
  (cd antt && cargo test --locked -p antt-elab --lib --no-run --message-format=json-render-diagnostics) > "$out/messages.json"
  cp "$(jq -r 'select(.executable and .profile.test).executable' "$out/messages.json" | tail -n 1)" "$out/$1"
}
build new
git checkout --quiet "$base" -- "$tests"
build old
git checkout --quiet HEAD -- "$tests"
if cmp -s "$out/old" "$out/new"; then echo "Both programs are the same"; exit 1; fi
printf '| test | status | clock (s) | processor (s) | memory (GiB) |\n|---|---|---|---|---|\n' > "$out/times.md"
plain() { sed -E 's/[0-9]+(\.[0-9]+)? ?(ms|s)\b/TIME/g; /^test result/d' "$1" | sort; }
one() { # NAME TEST
  local which
  for which in old new; do
    (cd antt/crates/antt-elab && python3 "$root/trial/timed.py" "$1, $which" "$out/$1-$which.log" "$out/$which" --exact --include-ignored "$2" --nocapture) |
      tee -a "$out/times.md" || red=1
    grep -q '^test result: ok. 1 passed; 0 failed' "$out/$1-$which.log" ||
      { echo "$1, $which: not one test that passed"; tail -n 40 "$out/$1-$which.log"; red=1; }
  done
  # What a test says that it counted has to be the same, but for the times.
  if diff <(plain "$out/$1-old.log") <(plain "$out/$1-new.log") > "$out/$1.diff"; then
    echo "- $1: both say the same" >> "$out/same.md"
  else
    echo "- $1: they say other things" >> "$out/same.md"
    head -n 40 "$out/$1.diff"
  fi
}
one build tests::build::every_group_of_the_fixtures_and_the_library_is_rebuilt_the_same
one prints tests::print::the_prints_of_the_accepted_fixtures_and_the_library_read_back
one tickets tests::tickets::the_accepted_texts_check_alike_at_tickets

# The builder writes the type of cofibrations where it is asked for the interval. Many of the texts have an interval.
builder=antt/crates/antt-elab/src/build.rs
sed -i 's/self\.node(at, Tm::I, 0)/self.node(at, Tm::F, 0)/' "$builder"
[[ $(git diff --numstat -- "$builder") == "1"$'\t'"1"$'\t'* ]] || { echo "The mistake isn't planted"; exit 1; }
build new-mistaken
git checkout --quiet "$base" -- "$tests"
build old-mistaken
git checkout --quiet HEAD -- "$tests" "$builder"
for which in old new; do
  log=$out/mistaken-$which.log
  if (cd antt/crates/antt-elab && "$out/$which-mistaken" --exact --include-ignored \
      tests::build::every_group_of_the_fixtures_and_the_library_is_rebuilt_the_same --nocapture) > "$log" 2>&1; then
    echo "- MISSED: a mistake in the builder, by the $which form" >> "$out/same.md"
    red=1
  elif grep -q '^test result: FAILED. 0 passed; 1 failed' "$log" && grep -q 'panicked at crates/antt-elab/src/tests/' "$log"; then
    echo "- noticed: a mistake in the builder, by the $which form, $(grep -c 'panicked at crates/antt-elab/src/tests/' "$log") times" >> "$out/same.md"
  else
    echo "- the $which form failed for another reason than the mistake in the builder" >> "$out/same.md"
    tail -n 20 "$log"
    red=1
  fi
done
rm "$out"/{old,new}{,-mistaken}
{ cat "$out/times.md"; echo; cat "$out/same.md"; } >> "$GITHUB_STEP_SUMMARY"
exit $red
