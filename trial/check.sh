#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# shellcheck disable=SC2154 # workspace is from bootstrap/image.sh
set -euo pipefail
umask 022
export LC_ALL=C
root=$PWD
out=$root/observations
case ${1:?} in
  scripts)
    mkdir "$out"
    git rev-parse HEAD^ HEAD >"$out/revisions"
    git diff --exit-code HEAD^ HEAD -- rattle antt tools .github/workflows/tests.yml .github/actions
    grep -Fx '  USE_ANSWERS: ""' .github/workflows/tests.yml
    (cd tools/dev
     python3 -B -m unittest -v test_answer_runs test_answers test_answer_reads test_question test_merge test_arm64_shares.Workflow \
         test_shared_library.SharedLibrary.test_the_workflow_requires_the_comparison \
         test_target_proofs.TargetProofs.test_each_comparison_that_fails_uploads_its_notice \
         test_target_proofs.TargetProofs.test_only_the_cross_proof_jobs_can_consume_target_archives \
         test_shares.Compare.test_two_builds_can_have_used_one_answer test_shares.Workflow.test_what_the_steps_read_is_there \
         test_ci.Scripts.test_only_the_parts_can_say_where_the_time_of_proofs_goes test_receipts \
         test_self_test.SelfTest.test_gnu_time_gives_the_figures) 2>&1 | tee "$out/scripts"
    grep -E '^Ran [1-9][0-9]+ tests' "$out/scripts"
    grep -F 'test_at_merge_the_consumer_supplier_packs_and_week_must_still_stand' "$out/scripts" | grep ' ok$'
    grep -F 'test_new_week_after_history' "$out/scripts" | grep ' ok$'
    grep -F 'test_supplier_reruns_during_artifact_lookup' "$out/scripts" | grep ' ok$'
    exit ;;
  facade|arena) ;;
  *) exit 2 ;;
esac
cd rattle
# shellcheck disable=SC1091 # run from rattle/
source bootstrap/steps.sh
if [[ $1 == facade ]]; then
  lay_out_image
  (cd ../antt && rustup toolchain install)
else
  # Only this disposable copy gets a smaller arena. Never build a compiler from it.
  sed -i '/^pub fn address_space_limit() -> Option<usize> {/a\    if std::env::temp_dir().join("small-arena").is_file() { return Some(32 << 20); }' "$workspace/antt/crates/antt-appendvec/src/reserve.rs"
  cat "$root/trial/arena.rs" >> "$workspace/facade/src/check/answers/tests.rs"
fi
base=$PWD/$workspace
cd ../antt
unset RUSTFLAGS RUSTC_WRAPPER ANTT_CACHE_DIR
export CARGO_INCREMENTAL=0 CARGO_PROFILE_TEST_DEBUG=0 TMPDIR=$base
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_RUNNER="python3 -IB $root/trial/runner.py"
cargo test --manifest-path "$base/Cargo.toml" --lib -j 2 -- --test-threads=1 2>&1 | tee "$out/$1"
# Linux has the additional executable identity test.
minimum=46
if [[ $1 == arena ]]; then minimum=47; fi
awk -v n="$minimum" '/^test result: ok\. [0-9]+ passed; 0 failed; 0 ignored;/ && $4 >= n { seen=1 } END { exit !seen }' "$out/$1"
for name in two_calls_one_hit_one_smaller_limit_and_a_weekly_check too_long_for_the_original_mount_refuses_even_with_a_short_answer \
  a_restrictive_mask_cannot_hide_a_refusal process_fields_are_required_and_bound; do
  grep -F "::$name ... ok" "$out/$1"
done
if [[ $1 == arena ]]; then
  grep -F '::a_smaller_arena_refuses_a_previously_good_question ... ok' "$out/$1"
  # On macOS the rehearsal lacks GNU time. Linux must pass every case.
  if [[ $(uname -s) == Linux ]]; then grep -Fx OK "$out/scripts"; fi
fi
