#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# One arm per runner. Keep the sources and toolchain of run 53204614019.
set -euo pipefail
arm=${ARM:?} phase=${1:?} root=$PWD work=${RUNNER_TEMP:?}/image-control
[[ $arm == A || $arm == C ]]
[[ ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ ${GITHUB_REF:?} == refs/heads/trial/twenty-image-control && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 ]]
git -C "$root" diff --exit-code --quiet HEAD -- antt
unset RUSTFLAGS CARGO_ENCODED_RUSTFLAGS ANTT ANTT_CACHE_DIR RUSTC_WRAPPER RUSTC_WORKSPACE_WRAPPER
export LC_ALL=C CARGO_INCREMENTAL=0 CARGO_BUILD_JOBS=4
host=x86_64-unknown-linux-gnu
out=$root/results/$phase
mkdir -p "$out"
cd antt

if [[ $phase == prepare ]]; then
    mkdir "$work"
    # Leave four minutes of the job for a final partial log and artifact upload.
    echo "$((EPOCHSECONDS + 94 * 60))" > "$work/deadline"
    rustup toolchain install
    rustc -vV | tee "$out/toolchain"
    lscpu > "$out/cpu"
    git rev-parse HEAD:antt > "$out/antt"
    sha256sum Cargo.lock devloop.sh tools/cfg/*.toml > "$out/inputs"
    cargo fetch --locked --target "$host"
    exit 0
fi

# Keep both the dev and release controls on the same checkout. RUSTFLAGS would silently
# mask a Cargo config's flags, so take the cfg from its own file and check the spelling.
cfg() {
    local value
    value=$(sed -n 's/^rustflags = \["\(.*\)"\]$/\1/p' "tools/cfg/$1.toml")
    [[ $value == "--cfg=antt_${1//-/_}" ]] || return 1
    echo "$value"
}

# The gate uses these dev settings for its normal stack and refusal tests. The baseline
# gets no flags or unit overrides. The C overlay only changes the two variables under test.
dev() {
    TEST_SCOPE=()
    # shellcheck disable=SC2034
    SCOPE=()
    eval "$(sed -n '/^TEST_SCOPE=(/,/^fi$/p' devloop.sh)"
    [[ ${#TEST_SCOPE[@]} == 18 ]]
    opts=("${TEST_SCOPE[@]}")
    flags=()
    if [[ $arm == C ]]; then
        opts+=(--config profile.dev.package.antt-elab.codegen-units=4)
        flags+=(-Ctarget-cpu=x86-64-v3)
    fi
    bin=debug
}

# Exact check.sh gate configuration, including the two passes disabled for the image
# and the second kernel. A takes the release profile's default one elaborator unit.
release() {
    opts=(--release --target "$host" --config "profile.release.lto='fat'" --config profile.release.codegen-units=1)
    mapfile -t flags < <(grep -o -- '-C[^"]*' ../rattle/bazel/rust.bzl)
    [[ ${#flags[@]} == 2 ]]
    if [[ $arm == C ]]; then
        opts+=(--config profile.release.package.antt-elab.codegen-units=4)
        flags+=(-Ctarget-cpu=x86-64-v3)
    fi
    flags+=("$recheck")
    bin=$host/release
}

result=0
deadline=$(< "$work/deadline")
recheck=$(cfg recheck)
case $phase in
    gate|audits) dev; target=gate ;;
    original|rest) release; target=original ;;
    dual) dev; flags+=("$recheck"); target=dual ;;
    *) exit 2 ;;
esac
export CARGO_TARGET_DIR="$work/$target" ANTT_CACHE_DIR="$work/cache-$phase"
mkdir "$ANTT_CACHE_DIR"
if ((${#flags[@]})); then export RUSTFLAGS="${flags[*]}"; fi
printf '%s\n' "${opts[@]}" "${flags[@]}" > "$out/arguments"
# Tests write under Cargo's target and privately in ANTT_CACHE_DIR. Keep just text in results.
# Keep running after a failure. Every bad exit and every empty selection still fails the step.
run() {
    local name=$1 code=0 left=$((deadline - EPOCHSECONDS))
    shift
    printf '%q ' "$@" > "$out/$name.command"
    printf '\n' >> "$out/$name.command"
    echo "== $arm $phase $name"
    if ((left <= 0)); then
        printf '%s\t124\n' "$name" | tee -a "$out/exits.tsv"
        exit 124
    fi
    timeout --kill-after=15s "${left}s" "$@" 2>&1 | tee "$out/$name.log" || code=$?
    printf '%s\t%s\n' "$name" "$code" | tee -a "$out/exits.tsv"
    if ((code)); then result=1; fi
}
require() {
    local name=$1
    shift
    if ! "$@"; then
        echo "missing or incomplete evidence for $name" | tee -a "$out/missing"
        result=1
    fi
}
tests() {
    local name=$1
    shift
    run "$name" cargo test --no-fail-fast --offline --locked --jobs 4 "${opts[@]}" "$@"
    require "$name" grep -Eq '^test result: ok\. [1-9][0-9]* passed; 0 failed;' "$out/$name.log"
}
stack() {
    local names=(a_declaration_keyed_inside_many_blocks_does_not_overflow_the_stack
        a_limit_refuses_dear_work_for_a_blank_as_a_limit the_end_of_the_stack_loses_no_run)
    tests stack -p antt-elab --lib -- --include-ignored "${names[@]}"
    require stack grep -q '^test result: ok\. 3 passed;' "$out/stack.log"
}
deep() {
    tests deep -p antt --test deep_recursion -- --include-ignored
    require deep grep -q '^test result: ok\. 2 passed;' "$out/deep.log"
}
beneath() {
    tests beneath -p antt-elab --test beneath -- --include-ignored
    require beneath grep -q '^test result: ok\. 17 passed;' "$out/beneath.log"
}
refusals() {
    tests refusals -p antt --test kept_refusals --test crafted_runs_are_refused_in_words \
        --test a_walk_that_cannot_hold_is_refused_at_once -- --include-ignored
    # shellcheck disable=SC2016 # $4 is the test count in awk.
    require refusals awk '/^test result: ok\. [1-9]/ {n++; total+=$4} END {exit !(n==3 && total==5)}' "$out/refusals.log"
}
kernels() {
    local test
    tests kernels -p antt-judge -p antt-proved -p antt-proved-kernel -p antt-proved-store -p antt-proved-wide --tests
    for test in antt_judge_{cheap,door,rules_typed,runs,sessions} antt_proved_{far,sessions,threads,ulimit}; do
        require "$test" grep -Eq "Running .*/$test-[[:xdigit:]]+" "$out/kernels.log"
    done
    require kernels awk '/^test result: ok\. [1-9]/ {n++} END {exit !(n>=9)}' "$out/kernels.log"
    tests margin -p antt-native --test nat_fits_the_stack_margin
    tests pair -p antt-text --test two_kernels
    # These two programs have harness=false. Each executes its own subprocess assertions.
    run no_room cargo test --offline --locked --jobs 4 "${opts[@]}" -p antt-terms --test no_room_for_the_large_stack
    require no_room grep -Fq 'Running tests/no_room_for_the_large_stack.rs' "$out/no_room.log"
}
# Make the library afresh and give both kernels the very same files.
# None of the commands in another phase reads this cache.
both() {
    local dir=$CARGO_TARGET_DIR/$bin here=$work/finished-$phase
    run checkers cargo build --offline --locked --jobs 4 "${opts[@]}" -p antt -p antt-core --bins
    mkdir "$here"
    run make env ANTT_CACHE_DIR="$here" "$dir/antt" check -j 1 lib
    find "$here" -type f -name '*.oantt' -print0 | sort -z | xargs -0 -r sha256sum > "$out/modules"
    require modules test -s "$out/modules"
    run both "$dir/antt-core" --kernel both --allow-native-ext nat,char,string \
        --allow-axioms Prim.Axiom.lem,Prim.Axiom.ac --show std.Nat.add_comm "$here"
    require new grep -Fxq 'kernel: new' "$out/both.log"
    require proved grep -Fxq 'kernel: proved' "$out/both.log"
    require both grep -Fxq 'passed' "$out/both.log"
    require statement grep -Fq '"std.Nat.add_comm" :' "$out/both.log"
    require axioms grep -Fq 'axioms: none' "$out/both.log"
}
case $phase in
    gate)
        stack
        beneath
        deep
        refusals
        kernels
        tests core -p antt-core --tests
        require core grep -Fq 'the_kernel_that_was_asked_for_checks ... ok' "$out/core.log"
        both
        tests host -p antt-elab --test a_kernel_that_a_host_gives --test the_kernels_ok_on_a_library
        run uncaught cargo test --offline --locked --jobs 4 "${opts[@]}" -p antt-elab --test uncaught_limit
        require uncaught grep -Fq 'Running tests/uncaught_limit.rs' "$out/uncaught.log"
        ;;
    original)
        # Keep these comparisons visibly red if either arm fails any original assertion.
        stack
        deep
        ;;
    rest)
        # The same release target as original. Run even after the diagnostic failures.
        beneath
        refusals
        kernels
        both
        ;;
    dual)
        # Change only antt_recheck relative to gate. In particular keep both test profiles at opt-level 1.
        stack
        deep
        ;;
    audits)
        tests limits -p antt-elab --lib -- limit refused refusal refuse budget stack cutoff damaged corrupt
        tests cli -p antt --test cli_address_space_limit --test cli_import_at_a_limit \
            --test the_stack_budget_has_no_default --test makers_that_take_the_stack_budget \
            --test cli_memory_limit --test cli_process_memory --test elim_known_limit_words
        # The three judge builds and two release checks as in devloop.sh, with no dev library overrides.
        opts=()
        for mode in plain-way lower-at-once any-unix; do
            option=$(cfg "$mode")
            audit_flags=("${flags[@]}" "$option")
            export RUSTFLAGS="${audit_flags[*]}"
            tests "$mode" -p antt-judge
            if [[ $mode == any-unix ]]; then tests values -p antt-values; fi
        done
        unset RUSTFLAGS
        if ((${#flags[@]})); then export RUSTFLAGS="${flags[*]}"; fi
        tests meter --release -p antt-meter --lib
        tests doors --release -p antt-text --test antt_text_doors
        ;;
esac
df -h "$work" | tail -1
git -C "$root" diff --exit-code --quiet HEAD -- antt
echo "$result" > "$out/result"
exit "$result"
