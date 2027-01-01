#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh STEP [CRATE], the steps of .github/workflows/diff.yml. It answers one question: what holds the memory of the three
# largest theorem steps at their peaks? HEAD^ is the branch `module-files`, and this commit's compiler also
#
# - counts and samples the blocks of AnTT's allocator (rattle/bootstrap/image/profiled.rs), if RATTLED_HEAP_PROFILE names a folder;
# - has the facade and the compiler say where they are, and frees what the compiler holds piece by piece at the end.
#
# Each crate has a machine of its own. It runs the step once with the profile, and once without to see what the profile costs.
# Nothing that this makes may be published or kept but numbers and names.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR ANTT_RECORD RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES RATTLED_HEAP_PROFILE ANTT TIME
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS MODULE_FILES
[[ $# -ge 1 && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
root=$PWD out=$PWD/results arms=$PWD/arms work=${RUNNER_TEMP:?}/files
[[ $work =~ ^/[A-Za-z0-9_./-]+$ && "$work/" != "$root/"* ]]
[[ $(git rev-parse HEAD~1) == 3113ef09ee* ]]
git diff --exit-code --quiet HEAD --
musl=x86_64-unknown-linux-musl
declare -A package=([resolve]=compiler/resolve [proof_terms]=compiler/proving/proof-terms
    [simplify]=compiler/backend/codegen/optimizing/passes/simplify)
tool() { python3 -IB "$root/trial/tool.py" "$@"; }
said() { echo "== $((($(date +%s) - $(<"$work/began")) / 60)) min: $*"; }

# fresh FOLDER: an empty folder, one of this job's own.
fresh() {
    [[ $1 == "$work"/?* || $1 == "$out"/?* ]] || exit 1
    [[ ! -d $1 ]] || chmod -R u+w "$1" # Bazel's outputs are read-only
    rm -rf -- "${1:?}"
    mkdir -p -- "$1"
}

bazel=(bazelisk --ignore_all_rc_files --batch "--output_base=$work/base")
common=(--lockfile_mode=error --repo_contents_cache= --disk_cache= --remote_cache= --incompatible_strict_action_env
    --sandbox_default_allow_network=false --jobs=4 --@rules_rust//rust/toolchain/channel=nightly
    --//bazel:rattle=//:bootstrapped --define=checked=off
    --noshow_loading_progress --noshow_progress --experimental_ui_max_stdouterr_bytes=33554432)

case "$1" in
check)
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
    mkdir -p "$out" "$work"
    date +%s > "$work/began"
    git rev-parse HEAD HEAD~1 > "$out/commits"
    lscpu > "$out/lscpu"
    uname -r > "$out/kernel"
    grep 'Model name' "$out/lscpu"
    grep -E '^(MemTotal|SwapTotal)' /proc/meminfo | tee "$out/memory"
    ;;
self-test)
    (cd antt && rustup toolchain install && rustup target add "$musl")
    fresh "$work/self"
    (cd antt && rustc --edition 2024 -O -Coverflow-checks=on -Cdebuginfo=line-tables-only -Dwarnings --target "$musl" -Clinker=rust-lld \
        "$root/trial/self_test.rs" -o "$work/self/test")
    mkdir "$work/self/dump"
    env -i "$work/self/test"
    [[ -z $(ls "$work/self/dump") ]]
    env -i RATTLED_HEAP_PROFILE="$work/self/dump" "$work/self/test"
    mkdir -p "$out/self-test"
    cp "$work/self/dump/dump" "$out/self-test/"
    tool self_test "$work/self/test" "$work/self/dump/dump" | tee "$out/self-test/said"
    said "look whether the facade compiles, since the image comes late"
    (
        cd rattle
        # shellcheck source=/dev/null
        source bootstrap/steps.sh
        workspace=$work/look
        lay_out_image
        cd ../antt
        cargo fetch --manifest-path "$workspace/Cargo.toml" --target "$musl"
        CARGO_TARGET_DIR=$work/look-target cargo check --release --lib --offline --target "$musl" --manifest-path "$workspace/Cargo.toml" 2>&1 | tail -40
    )
    rm -rf -- "${work:?}"/{look,look-target}
    said "it does"
    ;;
compiler)
    [[ -n ${GH_TOKEN:-} && ! -e rattle/build ]]
    /usr/bin/time -o "$out/compiler.time" -f %e,%U,%S,%M,%x tools/ci/get-compiler .
    unset GH_TOKEN
    rattle/build/rattle --version
    mkdir "$arms"
    install rattle/build/rattle "$arms/rattle"
    install rattle/build/kept/image "$arms/image"
    # The functions should be where the image has them. tool.py only needs the image's own list.
    of() { nm "$1" | grep ' [tT] .*8profiled5trace'; }
    diff <(of "$arms/image") <(of "$arms/rattle") || echo "the compiler has them elsewhere, or doesn't name them"
    ls -l "$arms"
    ;;
take)
    [[ ! -e rattle/build ]]
    chmod +x "$arms"/*
    mkdir rattle/build
    cp "$arms/rattle" rattle/build/rattle
    sha256sum "$arms"/* | tee "$out/arms"
    ;;
build)
    crate=$2 label=//${package[$2]}:$2
    said "the theorem of $crate, as a build makes it"
    cd rattle
    "${bazel[@]}" build "${common[@]}" --output_groups=crate_theorem "$label" > "$work/build.log" 2>&1 || { tail -60 "$work/build.log"; exit 1; }
    "${bazel[@]}" aquery "${common[@]}" --output=jsonproto "mnemonic(\"RattleTheorem\", $label)" > "$work/aquery" 2> "$work/aquery.log" ||
        { tail -20 "$work/aquery.log"; exit 1; }
    tool command "$work/aquery" theorem "$work/theorem.command"
    [[ -d $work/base/execroot/_main/compiler && -s $(realpath bazel-bin)/${package[$crate]}/$crate.theorem ]]
    said "all is there"
    df -h / | tail -1
    ;;
run)
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
    crate=$2 label=$3 to=$out/$3
    fresh "$to"
    fresh "$work/state"
    mapfile -d '' -t env < <(tool env "$work/theorem.command")
    [[ ${#env[@]} -gt 0 ]]
    mapfile -d '' -t words < <(tool argv "$work/theorem.command" "$arms/rattle" "$work/state/out.theorem" --no-module-files)
    if [[ $label == profiled ]]; then
        fresh "$work/dump"
        env+=("RATTLED_HEAP_PROFILE=$work/dump")
    fi
    sync
    said "$crate, $label"
    status=0
    (cd "$work/base/execroot/_main" && env -i "${env[@]}" RATTLED_PROOF_TIMES=1 python3 -IB "$root/trial/tool.py" watch "$to" "${words[@]}") || status=$?
    # The profile first, and whole or not: nothing that follows may keep it from being kept.
    if [[ $label == profiled ]]; then
        ls -l "$work/dump"
        zstd -q -10 -T0 "$work/dump/dump" -o "$to/dump.zst"
    fi
    { grep -vE '^[0-9]+ (rattle-time-v1|proof-family-v1|antt-[a-z-]+-v1) ' "$to/said" || [[ $? == 1 ]]; } | tail -20
    sha256sum < "$(realpath rattle/bazel-bin)/${package[$crate]}/$crate.theorem" > "$to/by-bazel"
    [[ $status != 0 ]] || sha256sum < "$work/state/out.theorem" > "$to/theorem" || status=1
    cut -c 1-64 "$to"/{theorem,by-bazel} || status=1
    [[ $status != 0 ]] || cmp "$to/theorem" "$to/by-bazel" || status=1
    if [[ $label == profiled ]]; then
        tool show "$work/dump/dump" | tee "$to/shown"
    fi
    said "ended with $status"
    exit "$status"
    ;;
symbols)
    tool symbols "$arms/image" "$work/dump/dump" "$work/symbols"
    zstd -q -10 -T0 "$work/symbols" -o "$out/profiled/symbols.zst"
    said "named"
    ;;
*) exit 2 ;;
esac
git diff --exit-code --quiet HEAD --
