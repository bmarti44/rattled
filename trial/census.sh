#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Diagnostic sample on the original revision, after the uninstrumented comparisons.
set -euo pipefail
export LC_ALL=C CARGO_INCREMENTAL=0
root=$PWD out=$PWD/out work=${RUNNER_TEMP:?}/census
if [[ $1 == read ]]; then
  cp "$work/pids" "$out/"
  python3 -IB "$root/trial/census.py" read "$work" "$out"
  test -s "$out/counts.json"
  gzip -t "$out/calls.jsonl.gz"
  exit
fi
[[ $1 == run && ! -e $work ]]
mkdir -p "$work"/{tree,target,build,cache} "$out"
git archive 51d203163d8ddfee8e1acf7bab4550d4b9fff04a antt | tar xf - -C "$work/tree"
cd "$work/tree/antt"
export CARGO_TARGET_DIR=$work/target CARGO_BUILD_BUILD_DIR=$work/build ANTT_CACHE_DIR=$work/cache
python3 -IB "$root/trial/census.py" plant "$work" "$out"
cargo test --locked -p antt-elab --lib --no-run --message-format=json-render-diagnostics > "$work/elab.jsonl"
prog=$(jq -r 'select(.profile.test==true and .target.name=="antt_elab" and .executable!=null)|.executable' "$work/elab.jsonl")
[[ -x $prog && -d $CARGO_BUILD_BUILD_DIR ]]
cd crates/antt-elab
export CARGO_MANIFEST_DIR=$PWD
for test in tests::build::what_a_block_says_of_unfolding_is_rebuilt_the_same \
    tests::native_children::a_cache_keeps_the_built_in_modules \
    tests::faults::a_break_in_an_imported_module_rejects_the_file \
    tests::edits::a_record_that_is_used_though_what_it_read_has_changed_is_seen; do
  log=$out/sample-${test//::/.}.log
  "$prog" --include-ignored --exact --nocapture "$test" > "$log" 2>&1 &
  pid=$!
  printf '%s\t%s\n' "$pid" "$test" >> "$work/pids"
  wait "$pid" || { tail -35 "$log"; exit 1; }
  grep '^test result: ok. 1 passed; 0 failed;' "$log"
done
