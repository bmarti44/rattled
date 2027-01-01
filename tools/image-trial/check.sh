#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Additional checks on the selected options. The real linked compiler runs the refusal tests in proofs.sh.
set -euo pipefail
export LC_ALL=C
unset RUSTFLAGS CARGO_ENCODED_RUSTFLAGS ANTT_CACHE_DIR ANTT RATTLED_PROOF_TIMES ENGINE_WRITE ENGINE_REPLAY
[[ ${GITHUB_REF:?} == refs/heads/trial/twenty-image-build && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 ]]
root=$PWD lab=$PWD/tools/image-trial work=${RUNNER_TEMP:?}/images out=$PWD/times
[[ $work == /* && $work/ != "$root/"* && -s $out/winner ]]
arm=$(< "$out/winner")
[[ $arm == B || $arm == C ]]
musl=x86_64-unknown-linux-musl
git diff --exit-code --quiet HEAD --
lto() { sed -n 's/^lto = "\(fat\|thin\)"$/\1/p' "$out/${1}1/manifest"; }

record() (
    # Isolated recording client only. Compile cheaply, then ask the release dependencies the identical questions.
    local dir=$work/record
    mkdir -p "$dir/src/rattle/build/stage2"
    git archive HEAD antt rattle/bootstrap/image rattle/bootstrap/image.sh rattle/bootstrap/for-musl.sh \
        rattle/bazel/rust.bzl rattle/compiler/antt-facade/src rattle/third_party/llvm-libc/bootstrap/image |
        tar xf - -C "$dir/src"
    python3 -B "$lab/install.py" "$dir/src"
    cp rattle/build/stage2/{antt.shims,rattle.imports} "$dir/src/rattle/build/stage2/"
    (
        cd "$dir/src/rattle"
        sed -i -e 's/^opt-level = 0$/opt-level = 1/' -e 's/^lto = false$/lto = "off"/' bootstrap/image/Cargo.toml
        # shellcheck source=/dev/null
        source bootstrap/image.sh
        export CARGO_TARGET_DIR=$dir/target JOBS=4
        build_image quick
    )
    cd rattle
    # shellcheck source=/dev/null
    source bootstrap/steps.sh
    mkdir build/record
    ln build/stage3/*.object build/record/
    link build/last build/record rattle --image "$dir/target/$musl/quick/image"
    mv build/record/rattle "$dir/"
    python3 -B "$lab/witness.py" record "$work" "$out"
    sha256sum "$dir/frames" > "$out/exchanges"
)

replay() (
    local who=$1 dir=$work/$1 status=0
    local judge=("$dir"/deps/libantt_judge-*.rlib) bytes=("$dir"/deps/libantt_bytes-*.rlib)
    [[ ${#judge[@]} == 1 && ${#bytes[@]} == 1 ]]
    sha256sum "${judge[0]}" "${bytes[0]}" > "$out/$who.kernel-libraries"
    read -ra flags < "$out/${who}1/flags"
    cd antt
    "$root/rattle/bootstrap/for-musl.sh" rustc --edition=2024 --target "$musl" "${flags[@]}" \
        --extern "antt_judge=${judge[0]}" --extern "antt_bytes=${bytes[0]}" -L "dependency=$dir/deps" \
        -Copt-level=3 -Clto="$(lto "$who")" -Ccodegen-units=1 -Coverflow-checks=on \
        "$lab/replay.rs" -o "$dir/replay"
    sha256sum --check --quiet "$out/exchanges"
    ENGINE_REPLAY="$work/record/frames" "$dir/replay" 2> "$dir/answers" || status=$?
    [[ $status == 41 ]] || { tail -20 "$dir/answers"; exit 1; }
    grep -xE 'engine-checked [1-9][0-9]*' "$dir/answers" | tee "$out/$who.answers"
    [[ $(< "$out/$who.answers") == "engine-checked $(jq -er .questions "$out/frames.json")" ]]
)

image_tests() (
    cd antt
    read -ra flags < "$out/${arm}1/flags"
    for test in allocator memory; do
        "$root/rattle/bootstrap/for-musl.sh" rustc --edition=2024 --target "$musl" --test "${flags[@]}" \
            -Copt-level=3 -Clto="$(lto "$arm")" -Ccodegen-units=1 -Coverflow-checks=on \
            "../rattle/bootstrap/image/$test.rs" -o "$work/$test"
        "$work/$test" | tee "$out/$test"
        grep -qE '^test result: ok\. [1-9]' "$out/$test"
    done
)

gate() (
    # Cargo's test binaries are separate from the compiler image. Compile with its optimization settings,
    # adding the gate's second kernel flag explicitly, since RUSTFLAGS would mask the cfg file.
    cd antt
    local cfg status=0
    cfg=$(sed -n 's/^rustflags = \["\(.*\)"\]$/\1/p' tools/cfg/recheck.toml)
    [[ $cfg == --cfg=antt_recheck ]]
    export ANTT_CACHE_DIR=$work/gate-cache CARGO_TARGET_DIR=$work/gate
    export RUSTFLAGS
    RUSTFLAGS="$(< "$out/${arm}1/flags") $cfg"
    local options=(--offline --locked --release --target x86_64-unknown-linux-gnu --jobs 4
        --config "profile.release.lto='$(lto "$arm")'" --config profile.release.codegen-units=1
        --config profile.release.package.antt-elab.codegen-units=4)
    local names=(a_declaration_keyed_inside_many_blocks_does_not_overflow_the_stack
        a_limit_refuses_dear_work_for_a_blank_as_a_limit the_end_of_the_stack_loses_no_run)
    run_tests() {
        local name=$1
        shift
        cargo test --no-fail-fast "${options[@]}" "$@" 2>&1 | tee "$work/$name.log" || status=1
        grep -E '^test result: ok\. [1-9][0-9]* passed; 0 failed;' "$work/$name.log" > "$out/$name.results" || status=1
    }
    run_tests stack -p antt-elab --lib -- --include-ignored "${names[@]}"
    grep -q '^test result: ok\. 3 passed;' "$out/stack.results" || status=1
    run_tests beneath -p antt-elab --test beneath -- --include-ignored
    grep -q '^test result: ok\. 17 passed;' "$out/beneath.results" || status=1
    run_tests deep -p antt --test deep_recursion -- --include-ignored
    grep -q '^test result: ok\. 2 passed;' "$out/deep.results" || status=1
    run_tests refusals -p antt --test kept_refusals --test crafted_runs_are_refused_in_words \
        --test a_walk_that_cannot_hold_is_refused_at_once -- --include-ignored
    [[ $(wc -l < "$out/refusals.results") == 3 ]] || status=1
    [[ $(awk '{n += $4} END {print n}' "$out/refusals.results") == 5 ]] || status=1
    run_tests kernels -p antt-judge -p antt-proved --tests
    [[ $(wc -l < "$out/kernels.results") -ge 9 ]] || status=1
    exit "$status"
)

case ${1:?} in
    exchanges) record; replay A; replay "$arm"; cmp "$out/A.answers" "$out/$arm.answers" ;;
    image) image_tests ;;
    gate) gate ;;
    *) exit 2 ;;
esac
git diff --exit-code --quiet HEAD --
