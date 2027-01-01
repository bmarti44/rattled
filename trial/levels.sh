#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# One disposable runner. No image, module, theorem, or compiler goes from one revision to the other.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR ANTT_RECORD RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES ANTT TIME
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS MODULE_FILES
[[ ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ ${GITHUB_REF:?} == refs/heads/trial/engine-profile && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 ]]
root=$PWD work=${RUNNER_TEMP:?}/engine-profile out=$PWD/times
[[ ${PART:?} == levels || $PART == refuse-ac ]]
base=51d203163d8ddfee8e1acf7bab4550d4b9fff04a
git merge-base --is-ancestor "$base" HEAD^
git diff --exit-code --quiet HEAD --
code=858577939b4e39d69cf86a07486a773333bdd9dd
declare -A tree=([old]=$work/old [new]=$work/new)
bazel() {
    local arm=$1 command=$2
    shift 2
    bazelisk --ignore_all_rc_files --batch "--output_base=$work/cache-$arm" "$command" \
        --lockfile_mode=error --repo_contents_cache= --disk_cache= --remote_cache= --incompatible_strict_action_env \
        --sandbox_default_allow_network=false --jobs=4 --@rules_rust//rust/toolchain/channel=nightly \
        --//bazel:rattle=//:bootstrapped --define=checked=off --noshow_loading_progress --noshow_progress \
        --experimental_ui_max_stdouterr_bytes=33554432 "$@"
}
case "$1" in
tests)
    (
        cd antt
        rustup toolchain install
        export CARGO_TARGET_DIR=$work/units CARGO_INCREMENTAL=0
        cargo test --locked -p antt-refiner -p antt-values -p antt-tactics 2>&1 | tee "$work/units.log"
        cargo test --locked --release -p antt-values --test antt_values_machine \
            --config profile.release.lto=false --config profile.release.codegen-units=16 2>&1 | tee "$work/release.log"
        cargo test --locked -p antt-elab --lib -- instances:: instance_binders:: 2>&1 | tee "$work/refine.log"
        cargo test --locked -p antt --test grind --test a_split_on_arithmetic_cost --test fixture_gate \
            --test kept_refusals --test crafted_runs_are_refused_in_words --test a_walk_that_cannot_hold_is_refused_at_once 2>&1 | tee "$work/grind.log"
        grep -E '^test result: ok\. [1-9]' "$work/units.log" "$work/refine.log" "$work/grind.log" "$work/release.log" > "$out/tests"
        grep -q 'a_sharper_bound_keeps_its_place_and_uses_its_first_proof ... ok' "$work/units.log"
        grep -q 'prefixes_follow_the_links_of_this_task ... ok' "$work/release.log"
        grep -q 'instances::.* \.\.\. ok' "$work/refine.log"
    )
    rm -rf -- "$work/units"
    ;;
compilers)
    for arm in old new; do
        if [[ $arm == old && $PART == refuse-ac ]]; then continue; fi
        rev=$base
        if [[ $arm == new ]]; then rev=$code; fi
        git clone --quiet --no-checkout --no-hardlinks . "${tree[$arm]}"
        git -C "${tree[$arm]}" checkout --quiet --detach "$rev"
        (
            cd "${tree[$arm]}"
            [[ ! -e rattle/build && $(git rev-parse HEAD) == "$rev" ]]
            tools/ci/get-compiler . '' "${2:?}"
            rattle/build/rattle --version
            sha256sum rattle/build/rattle | cut -d ' ' -f 1 > "$out/$arm.compiler"
            if [[ $arm == new ]]; then
                # Link the one-binary control to the exact same objects.
                mv rattle/build "$root/rattle/build"
                mkdir rattle/build
                cp "$root/rattle/build/rattle" rattle/build/
            else
                mv rattle/build/rattle "$work/old.bin"
                rm -rf rattle/build
                mkdir rattle/build
                mv "$work/old.bin" rattle/build/rattle
            fi
        )
    done
    if [[ $PART == levels ]] && cmp -s "$out/old.compiler" "$out/new.compiler"; then exit 1; fi
    ;;
compare)
    for arm in old new; do
        (
            cd "${tree[$arm]}/rattle"
            bazel "$arm" build --output_groups=verdict //tests/programs/reports:reports
            bazel "$arm" aquery --output=jsonproto \
                'mnemonic("Rattle(Logic|Contracts|Theorem|Verdict)", set(//bazel:checked_logic //library/core:core //tests/programs/reports:reports))' \
                > "$work/$arm.json"
        )
    done
    python3 -IB trial/pairs.py "$work" "$out"
    # As in verdict.sh, take the folders listed by the step, including its logic. This program lists no axioms.
    cd "$work/new/rattle"
    bazel new build @antt_src//:antt-core
    checker=$(bazel new cquery --output=files @antt_src//:antt-core)
    core=$work/cache-new/execroot/_main/$checker
    [[ -x $core ]]
    for arm in old new; do
        (
            cd "$work/cache-$arm/execroot/_main"
            made=${tree[$arm]}/rattle/bazel-bin/tests/programs/reports/reports
            [[ ! -s $made.verdict.axioms ]]
            mapfile -t rests < "$made.verdict.rests_on"
            [[ ${#rests[@]} -gt 1 ]]
            unread=$(find -L "${rests[@]:1}" -mindepth 1 -maxdepth 1 \
                \( -name no-module-files -o \( -type d ! -name long ! -name records ! -name carried \) \))
            [[ -z $unread ]]
            theorem=$(grep -rahoE "Program\.piece'[0-9]+\.theorem" "${rests[-1]}" | sort -u || true)
            "$core" --kernel both -j "$(nproc)" --step-limit 400000000000 --memory-limit 256GiB --arena-nodes 4000000000 \
                --allow-native-ext nat,char,string --allow-axioms Prim.Axiom.ac,Prim.Axiom.lem --show "${theorem:-Program.theorem}" \
                "${rests[@]:1}" > "$work/$arm.checked"
            grep -xE 'kernel: (new|proved)|passed' "$work/$arm.checked" > "$out/$arm.rechecked"
            [[ $(paste -sd, "$out/$arm.rechecked") == 'kernel: new,kernel: proved,passed' ]]
        )
    done
    cmp "$work/old.checked" "$work/new.checked"
    ;;
refusals)
    cd "$work/new/rattle"
    bazel new test --nocache_test_results --test_output=errors //tests/prover:refusals_test \
        //tests/prover:refused_records_test //tests/prover/axioms:refusals_test //tests/prover:cutoff_test \
        //tests/prover:unmet_test //tests/config:checked_test
    ;;
*) exit 2 ;;
esac
git diff --exit-code --quiet HEAD --
