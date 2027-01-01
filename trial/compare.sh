#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Only one runner for each comparison. No prelude clocks or debug counters in either executable.
set -euo pipefail
export LC_ALL=C CARGO_INCREMENTAL=0
kind=$1 out=$PWD/out work=${RUNNER_TEMP:?}/abba
mkdir -p "$out" "$work"
cd antt
rustup toolchain install
export CARGO_TARGET_DIR=$work/target CARGO_BUILD_BUILD_DIR=$work/build ANTT_CACHE_DIR=$work/cache
base=ba6f10f734af458e5d58a66e19168b4bf640dd44
lscpu > "$out/machine"
# shellcheck disable=SC2034
SCOPE=()
TEST_SCOPE=()
eval "$(sed -n '/^TEST_SCOPE=(/,/^fi$/p' devloop.sh)"
[[ ${#TEST_SCOPE[@]} == 18 ]]
case $kind in
  oracle) flags=(-p antt --test incremental_oracle); package=antt; name=incremental_oracle ;;
  entry|arm) flags=(-p antt-elab --lib); package=antt-elab; name=antt_elab ;;
  *) exit 2 ;;
esac
make_test() {
  local version=$1 prog
  cargo test --locked "${TEST_SCOPE[@]}" "${flags[@]}" --no-run --message-format=json-render-diagnostics > "$work/build"
  prog=$(jq -r --arg name "$name" 'select(.profile.test==true and .target.name==$name and .executable!=null)|.executable' "$work/build")
  [[ -x $prog ]]
  cp "$prog" "$work/$version"
  "$work/$version" --list --format terse > "$out/$version.list"
  "$work/$version" --list --ignored --format terse > "$out/$version.ignored"
}
if [[ $kind != arm ]]; then
  git restore --source="$base" --worktree -- .
  make_test old
  git restore --source=HEAD --worktree -- .
fi
git diff --exit-code HEAD -- .
make_test new
equality=tests::driver_prelude::the_drivers_load_the_same_prelude_that_a_fresh_session_elaborates
if [[ $kind != arm ]]; then
  cmp "$out/old.ignored" "$out/new.ignored"
  cp "$out/old.list" "$work/want"
  if [[ $kind == entry ]]; then echo "$equality: test" >> "$work/want"; fi
  sort "$work/want" > "$work/expected"
  sort "$out/new.list" | cmp - "$work/expected"
fi

one_case() (
  local version=$1 dir=$2 test=$3
  cd "crates/$package"
  export ANTT_CACHE_DIR="$work/$dir-cache" CARGO_MANIFEST_DIR=$PWD
  mkdir -p "$out/$dir"
  local log=$out/$dir/$test.log
  /usr/bin/time -o "$out/$dir/$test.time" -f '%e,%U,%S,%M,%x' \
    "$work/$version" --include-ignored --exact --nocapture "$test" > "$log" 2>&1 || { tail -35 "$log"; exit 1; }
  grep -q '^test result: ok. 1 passed; 0 failed;' "$log" || { tail -20 "$log"; exit 1; }
  printf '%s %s ' "$dir" "$test"
  cat "$out/$dir/$test.time"
)

# Warm and cold comparisons use the same complete test lists, test inputs and processor count.
run_entry() {
  local version=$1 dir=$2
  ANTT_SCOPED_DIGESTS="$work/$dir.scoped" one_case "$version" "$dir" tests::build::every_group_of_the_fixtures_and_the_library_is_rebuilt_the_same
  sort "$work/$dir.scoped" > "$out/$dir/scoped"
  [[ $(wc -l < "$out/$dir/scoped") -gt 1000 ]]
  one_case "$version" "$dir" tests::print::the_prints_of_the_accepted_fixtures_and_the_library_read_back
  one_case "$version" "$dir" tests::edits::every_edit_with_a_ticket_for_each_place
  grep '^EDITS-UNDER-A-HOST ' "$out/$dir"/tests::edits::*.log > "$out/$dir/edits"
}
run_oracle() {
  local version=$1 dir=$2 t
  local every=incremental_oracle_every_edit_of_the_fixture broken=incremental_oracle_edits_behind_a_broken_proof
  export ANTT_ORACLE_THREADS=16
  for t in "${every}_"{1..4} "$broken"; do one_case "$version" "$dir" "$t"; done
  grep -h '^incr ' "$out/$dir/$every"_*.log | sort > "$out/$dir/edits"
  grep -h '^incr ' "$out/$dir/$broken.log" | sort > "$out/$dir/broken"
  [[ $(wc -l < "$out/$dir/edits") == $((16 + $(wc -l < fixtures/surface/libraries/incr/EDITS.jsonl))) ]]
  for t in edits broken; do [[ $(grep -c '(no edit)' "$out/$dir/$t") == 16 ]]; done
  [[ $(wc -l < "$out/$dir/broken") -gt 16 ]]
}
if [[ $kind != oracle ]]; then
  one_case new checks "$equality"
  one_case new checks tests::build::what_a_block_says_of_unfolding_is_rebuilt_the_same
  one_case new checks tests::native_children::a_cache_keeps_the_built_in_modules
  for case in a_declaration_keyed_inside_many_blocks_does_not_overflow_the_stack a_limit_refuses_dear_work_for_a_blank_as_a_limit the_end_of_the_stack_loses_no_run; do
    one_case new checks "$(sed -n "s/^\\(.*::$case\\): test$/\\1/p" "$out/new.list")"
  done
fi
if [[ $kind == arm ]]; then exit; fi
for dir in 1-old 2-new 3-new 4-old; do
  "run_$kind" "${dir#*-}" "$dir"
done
for dir in 2-new 3-new 4-old; do
  cmp "$out/1-old/edits" "$out/$dir/edits"
  if [[ $kind == entry ]]; then
    cmp "$out/1-old/scoped" "$out/$dir/scoped"
  else
    cmp "$out/1-old/broken" "$out/$dir/broken"
  fi
done
if [[ $kind == entry ]]; then
  for test in every_third_edit_at_ranges_of_a_hosts_text every_third_edit_with_one_ticket_for_each_group \
    every_third_edit_with_written_bodies_under_tickets a_record_that_is_used_though_what_it_read_has_changed_is_seen; do
    one_case new checks "tests::edits::$test"
  done
else
  # The target's other non-ignored tests also use the changed snapshot code.
  while IFS= read -r t; do
    case $t in
      incremental_oracle_every_edit_of_the_fixture_*|incremental_oracle_edits_behind_a_broken_proof) continue ;;
    esac
    one_case new checks "$t"
  done < <(grep -vxFf "$out/new.ignored" "$out/new.list" | sed -n 's/: test$//p')
fi
