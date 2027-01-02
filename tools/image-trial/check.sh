#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Additional checks on the selected options. The real linked compiler runs the refusal tests in proofs.sh.
set -euo pipefail
export LC_ALL=C
unset RUSTFLAGS CARGO_ENCODED_RUSTFLAGS ANTT_CACHE_DIR ANTT RATTLED_PROOF_TIMES ENGINE_WRITE ENGINE_REPLAY
[[ ${GITHUB_REF:?} == refs/heads/trial/twenty-profile-pinned && $(git rev-parse "${GITHUB_SHA:?}^") == "$(git rev-parse HEAD)" ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 ]]
root=$PWD lab=$PWD/tools/image-trial work=${RUNNER_TEMP:?}/images out=$PWD/times
[[ $work == /* && $work/ != "$root/"* && -s $work/started ]]
arm=B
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
    read -ra flags < "$out/${who}1/libraries.flags"
    flags+=(-Ctarget-cpu=x86-64)
    if [[ $who == B ]]; then flags+=("-Cprofile-use=$dir/input"); fi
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

image_test() (
    local test=$1
    cd antt
    read -ra flags < "$out/B1/libraries.flags"
    flags+=(-Ctarget-cpu=x86-64 "-Cprofile-use=$work/B/input")
    "$root/rattle/bootstrap/for-musl.sh" rustc --edition=2024 --target "$musl" --test "${flags[@]}" \
        -Copt-level=3 -Clto="$(lto "$arm")" -Ccodegen-units=1 -Coverflow-checks=on \
        "../rattle/bootstrap/image/$test.rs" -o "$work/$test"
    "$work/$test" | tee "$out/$test"
    grep -qE '^test result: ok\. [1-9]' "$out/$test"
)

# Independent single-unit links, outside the timings and resource tests. Reap both even on failure.
pair() {
    local first second failed=0
    "$1" "$2" & first=$!
    "$1" "$3" & second=$!
    wait "$first" || failed=1
    wait "$second" || failed=1
    return "$failed"
}

case ${1:?} in
    exchanges) record; pair replay A "$arm"; cmp "$out/A.answers" "$out/$arm.answers" ;;
    image) pair image_test allocator memory ;;
    *) exit 2 ;;
esac
git diff --exit-code --quiet HEAD --
