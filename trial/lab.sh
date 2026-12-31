#!/usr/bin/env bash
# lab.sh walks     the walks oracle with named parts (walks.patch): lints it, and times each part, tree and case
# lab.sh imports   four of the longest unit tests of antt-elab with three ways to get a text's imports (imports.patch):
#                  before (elaborated for each drive), first (by a text's first drive alone), shared (once in each test)
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
root=$PWD
mkdir -p kept
git apply "trial/$1.patch"
work=$HOME/.cache/antt-trial
mkdir -p "$work"
export CARGO_TARGET_DIR=$work/target ANTT_CACHE_DIR=$work/antt-cache CARGO_INCREMENTAL=0
cd antt
rustup toolchain install
TIMEFORMAT='%R s by the clock, %U s of user and %S s of system time'

# Builds the test program that the arguments name, and prints where it lies.
program() {
  cargo test --locked "$@" --no-run --message-format=json-render-diagnostics > "$work/$1.json"
  jq -r 'select(.executable and .profile.test).executable' "$work/$1.json" | tail -n 1
}

if [[ $1 == walks ]]; then
  oracle=$(program -p antt --test walks_oracle)
  cd crates/antt
  "$oracle" --list --format terse
  [[ -z $("$oracle" --list --ignored --format terse) ]]
  status=0
  part() { # PART: runs it as par_tests.py does
    { time "$oracle" --include-ignored --exact "$1" --logfile "$root/kept/$1.log"; } > "$root/kept/$1.out" 2>&1
  }
  part whole_trees & trees=$!
  for round in 0 1 2 3 4 5; do part "round_$round" || status=1; done
  wait "$trees" || status=1
  tail -n 40 "$root"/kept/*.out "$root"/kept/*.log
  "$oracle" --exact nothing
  cd ../..
  cargo clippy --locked -p antt --test walks_oracle -- -D warnings
  exit "$status"
fi

tests=$(program -p antt-elab --lib)
cd crates/antt-elab
t=tests::tickets
status=0
for ways in before first shared; do
  echo "== $ways"
  { time LAB_IMPORTS=$ways "$tests" --include-ignored --nocapture -Zunstable-options --report-time --exact \
    $t::the_accepted_texts_check_alike_at_one_ticket $t::the_accepted_texts_check_alike_at_one_range \
    $t::the_accepted_texts_check_alike_with_written_bodies_under_tickets \
    $t::after_an_edit_the_records_come_back_at_the_new_tickets; } > "$root/kept/$ways" 2>&1 || status=1
  grep -E 'AT-TICKETS|AS-TEXTS|^test |by the clock|panicked' "$root/kept/$ways"
done
exit "$status"
