#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Each complete old/new/new/old comparison stays on one runner. No probe in either build.
set -euo pipefail
export LC_ALL=C CARGO_INCREMENTAL=0
kind=$1 out=$PWD/out work=${RUNNER_TEMP:?}/abba
base=ba6f10f734af458e5d58a66e19168b4bf640dd44
tip=78f2ff721afb2d458eae6408a16fa229df925461
[[ $(git rev-parse HEAD^) == "$tip" ]]
mkdir "$work" "$out"
lscpu > "$out/machine"
case $kind in
  entry|arm) programs=(antt_elab) ;;
  oracle) programs=(incremental_oracle) ;;
  census) programs=(antt_elab incremental_oracle) ;;
  *) exit 2 ;;
esac
equality=tests::driver_prelude::the_drivers_load_the_same_prelude_that_a_fresh_session_elaborates
fixture=incremental_oracle_every_edit_of_the_fixture
broken=incremental_oracle_edits_behind_a_broken_proof

package() {
  case $1 in
    antt_elab) echo antt-elab ;;
    incremental_oracle) echo antt ;;
    *) exit 2 ;;
  esac
}

make_tests() (
  local version=$1 rev=$2 name prog
  local dir=$work/$version
  mkdir -p "$dir"/{tree,target,build}
  git archive "$rev" antt | tar xf - -C "$dir/tree"
  cd "$dir/tree/antt"
  export CARGO_TARGET_DIR=$dir/target CARGO_BUILD_BUILD_DIR=$dir/build
  # Take exactly the nine profile overrides of this revision's Linux test build.
  local -a flags=() selection
  for library in '"*"' antt-{appendvec,bytes,formats,matches,terms,text,tree,values}; do
    flags+=(--config "profile.dev.package.$library.opt-level=3")
  done
  for name in "${programs[@]}"; do
    selection=(--lib)
    if [[ $name == incremental_oracle ]]; then selection=(--test "$name"); fi
    cargo test --locked "${flags[@]}" -p "$(package "$name")" "${selection[@]}" --no-run \
      --message-format=json-render-diagnostics > "$dir/$name.jsonl"
    prog=$(jq -r --arg name "$name" 'select(.profile.test==true and .target.name==$name and .executable!=null)|.executable' "$dir/$name.jsonl")
    [[ -x $prog && -d $CARGO_BUILD_BUILD_DIR ]]
    cp "$prog" "$dir/$name"
    "$dir/$name" --list --format terse > "$out/$version.$name.list"
    "$dir/$name" --list --ignored --format terse > "$out/$version.$name.ignored"
    grep -q ': test$' "$out/$version.$name.list"
  done
)

if [[ $kind != arm ]]; then make_tests old "$base"; fi
make_tests new "$tip"
if [[ $kind != arm ]]; then
  for name in "${programs[@]}"; do
    cmp "$out/old.$name.ignored" "$out/new.$name.ignored"
    cp "$out/old.$name.list" "$work/want"
    if [[ $name == antt_elab ]]; then echo "$equality: test" >> "$work/want"; fi
    sort "$work/want" > "$work/expected"
    sort "$out/new.$name.list" | cmp - "$work/expected"
  done
fi

one_case() (
  local version=$1 dir=$2 name=$3 test=$4
  local dest=$out/$dir/${test//::/.}
  [[ -n $test && ! -e $dest.log ]]
  cd "$work/$version/tree/antt/crates/$(package "$name")"
  export ANTT_CACHE_DIR=$work/$dir-cache CARGO_MANIFEST_DIR=$PWD
  mkdir -p "$out/$dir" "$ANTT_CACHE_DIR"
  /usr/bin/time -o "$dest.time" -f '%e,%U,%S,%M,%x' \
    "$work/$version/$name" --include-ignored --exact --nocapture "$test" > "$dest.log" 2>&1 ||
    { tail -35 "$dest.log"; exit 1; }
  grep -q '^test result: ok. 1 passed; 0 failed;' "$dest.log" || { tail -20 "$dest.log"; exit 1; }
  printf '%s %s ' "$dir" "$test"
  cat "$dest.time"
)

checks() {
  one_case new checks antt_elab "$equality"
  one_case new checks antt_elab tests::build::what_a_block_says_of_unfolding_is_rebuilt_the_same
  one_case new checks antt_elab tests::native_children::a_cache_keeps_the_built_in_modules
  for case in a_declaration_keyed_inside_many_blocks_does_not_overflow_the_stack a_limit_refuses_dear_work_for_a_blank_as_a_limit the_end_of_the_stack_loses_no_run; do
    one_case new checks antt_elab "$(sed -n "s/^\\(.*::$case\\): test$/\\1/p" "$out/new.antt_elab.list")"
  done
}
run_entry() {
  local version=$1 dir=$2
  ANTT_SCOPED_DIGESTS="$work/$dir.scoped" one_case "$version" "$dir" antt_elab tests::build::every_group_of_the_fixtures_and_the_library_is_rebuilt_the_same
  sort "$work/$dir.scoped" > "$out/$dir/scoped"
  [[ $(wc -l < "$out/$dir/scoped") -gt 1000 ]]
  one_case "$version" "$dir" antt_elab tests::edits::every_edit_with_a_ticket_for_each_place
  grep -oh 'EDITS-UNDER-A-HOST .*' "$out/$dir"/tests.edits.*.log > "$out/$dir/edits"
  [[ $(wc -l < "$out/$dir/edits") == 1 ]]
}
run_oracle() {
  local version=$1 dir=$2 t
  for t in "${fixture}_"{1..4}; do one_case "$version" "$dir" incremental_oracle "$t"; done
  grep -h '^incr ' "$out/$dir/$fixture"_*.log | sort > "$out/$dir/edits"
  [[ $(grep -c '(no edit)' "$out/$dir/edits") == 16 ]]
  [[ $(wc -l < "$out/$dir/edits") == $((16 + $(wc -l < antt/fixtures/surface/libraries/incr/EDITS.jsonl))) ]]
}
run_census() {
  local version=$1 dir=$2
  one_case "$version" "$dir" incremental_oracle "$broken"
  grep '^incr ' "$out/$dir/$broken.log" | sort > "$out/$dir/broken"
  [[ $(grep -c '(no edit)' "$out/$dir/broken") == 16 ]]
  [[ $(wc -l < "$out/$dir/broken") == $((16 + 501)) ]]
  one_case "$version" "$dir" antt_elab tests::print::the_prints_of_the_accepted_fixtures_and_the_library_read_back
}

if [[ $kind == entry || $kind == arm ]]; then checks; fi
if [[ $kind == arm ]]; then exit 0; fi
export ANTT_ORACLE_THREADS=16
for dir in 1-old 2-new 3-new 4-old; do
  "run_$kind" "${dir#*-}" "$dir"
  case $kind in
    entry) rows=(scoped edits) ;;
    oracle) rows=(edits) ;;
    census) rows=(broken) ;;
  esac
  for row in "${rows[@]}"; do cmp "$out/1-old/$row" "$out/$dir/$row"; done
done
if [[ $kind == entry ]]; then
  for test in every_third_edit_at_ranges_of_a_hosts_text every_third_edit_with_one_ticket_for_each_group \
    every_third_edit_with_written_bodies_under_tickets a_record_that_is_used_though_what_it_read_has_changed_is_seen; do
    one_case new checks antt_elab "tests::edits::$test"
  done
elif [[ $kind == oracle ]]; then
  # The target's other non-ignored tests also exercise the changed snapshot code.
  grep -vxFf "$out/new.incremental_oracle.ignored" "$out/new.incremental_oracle.list" | sed -n 's/: test$//p' > "$work/all"
  grep -qx incremental_oracle_lib "$work/all"
  while IFS= read -r t; do
    case $t in
      "$fixture"_[1-4]|"$broken") continue ;;
    esac
    one_case new checks incremental_oracle "$t"
  done < "$work/all"
fi
