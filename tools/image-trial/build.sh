#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Only on the disposable trial branch. Each invocation of rustc and each link uses the same checkout and stage 2.
set -euo pipefail
root=$PWD lab=$PWD/tools/image-trial work=${RUNNER_TEMP:?}/images out=$PWD/times
musl=x86_64-unknown-linux-musl
export LC_ALL=C
unset ANTT_CACHE_DIR ANTT RATTLED_PROOF_TIMES MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH RUN_UNDER TIME JOBS

[[ ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ ${GITHUB_REF:?} == refs/heads/trial/twenty-profile-pinned && $(git rev-parse "${GITHUB_SHA:?}^") == "$(git rev-parse HEAD)" ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 ]]
[[ $work == /* && $work/ != "$root/"* ]]
git diff --exit-code --quiet HEAD --

fetch() {
    mkdir "$out" "$work"
    date +%s > "$work/started"
    local seed
    seed=$(gh release view toolchain --repo "$GITHUB_REPOSITORY" --json assets \
      --jq '.assets | sort_by(.createdAt)[].name | select(endswith(".sha256")) | rtrimstr(".sha256")' | tail -1)
    [[ $seed =~ ^rattle-[0-9a-f]{16}$ ]]
    gh release download toolchain --repo "$GITHUB_REPOSITORY" --dir "$work" -p "$seed.zst" -p "$seed.sha256"
    echo "$seed" > "$work/seed"
}

# The same generator and stage 3 objects as the dev compiler. No token here, no incoming compiler cache.
prepare() (
    local seed
    seed=$(< "$work/seed")
    [[ ! -e rattle/build && $seed =~ ^rattle-[0-9a-f]{16}$ ]]
    lscpu > "$out/cpu"
    mkdir -p rattle/build/{stage2,stage3}
    zstd -qd "$work/$seed.zst" -o rattle/build/last
    echo "$(cut -d ' ' -f 1 "$work/$seed.sha256")  rattle/build/last" | tee "$out/seed" | sha256sum -c -
    chmod 755 rattle/build/last
    (cd antt
        rustup toolchain install
        rustup target add "$musl"
        rustc -vV | tee "$out/toolchain"
        cargo fetch --locked
    )
    cd rattle
    # shellcheck source=/dev/null
    source bootstrap/steps.sh
    export ANTT_CACHE_DIR=$PWD/build/antt-cache
    build_antt --config profile.release.lto=false --config profile.release.codegen-units=16 --config profile.release.opt-level=0
    generate_sources
    bootstrap/mounts/generate.sh
    compile_with_prover build/last build/stage2
    optimize build/last build/stage3 -O3 --profile compiler/cli/rattle/profile.txt
    sha256sum build/stage2/{antt.shims,rattle.imports} build/stage3/*.object > "$work/frozen"
)

# All variants keep the pinned toolchain, opt-level 3, unwind, overflow checks, appendvec checks and the two disabled passes.
variant() (
    local arm=$1 dir=$work/$1 log=$out/$1$2 scope=$work/$1$2 manifest=bootstrap/image/Cargo.toml
    mkdir -p "$dir" "$log" "$scope"
    cd rattle
    sha256sum --quiet -c "$work/frozen"
    # shellcheck source=/dev/null
    source bootstrap/steps.sh
    local rev=HEAD wait='' pin
    pin=$(< bootstrap/image/profile.sha256)
    if [[ $arm == A ]]; then
        rev=123035d952dc0d0c9624c6b19b575eddd7bee633
    elif [[ $2 == 2 ]]; then
        wait=build/stage2
        touch "$wait/ready"
        cmp "build/profiles/image-$pin.profdata" "$work/B/input"
    else
        [[ ! -e build/profiles ]]
    fi
    git show "$rev:rattle/bootstrap/image.sh" > "$scope/image.sh"
    git show "$rev:rattle/bootstrap/for-musl.sh" > "$scope/for-musl.sh"
    chmod +x "$scope/for-musl.sh"
    install -m 755 "$lab/watch.sh" "$scope/watch"
    cp "$manifest" "$log/manifest"
    export CARGO_TARGET_DIR=$scope/target
    # shellcheck disable=SC2016 # Pass the pinned script and wait directory to the timed shell.
    python3 -B "$lab/build.py" "$log" bash -euo pipefail -c '
        source "$1/image.sh"
        export RUSTC_WRAPPER=$1/watch
        if [[ $2 ]]; then curl() { echo "offline rebuild attempted a download" >&2; exit 22; }; fi
        build_image release "$2"
    ' - "$scope" "$wait" > "$scope/log" 2>&1 || { tail -40 "$scope/log"; exit 1; }
    local release=$scope/target/$musl/release
    cp "$scope/log" "$log/cargo.log"
    cp "$release/image.d" "$log/"
    grep -Ei 'mismatch|out of date|count discarded|profile data|not found in profile' "$scope/log" > "$log/warnings" || true
    cp "$scope"/{rustc,*.flags} "$log/"
    for crate in antt_elab antt_facade antt_judge image; do
        grep -q " $crate " "$log/rustc"
        [[ -s $log/$crate.flags ]]
        cpu=x86-64-v3
        if [[ $crate == image ]]; then cpu=x86-64; fi
        [[ $(grep 'target-cpu=' "$log/$crate.flags" | tail -1) == "-Ctarget-cpu=$cpu" ]]
    done
    grep -E '^-C(llvm-args|target-cpu)=' "$log/antt_elab.flags" | paste -sd' ' > "$log/libraries.flags"
    grep -qx -- 'codegen-units=4' "$log/antt_elab.flags"
    if [[ $arm == A ]]; then
        if grep -q profile-use "$log"/*.flags; then exit 1; fi
    else
        for crate in antt_elab antt_judge image; do
            grep -Fxq -- "-Cprofile-use=$PWD/build/cargo/image/image-$pin.profdata" "$log/$crate.flags"
            grep -Fxq -- '-Cllvm-args=-pgso=false' "$log/$crate.flags"
        done
        grep -Fq -- "image-$pin.profdata" "$log/image.d"
        if [[ $2 == 1 ]]; then cp "build/profiles/image-$pin.profdata" "$dir/input"; fi
    fi
    # Inspect what the dependency actually emitted, including the first member's type.
    # The pinned Cargo uses build/<crate>/<hash>/out and .../run/stdout.
    # Also handle the flat layout if the runner's Cargo still uses it.
    local archives stamps
    mapfile -t archives < <(find "$release" -type f -name 'libantt_elab-*.rlib')
    mapfile -t stamps < <(find "$release/build" -type f \
        \( -path '*/antt-elab/*/run/stdout' -o -path '*/antt-elab-*/output' \))
    [[ ${#archives[@]} == 1 && ${#stamps[@]} == 1 ]]
    ar t "${archives[0]}" > "$log/members"
    member=$(awk '/\.rcgu\.o$/ && !seen++ {print}' "$log/members")
    [[ -n $member ]]
    ar p "${archives[0]}" "$member" > "$scope/object"
    file -b "$scope/object" > "$log/object"
    rm "$scope/object"
    sed -nE 's/^cargo:rustc-env=ANTT_SOURCE_STAMP=([0-9a-f]{64})$/\1/p' "${stamps[0]}" > "$log/source"
    [[ $(wc -l < "$log/source") == 1 ]]
    mkdir "build/$1$2"
    ln build/stage3/*.object "build/$1$2/"
    link build/last "build/$1$2" rattle --image "$release/image"
    local linked=build/$1$2/rattle
    "$linked" --version > "$log/version"
    sha256sum "$release/image" "$linked" > "$log/sums"
    stat -c '%s %n' "$release/image" "$linked" > "$log/sizes"
    size -A "$release/image" > "$log/sections"
    readelf -n "$linked" | grep 'Build ID:' > "$log/note"
    if [[ $2 == 1 ]]; then
        cp "$release/image" "$linked" "$log/source" "$dir/"
        # Keep the exact kernel bitcode for the separate exchange check.
        mkdir "$dir/deps"
        find "$release" -type f -name 'lib*.rlib' -exec ln -t "$dir/deps" {} +
    else
        cmp "$dir/source" "$log/source"
        cmp "$dir/image" "$release/image"
        cmp "$dir/rattle" "$linked"
        echo identical > "$log/rebuilt"
    fi
    cat "$log/time.json" "$log/object" "$log/sizes"
    rm -rf -- "$scope/target" "build/$1$2"
)

case ${1:?} in
    fetch) fetch ;;
    build)
        prepare
        for which in A1 B1 B2 A2; do
            echo "== $which"
            variant "${which:0:1}" "${which:1:1}"
        done
        git diff --exit-code --quiet HEAD --
        if cmp -s "$work/A/image" "$work/B/image" || cmp -s "$work/A/source" "$work/B/source"; then exit 1; fi
        python3 -B "$lab/summary.py" builds "$out"
        ;;
    *) exit 2 ;;
esac
