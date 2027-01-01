#!/usr/bin/env bash
# By the Rattled project. One runner. This is a timing experiment, not a full gate.
set -euo pipefail
out=$PWD/out runner=$PWD/trial/pieces.py
work=$(mktemp -d "${RUNNER_TEMP:?}/pieces.XXXXXX")
mkdir -p "$out" "$work/one"
lscpu > "$out/machine"
git rev-parse HEAD > "$out/commit"
python3 -B tools/dev/test_ci.py Scripts.test_check_tests_the_tools_if_a_script_changes_that_their_tests_run \
  Scripts.test_the_last_job_adds_up_what_the_machines_of_antts_gate_ran \
  Scripts.test_antts_gate_has_run_only_if_none_of_its_jobs_was_skipped
cd antt
rustup toolchain install
python3 -B tools/test_tools.py
python3 -B tools/par-tests/par_tests.py --cases
export CARGO_INCREMENTAL=0 CARGO_TARGET_DIR=$work/one/target CARGO_BUILD_BUILD_DIR=$work/one/build ANTT_CACHE_DIR=$work/cache
# shellcheck disable=SC2034
SCOPE=(--workspace --locked)
TEST_SCOPE=()
eval "$(sed -n '/^TEST_SCOPE=(/,/^fi$/p' devloop.sh)"
[[ ${#TEST_SCOPE[@]} == 20 ]]
tools=tools/par-tests
list=$work/one/test-programs.json
python3 -B "$tools/par_tests.py" build "$list" --times "$out/build.tsv" -- "${TEST_SCOPE[@]}"
python3 -B "$tools/handed.py" pack "$work/one" "$work/programs.tar.zst"
sum=$(sha256sum "$work/programs.tar.zst" | cut -d' ' -f1)
/usr/bin/time -v -o "$out/list.time" python3 -B "$tools/histories.py" list "$list" "$sum" "$out/required.json"
# The builder and receiver use the same paths. Leave none of the build behind to mask a missing file.
rm -rf "$work/one"
mkdir "$work/one"
/usr/bin/time -v -o "$out/take.time" python3 -B "$tools/handed.py" take "$work/one" "$work/programs.tar.zst" "$sum"
python3 -B "$runner" "$out" "$list" "$sum"
python3 -B "$tools/histories.py" check "$out/focus.json" 3 "$out"/account-?.json
cargo fmt --check -p antt -p antt-elab -p antt-process-sys
cargo clippy --locked --workspace --all-targets -- -D warnings
