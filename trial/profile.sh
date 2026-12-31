#!/usr/bin/env bash
# profile.sh: where the processor time of AnTT's two largest test programs goes. Each of the longest tests runs alone, twice, and is
# stopped after a time: once under perf, and once with the cache's own words on which modules are elaborated and which are taken.
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
root=$PWD kept=$PWD/kept work=$HOME/.cache/antt-trial
mkdir -p "$kept" "$work"
sudo apt-get -qq update
sudo apt-get -qq install -y "linux-tools-$(uname -r)" linux-tools-common > /dev/null
sudo sysctl -q kernel.perf_event_paranoid=-1 kernel.kptr_restrict=0
perf --version
lscpu | grep 'Model name'

export CARGO_TARGET_DIR=$work/target CARGO_BUILD_BUILD_DIR=$work/build ANTT_CACHE_DIR=$work/antt-cache CARGO_INCREMENTAL=0
cd antt
rustup toolchain install
program() { # ARGUMENTS: builds the test program, and prints where it lies. Frame pointers let perf follow the calls.
  cargo test --locked "$@" --no-run --message-format=json-render-diagnostics \
    --config 'build.rustflags=["-Cforce-frame-pointers=yes"]' > "$work/messages.json"
  jq -r 'select(.executable and .profile.test).executable' "$work/messages.json" | tail -n 1
}
unit=$(program -p antt-elab --lib)
oracle=$(program -p antt --test incremental_oracle)
echo "$unit $oracle"

one() { # NAME FOLDER PROGRAM ARGUMENTS...
  local name=$1 folder=$2
  shift 2
  echo "== $name"
  ( cd "crates/$folder"
    # (perf stat counts the user's and the system's time and the page faults of all that ran, also if it was stopped)
    perf stat -o "$kept/$name.stat" -e task-clock,page-faults,context-switches \
      perf record -q -F 199 -e cpu-clock --call-graph fp -o "$work/perf.data" \
      timeout -s INT 120 "$@" > "$work/said" 2>&1 || true
    tail -n 3 "$work/said" )
  grep -E 'task-clock|page-faults|seconds' "$kept/$name.stat" || true
  perf script -i "$work/perf.data" -F tid,ip,sym 2> /dev/null | python3 "$root/trial/fold.py" "$kept/$name.folded" > "$kept/$name.txt"
  rm -f "$work/perf.data"
  head -n 45 "$kept/$name.txt"
  ( cd "crates/$folder"
    ANTT_CACHE_DEBUG=1 timeout -s KILL 60 "$@" 2>&1 | grep -aoE 'antt: cache: [^ ]+: [a-z, ]+' | sort | uniq -c | sort -rn > "$kept/$name.modules" || true )
  echo "-- what became of modules in 60 s: $(awk '{ n += $1 } END { print n + 0 }' "$kept/$name.modules") lines"
  head -n 12 "$kept/$name.modules"
}
t=(--include-ignored --nocapture --exact)
one edits antt-elab "$unit" "${t[@]}" tests::edits::every_edit_with_a_ticket_for_each_place
one build antt-elab "$unit" "${t[@]}" tests::build::every_group_of_the_fixtures_and_the_library_is_rebuilt_the_same
one live_names antt-elab "$unit" "${t[@]}" tests::ide::live_names_agree_with_a_fresh_replay_everywhere
one prints antt-elab "$unit" "${t[@]}" tests::print::the_prints_of_the_accepted_fixtures_and_the_library_read_back
one fillings antt-elab "$unit" "${t[@]}" tests::fillings::the_names_noted_are_those_of_the_binders_in_scope
one term_names antt-elab "$unit" "${t[@]}" tests::term_names::the_walk_of_a_file_and_the_scope_checker_agree
one end_of_the_stack antt-elab "$unit" "${t[@]}" tests::faults::the_end_of_the_stack_loses_no_run
one tickets antt-elab "$unit" "${t[@]}" tests::tickets::the_accepted_texts_check_alike_at_tickets
one no_group antt-elab "$unit" "${t[@]}" tests::modules::no_group_of_any_fixture_or_library_module_is_malformed_and_each_takes_a_key
one all_short_ones antt-elab "$unit" --nocapture --skip tests::edits:: --skip tests::tickets:: --skip tests::build::every --skip tests::ide::live \
  --skip tests::print::the_prints --skip tests::fillings --skip tests::term_names --skip tests::faults --skip no_group_of
one oracle_every_edit antt "$oracle" "${t[@]}" incremental_oracle_every_edit_of_the_fixture
one oracle_broken_proof antt "$oracle" "${t[@]}" incremental_oracle_edits_behind_a_broken_proof
one oracle_lib antt "$oracle" "${t[@]}" incremental_oracle_lib
zstd -q --rm "$kept"/*.folded
