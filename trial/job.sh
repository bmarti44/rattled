#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh STEP, the steps of .github/workflows/diff.yml in their order: check perf walker acquire inputs small verdicts kept.
#
# A full run has some 11,000 proof steps that are over in a few seconds. Where do those seconds go, and what do they grow with? One
# tiny crate stands in for them, over more and more below it:
#
#   over_core         core, with the logic that a crate has by default, as many tests are
#   over_std          the same over std, as most tests are
#   over_core_front   core alone, but with the logic and the settings of compiler/types
#   over_sixteen      as that one, over all 16 crates that compiler/types has below it
#   program_core      a program that does nothing, over core
#   program_std       the same over std
#
# Bazel makes each step once, with the ordinary compiler of the parent. Then trial/small.py gives the compiler the same words
# again, in the same folder and environment, a few times alone and a few times under perf. `kept` does so with the contracts and the
# theorem of core, over a copy of the checked files that Bazel's own run of them left.
#
# `verdicts` asks how much of a verdict other verdicts check too. It keeps what AnTT wrote for the verdicts of three programs over std,
# to be compared, and has AnTT say what is left to check over the files of another program, or of the same one. No full run does
# that, and nothing here counts as a verdict.
#
# These machines count no instructions. perf asks for `cpu-clock`, a timer that runs while a thread does. The compiler keeps no frame
# pointers, so perf copies a piece of the stack with each sample and trial/profile finds the callers afterwards.
# Nothing that this makes is published or kept but `times`, which has numbers and names of functions.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES ANTT TIME
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS
[[ $# == 1 && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
root=$PWD out=$PWD/times work=${RUNNER_TEMP:?}/small
[[ $work =~ ^/[A-Za-z0-9_./-]+$ && "$work/" != "$root/"* ]]
parent=7bf480efaef4083f558f71090391705b4d54aa9b
[[ $(git show -s --format=%P HEAD) == "$parent" ]]
[[ -z $(git diff --name-only --no-renames "$parent" HEAD -- . ':(exclude)trial' ':(exclude).github/workflows/diff.yml') ]]
git diff --exit-code --quiet HEAD --
rattle=$root/rattle/build/rattle
libraries=(over_core over_std over_core_front over_sixteen)
programs=(//tests/dialect/moves:moves //tests/library/formatting/arguments:functions)
small() { python3 -IB "$root/trial/small.py" "$@"; }
minutes() { echo $((($(date +%s) - $(<"$work/began")) / 60)); }
said() { echo "== $(minutes) min: $*"; }

# record RATE FILE COMMAND...: the only place that calls `perf record`.
record() {
    perf record -q -o "$2" -F "$1" -e cpu-clock --clockid monotonic --call-graph dwarf,32768 -m 4M -- "${@:3}"
}

# sampled RATE TURNS STEP: runs a step TURNS times, and writes the stacks of all of them together.
sampled() {
    local name=${3// /-} program
    program=$(small program "$work/plan")
    rm -f -- "${work:?}/samples"
    record "$1" "$work/samples" python3 -IB "$root/trial/small.py" again "$work/plan" "$work" "$out/runs" "$2" "$3"
    "$work/walk" stacks "$program" "$work/samples" "$out/$name" > "$out/$name.walk"
    rm -f -- "${work:?}/samples"
    [[ -s $out/$name.samples ]]
    printf '%s\n' "$3" "$1" "$2" > "$out/$name.how"
    echo "$3: $(wc -l < "$out/$name.samples") samples in $2 runs, $(head -1 "$out/$name.walk")"
    gzip -9 "$out/$name".{frames,nodes,samples,places}
}

# bazel COMMAND...: with the same settings each time, so that the paths of what it makes stay the same.
bazel() {
    local common=(--lockfile_mode=error --repo_contents_cache= --disk_cache= --remote_cache= --incompatible_strict_action_env
        --sandbox_default_allow_network=false --@rules_rust//rust/toolchain/channel=nightly
        --//bazel:rattle=//:bootstrapped --define=checked=off --define=proof_times=on --noshow_loading_progress --noshow_progress)
    if [[ -f $root/rattle/build/antt ]]; then common+=(--//bazel:antt=//:build/antt); fi
    (cd "$root/rattle" && bazelisk --ignore_all_rc_files --batch --output_base="$work/base" "$1" "${common[@]}" "${@:2}")
}

# made LOG TARGET...: each target's own proof steps, with all that they read.
made() {
    bazel build --jobs=4 --experimental_ui_max_stdouterr_bytes=33554432 --output_groups=own_proofs "${@:2}" > "$work/$1.log" 2>&1 ||
        { tail -60 "$work/$1.log"; exit 1; }
    # (of the log, only the lines with times)
    grep -E '^(antt-time-v1 [0-9]+ check|rattle-time-v1) ' "$work/$1.log" | gzip -9 > "$out/$1.log.gz"
    df -h "$work" | tail -1
}

case "$1" in
check)
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
    mkdir -p "$out" "$work"
    date +%s > "$work/began"
    git rev-parse HEAD HEAD^ HEAD:rattle HEAD:antt HEAD:x86-model HEAD:tools/ci > "$out/inputs"
    git ls-files -s trial .github/workflows/diff.yml > "$out/scripts"
    lscpu > "$out/lscpu"
    grep -E '^(MemTotal|SwapTotal)' /proc/meminfo > "$out/memory"
    uname -r > "$out/system"
    for file in trial/{small,stacks}.py; do python3 -IB -c 'import ast, sys; ast.parse(open(sys.argv[1]).read())' "$file"; done
    ;;
perf)
    sudo sysctl -q -w kernel.perf_event_paranoid=-1 kernel.kptr_restrict=0 || :
    if ! perf --version; then
        sudo apt-get -q update
        sudo apt-get -q install -y "linux-tools-$(uname -r)"
        perf --version
    fi
    record 499 "$work/first.data" sha256sum "$(realpath /usr/bin/python3)" > "$work/first.sum"
    perf evlist -v -i "$work/first.data" | tee "$out/event"
    grep -q cpu-clock "$out/event"
    ;;
walker)
    (cd antt && rustup toolchain install && rustup target add x86_64-unknown-linux-musl &&
        rustc --edition 2024 -O -Dwarnings --target x86_64-unknown-linux-musl -o "$work/walk" "$root/trial/profile/main.rs")
    mkdir -p "$work/spin"
    record 47 "$work/samples" "$work/walk" spin 6
    "$work/walk" stacks "$work/walk" "$work/samples" "$work/spin/spin"
    python3 -IB trial/stacks.py test "$work/spin"
    ;;
acquire)
    [[ -n ${GH_TOKEN:-} ]]
    /usr/bin/time -o "$out/acquire.time" -f %e,%U,%S,%M,%x tools/ci/get-compiler . trial
    unset GH_TOKEN
    [[ ! -f rattle/build/antt ]] || chmod +x rattle/build/antt
    (cd rattle/build && for file in rattle antt built-with; do [[ ! -f $file ]] || sha256sum "$file"; done) | tee "$out/compiler"
    "$rattle" --version | tee "$out/version"
    ;;
inputs)
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} && -x $work/walk && ! -e rattle/small ]]
    cp -R trial/crates rattle/small
    targets=(//library/core)
    for it in "${libraries[@]}"; do targets+=("//small/$it:tiny"); done
    said "what each step is told"
    bazel aquery --output=jsonproto --include_artifacts=false \
        "mnemonic(\"^Rattle(Contracts|Theorem|Typing|Verdict)\$\", set(${targets[*]} //small/program_core //small/program_std ${programs[*]}))" \
        > "$work/graph" 2> "$work/aquery.log" || { tail -30 "$work/aquery.log"; exit 1; }
    small plan "$work/graph" "$work/base/execroot/_main" "$work/plan"
    said "the steps once, and all that they read"
    made inputs "${targets[@]:1}" //small/program_core //small/program_std "${programs[@]}"
    cmp "$rattle" "$(small program "$work/plan")"
    said "all is there"
    ;;
small)
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
    steps=()
    for it in "${libraries[@]}"; do steps+=("contracts $it" "theorem $it" "typing $it"); done
    for it in program_core program_std; do steps+=("theorem $it" "verdict $it"); done
    small run "$work/plan" "$work" "$work/warm" 1 "${steps[@]}"
    small run "$work/plan" "$work" "$out/runs" 5 "${steps[@]}"
    said "alone"
    small table "$out/runs"
    for it in "${steps[@]}"; do sampled 499 4 "$it"; done
    said "with samples"
    ;;
verdicts)
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
    for it in program_std moves functions; do
        small keep "$work/plan" "$work" "verdict $it"
        tar -C "$work/kept" --zstd -cf "$out/verdict-$it.tar.zst" "verdict-$it"
        small run "$work/plan" "$work" "$out/runs" 2 "verdict $it" --label=over-its-own
        small drop "$work" "verdict $it"
    done
    small run "$work/plan" "$work" "$out/runs" 2 "verdict moves" "verdict functions"
    while read -r it other; do
        small keep "$work/plan" "$work" "verdict $it" "verdict $other"
        small run "$work/plan" "$work" "$out/runs" 1 "verdict $it" "--label=over-$other"
        small drop "$work" "verdict $it"
    done <<< $'moves program_std\nfunctions program_std\nfunctions moves'
    ls -l "$out"/verdict-*.tar.zst
    said "verdicts over each other's files"
    ;;
kept)
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
    for it in "contracts core" "theorem core"; do small keep "$work/plan" "$work" "$it"; done
    small run "$work/plan" "$work" "$out/runs" 2 "contracts core"
    sampled 199 2 "contracts core"
    small run "$work/plan" "$work" "$out/runs" 1 "theorem core"
    sampled 97 1 "theorem core"
    said "core over its own files"
    small table "$out/runs" > "$out/table"
    cat "$out/table"
    du -sh "$out"
    ;;
*) exit 2 ;;
esac
git diff --exit-code --quiet HEAD --
