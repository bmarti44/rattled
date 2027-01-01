#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
export LC_ALL=C CARGO_INCREMENTAL=0
root=$PWD out=$PWD/out work=${RUNNER_TEMP:?}/gate
mkdir -p "$out" "$work"
cd antt
rustup toolchain install
export ANTT_CACHE_DIR=$work/cache
# Execute the actual option selection alone. Check that both machines choose the intended sets.
# shellcheck disable=SC2034
SCOPE=()
TEST_SCOPE=()
eval "$(sed -n '/^TEST_SCOPE=(/,/^fi$/p' devloop.sh)"
stack() {
  local names=(a_declaration_keyed_inside_many_blocks_does_not_overflow_the_stack
    a_limit_refuses_dear_work_for_a_blank_as_a_limit the_end_of_the_stack_loses_no_run)
  cargo test --locked -p antt-elab "$@" --lib -- --include-ignored "${names[@]}" | tee "$work/stack"
  grep -q '^test result: ok. 3 passed; 0 failed;' "$work/stack"
  cargo test --locked -p antt-elab "$@" --test beneath -- --include-ignored
  cargo test --locked -p antt "$@" --test deep_recursion -- --include-ignored
}
if [[ $1 == arm || $1 == x86 ]]; then
  [[ $1 == arm && $(uname -m) == aarch64 || $1 == x86 && $(uname -m) == x86_64 ]]
  [[ ${#TEST_SCOPE[@]} == 18 ]]
  stack "${TEST_SCOPE[@]}"
  exit
fi
[[ $1 == oracle && $(uname -m) == x86_64 && ${#TEST_SCOPE[@]} == 18 ]]
base=51d203163d8ddfee8e1acf7bab4550d4b9fff04a
file=crates/antt/tests/incremental_oracle.rs
name=incremental_oracle_every_edit_of_the_fixture
par=tools/par-tests/par_tests.py
edits=$(wc -l < fixtures/surface/libraries/incr/EDITS.jsonl)
lscpu > "$out/lscpu"
cp "$file" "$work/changed"
# The middle build isolates the optimization settings from the change of schedule.
for version in old middle new; do
  options=("${TEST_SCOPE[@]}")
  case $version in
    old) git show "$base:antt/$file" > "$file"; options=() ;;
    middle) : ;;
    new) cp "$work/changed" "$file" ;;
  esac
  python3 -B "$par" build "$out/$version.json" -- --locked -p antt "${options[@]}" --test incremental_oracle
  program=$(jq -er 'if length==1 and .[0].name=="antt:incremental_oracle" then .[0].program else error("wrong program") end' "$out/$version.json")
  cp "$program" "$work/$version"
  "$work/$version" --list | grep ': test$' > "$out/$version.list"
  "$work/$version" --list --ignored | grep ': test$' > "$out/$version.ignored"
done
cmp "$file" "$work/changed"
cmp "$out/old.ignored" "$out/middle.ignored"
cmp "$out/old.list" "$out/middle.list"
cmp "$out/old.ignored" "$out/new.ignored"
# Check the actual lists, including their counts.
grep -Fxq "$name: test" "$out/old.list"
{ grep -Fxv "$name: test" "$out/old.list"; printf '%s: test\n' "${name}_"{1..4}; } | sort > "$work/list"
sort "$out/new.list" | cmp "$work/list" -
run() (
  local version=$1 pass=$2 threads=$3 dir=$out/$2-$1-$3
  local ids=() cases=("$name") bad=0
  if [[ $version == new ]]; then cases=("${name}_"{1..4}); fi
  mkdir "$dir"
  cd "$root/antt/crates/antt"
  export ANTT_ORACLE_THREADS=$threads CARGO_MANIFEST_DIR=$PWD ANTT_CACHE_DIR=$work/cache-$pass-$version-$threads
  date +%s.%N > "$dir/interval"
  for test in "${cases[@]}"; do
    /usr/bin/time -o "$dir/$test.time" -f '%e,%U,%S,%M,%x' "$work/$version" --exact --nocapture "$test" > "$dir/$test.log" 2>&1 &
    ids+=("$!")
  done
  for id in "${ids[@]}"; do wait "$id" || bad=1; done
  date +%s.%N >> "$dir/interval"
  for log in "$dir"/*.log; do
    grep -q '^test result: ok. 1 passed; 0 failed;' "$log" || { tail -20 "$log"; bad=1; }
    grep 'INCREMENTAL-ORACLE every edit' "$log"
  done
  [[ $bad == 0 ]]
  grep -h '^incr ' "$dir"/*.log | sort > "$dir/rows"
  [[ $(wc -l < "$dir/rows") == $((edits + threads)) && $(grep -c '(no edit)' "$dir/rows") == "$threads" ]]
  sha256sum "$dir/rows"
  cat "$dir"/*.time
  cmp "$out/1-old-$threads/rows" "$dir/rows"
)
run old 1 16
run middle 2 16
run new 2 16
run new 3 16
run middle 3 16
run old 4 16
# Check the pending 4-thread setting separately. Run the complete ordinary target through the real scheduling and accounts.
run old 1 4
run new 2 4
export ANTT_ORACLE_THREADS=4
for part in 1 2 3; do
  python3 -B "$par" run "$out/new.json" --share "$part/3" --times "$out/$part.tsv" --account "$out/$part.account"
done
python3 -B "$par" account "$out"/*.account
cargo fmt --check -p antt
cargo clippy --locked -p antt --test incremental_oracle -- -D warnings
