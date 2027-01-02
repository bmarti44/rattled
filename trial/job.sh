#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Only the checker and its proof differ. No generator build, no released or shared proof outputs.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR ANTT_RECORD RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES ANTT TIME LLVM_PROFILE_FILE
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS MODULE_FILES ENGINE_REPLAY ENGINE_WRITE
[[ ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ ${GITHUB_REF:?} == refs/heads/trial/twenty-checker-3 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 ]]
pair=${RUNNER_TEMP:?}/checker out=$PWD/times
[[ $pair =~ ^/[A-Za-z0-9_./-]+$ && "$pair/" != "$PWD/"* ]]
a=eb1c0d0c99070bfa057cd4346a8e2c7f7894259e
c=263f4c55b0396fb131f9d1644c52c8cb861dabad
[[ $(git rev-parse HEAD^ HEAD~2 | xargs) == "$c $a" ]]
git diff --exit-code --quiet HEAD --
arm=${2:-}
case $arm in A|C|'') ;; *) exit 2;; esac

bazel() (
    local cmd=$1
    shift
    cd "$pair/${arm:?}/rattle"
    bazelisk --ignore_all_rc_files --batch "--output_base=$pair/base-$arm" "$cmd" \
        --lockfile_mode=error --repo_contents_cache= --disk_cache= --remote_cache= --remote_executor= \
        --incompatible_strict_action_env --sandbox_default_allow_network=false --jobs=4 \
        --@rules_rust//rust/toolchain/channel=nightly --//bazel:rattle=//:bootstrapped --//bazel:antt=//:build/antt \
        --define=checked=off --define=proof_times=on --noshow_loading_progress --noshow_progress \
        --color=no --curses=no --experimental_ui_max_stdouterr_bytes=33554432 "$@"
)

case $1 in
check)
    [[ ! -e $pair && ! -e $out && ! -e differs && ! -e rattle/build ]]
    diff <(git diff --name-only HEAD^ HEAD | grep -v '^trial/') <(echo .github/workflows/diff.yml)
    diff <(git diff --name-only "$a" "$c") <(printf '%s\n' rattle/logic/checker/src/{Proofs/Tests,Tests}.antt)
    mkdir "$pair" "$out"
    git rev-parse HEAD HEAD^ HEAD~2 > "$out/pins"
    python3 -IB trial/test_trial.py
    ;;
tools)
    for arm in A C; do
        rev=$a
        if [[ $arm == C ]]; then rev=$c; fi
        mkdir "$pair/$arm"
        git archive "$rev" rattle antt x86-model | tar xf - -C "$pair/$arm"
        install -D -m 700 rattle/build/rattle "$pair/$arm/rattle/build/rattle"
    done
    sha256sum rattle/build/rattle > "$out/compiler"
    cmp "$pair/A/rattle/build/rattle" "$pair/C/rattle/build/rattle"
    # The acquire step made this build folder in the ephemeral checkout.
    [[ -d rattle/build && ! -L rattle/build ]]
    rm -rf rattle/build
    mkdir "$pair/cli"
    git archive "$a" antt | tar xf - -C "$pair/cli"
    python3 -IB trial/kernels.py "$pair/cli"
    # Exclude generated directories in the bootstrap checkout by comparing to the clean archive.
    diff --no-dereference -qr "$pair/A/antt" "$pair/cli/antt" > "$out/cli" || [[ $? == 1 ]]
    [[ $(wc -l < "$out/cli") == 1 ]]
    grep 'antt-core/src/direct.rs' "$out/cli"
    (
        cd "$pair/cli/antt"
        rustup toolchain install
        cargo fetch --locked --target x86_64-unknown-linux-gnu
        cargo build --locked --offline --release --jobs 4 --target-dir "$pair/cargo" \
            --target x86_64-unknown-linux-gnu -p antt-core -p antt --bin antt-core --bin antt
    )
    bin=$pair/cargo/x86_64-unknown-linux-gnu/release
    mv "$bin/antt-core" "$pair/core"
    for arm in A C; do install -m 700 "$bin/antt" "$pair/$arm/rattle/build/antt"; done
    sha256sum "$bin/antt" "$pair/core" >> "$out/compiler"
    rm -rf "$pair/cargo" "$pair/cli"
    ;;
theorems)
    # One large theorem at a time. Dependencies already built by this arm stay on disk.
    : > "$pair/$arm.log"
    : > "$pair/$arm.spawns"
    for label in //library/core:core //library/std:std //compiler/resolve:resolve; do
        bazel build --execution_log_json_file="$pair/one.spawns" --output_groups=crate_theorem "$label" \
            >> "$pair/$arm.log" 2>&1 || { tail -60 "$pair/$arm.log" |cut -c1-250; exit 1; }
        cat "$pair/one.spawns" >> "$pair/$arm.spawns"
        rm "$pair/one.spawns"
        cmp "$pair/$arm/rattle/bazel-bin/rattle" "$pair/A/rattle/build/rattle"
    done
    grep -E '^(INFO: From |proof-family-v1 )' "$pair/$arm.log" | gzip > "$out/$arm.families.gz"
    ;;
compare)
    mkdir differs
    python3 -IB trial/compare.py "$pair" "$out" "$PWD/differs"
    ;;
reach)
    before=$pair/A/rattle/bazel-bin after=$pair/C/rattle/bazel-bin
    mapfile -d '' -t roots < <(find -L "$after/compiler" "$after/library" -type d -name '*.cache' -print0)
    [[ ${#roots[@]} -gt 0 ]]
    status=0
    for path in compiler/front_logic.logic bazel/checked_logic.logic; do
        other=compiler/front_logic.logic
        if [[ $path == "$other" ]];then other=bazel/checked_logic.logic;fi
        log=$out/${path##*/}.reach
        python3 -IB trial/reaches.py --before "$before/$path:$before/$other" --after "$after/$path:$after/$other" \
            --also RattleGenerated.Linking.GoalOf --also RattleChecker.Generics.Evidence.relaxed_by \
            "${roots[@]}" | tee "$log" || status=1
        # One that every goal leads to, and one that none does
        [[ $(grep -Fc 'GoalOf asked for | REACHED' "$log") == 2 ]] || status=1
        [[ $(grep -Fc 'relaxed_by asked for | not reached' "$log") == 2 ]] || status=1
        grep -F 'RattleChecker.Tests.refusal' "$log" || status=1
    done
    exit "$status"
    ;;
kernels)
    python3 -IB trial/kernels.py "$pair" "$out" "$arm"
    ;;
refusals)
    # The checker tests include every numbered refusal, both acceptance paths and nearby negatives.
    targets=(//logic/checker/tests:tests_test //tests/prover:refusals_test //tests/prover:refused_records_test
             //tests/prover:cutoff_test //tests/prover:unmet_test //tests/prover/axioms:refusals_test
             //tests/prover/scalars/width:refusals_test //tests/unproved:refusals_test)
    bazel test --nocache_test_results --keep_going --test_output=errors \
        --execution_log_json_file="$pair/$arm.tests.spawns" "${targets[@]}"
    printf '%s\n' "${targets[@]}" > "$out/$arm.tests"
    # The first target has each numbered refusal as a theorem. How many steps does each take, also one that fails late?
    python3 -IB trial/kernels.py "$pair" "$out" "$arm" tests
    ;;
*) exit 2;;
esac
