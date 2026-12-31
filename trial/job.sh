#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh STEP, the steps of .github/workflows/diff.yml in their order: check perf walker acquire inputs, and `theorem CRATE` for each.
#
# Where do the four processors' time and the threads' waiting go in a whole theorem step, by function and by caller? The compiler is
# the ordinary one. It keeps no frame pointers, so perf copies a piece of the stack with each sample, and trial/profile finds the
# callers afterwards. A second look by the clock says what waiting threads wait for.
#
# These machines count no instructions or cycles. So every recording asks for `cpu-clock`, a timer that runs while a thread does.
# Its samples say how long something takes, not how many instructions.
#
# What lies where. Each step makes what it needs, and can run again in the same folders.
#   $work            this job's own, and never leaves the machine
#     began          when the first step began
#     first.data     perf's first recording
#     walk           trial/profile, built
#     spin/  real/   what it was tried on: a small program, and the compiler saying its version
#     samples        the recording that is being read; gone afterwards
#     base/          Bazel's folder
#     CRATE-*.{sh,log,files}  state/   a run of a crate
#   $out             `times`, which is kept
#     CRATE/         all of a crate's numbers, kept as soon as it is done
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES ANTT TIME
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS
[[ $# -ge 1 && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
root=$PWD out=$PWD/times work=${RUNNER_TEMP:?}/kernel
[[ $work =~ ^/[A-Za-z0-9_./-]+$ && "$work/" != "$root/"* ]]
parent=4199a518f323ce40947a898f6ff765cf37e82ef1
[[ $(git show -s --format=%P HEAD) == "$parent" ]]
diff -u <(printf '%s\n' .github/workflows/diff.yml trial/job.sh trial/profile/{code,main,perf,x86}.rs trial/stacks.py) \
    <(git diff --name-only --no-renames "$parent" HEAD)
git diff --exit-code --quiet HEAD --
rattle=$root/rattle/build/rattle
declare -A package=([resolve]=compiler/resolve [proof_terms]=compiler/proving/proof-terms
    [simplify]=compiler/backend/codegen/optimizing/passes/simplify)
stacks() { python3 -IB "$root/trial/stacks.py" "$@"; }
said() { echo "== $((($(date +%s) - $(<"$work/began")) / 60)) min: $*"; }

# fresh FOLDER: an empty folder, one of this job's own.
fresh() {
    [[ $1 == "$work"/?* || $1 == "$out"/?* ]] || exit 1
    rm -rf -- "${1:?}"
    mkdir -p -- "$1"
}

# record RATE FILE COMMAND...: the only place that calls `perf record`.
record() {
    perf record -q -o "$2" -F "$1" -e cpu-clock --clockid monotonic --call-graph dwarf,32768 -m 4M -- "${@:3}"
}

# sampled RATE EVERY PROGRAM PREFIX COMMAND...: runs the command, and writes the stacks of all of the program's processes: RATE
# times for each second that a processor works, and of each thread by the clock once in EVERY milliseconds.
sampled() {
    local rate=$1 every=$2 program=$3 prefix=$4 status=0 watch
    rm -f -- "${work:?}/samples" "${prefix:?}-waits.stop"
    "$work/walk" watch "$program" "$prefix-waits" "$every" > "$prefix-waits.log" 2>&1 & watch=$!
    record "$rate" "$work/samples" "${@:5}" || status=$?
    touch "$prefix-waits.stop"
    wait "$watch" || status=$?
    stat -c 'samples: %s bytes' "$work/samples" || status=$?
    "$work/walk" stacks "$program" "$work/samples" "$prefix" || status=$?
    rm -f -- "${work:?}/samples" "${prefix:?}-waits.stop"
    cat "$prefix-waits.log"
    return "$status"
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
    python3 -IB -c 'import ast, sys; ast.parse(open(sys.argv[1]).read())' trial/stacks.py
    ;;
perf)
    # The last lets one program of ours read another's stack. If one of them can't be set, what is tried next shows whether it matters.
    sudo sysctl -q -w kernel.perf_event_paranoid=-1 kernel.kptr_restrict=0 kernel.yama.ptrace_scope=0 || :
    if ! perf --version; then
        sudo apt-get -q update
        sudo apt-get -q install -y "linux-tools-$(uname -r)"
        perf --version
    fi
    # Just as later, so that a machine that refuses it says so now.
    record 47 "$work/first.data" sha256sum "$(realpath /usr/bin/python3)" > "$work/first.sum"
    [[ -s $work/first.data ]]
    perf evlist -v -i "$work/first.data" | tee "$out/event"
    grep -q cpu-clock "$out/event"
    ;;
walker)
    (cd antt && rustup toolchain install && rustup target add x86_64-unknown-linux-musl &&
        rustc --edition 2024 -O -Dwarnings --target x86_64-unknown-linux-musl -o "$work/walk" "$root/trial/profile/main.rs")
    [[ -x $work/walk ]]
    fresh "$work/spin"
    sampled 47 50 "$work/walk" "$work/spin/spin" "$work/walk" spin 6
    stacks test "$work/spin"
    ;;
acquire)
    if [[ ! -x $rattle ]]; then
        [[ -n ${GH_TOKEN:-} ]]
        /usr/bin/time -o "$out/acquire.time" -f %e,%U,%S,%M,%x tools/ci/get-compiler . trial
    fi
    unset GH_TOKEN
    [[ ! -f rattle/build/antt ]] || chmod +x rattle/build/antt
    (cd rattle/build && for file in rattle antt built-with; do [[ ! -f $file ]] || sha256sum "$file"; done) | tee "$out/compiler"
    "$rattle" --version | tee "$out/version"
    ;;
inputs)
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} && -x $work/walk ]]
    # The compiler itself, for moments only, before anything takes long.
    said "the first samples of the compiler"
    fresh "$work/real"
    # shellcheck disable=SC2016
    sampled 4999 2 "$rattle" "$work/real/version" bash -c 'for i in {1..20}; do "$1" --version; done' - "$rattle" > "$work/real/log" 2>&1 ||
        { tail -20 "$work/real/log"; exit 1; }
    grep -vE '^rattle ' "$work/real/log"
    [[ -s $work/real/version.samples ]]

    common=(--lockfile_mode=error --repo_contents_cache= --disk_cache= --remote_cache= --incompatible_strict_action_env
        --sandbox_default_allow_network=false --jobs=4 --@rules_rust//rust/toolchain/channel=nightly
        --//bazel:rattle=//:bootstrapped --define=checked=off
        --noshow_loading_progress --noshow_progress --experimental_ui_max_stdouterr_bytes=33554432)
    if [[ -f rattle/build/antt ]]; then common+=(--//bazel:antt=//:build/antt); fi
    devs=()
    for crate in "${!package[@]}"; do devs+=("//${package[$crate]}:$crate.dev"); done
    said "what three theorem steps read"
    (cd rattle && bazelisk --ignore_all_rc_files --batch --output_base="$work/base" build "${common[@]}" "${devs[@]}") \
        > "$work/inputs.log" 2>&1 || { tail -60 "$work/inputs.log"; exit 1; }
    for crate in "${!package[@]}"; do
        dev=$(realpath rattle/bazel-bin)/${package[$crate]}/$crate.dev
        [[ $dev == "$work/base/"* && -x $dev && -d $dev.runfiles/_main ]]
        [[ $(grep -cE '^\./\S+ theorem --threads "\$\(nproc\)" ' "$dev") == 1 ]]
    done
    said "all is there"
    df -h / "$work" | tail -2
    ;;
theorem)
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} && $# == 2 && -n ${package[$2]:-} ]]
    crate=$2 to=$out/$2
    dev=$(realpath rattle/bazel-bin)/${package[$crate]}/$crate.dev
    fresh "$to"

    # run LABEL: the crate's theorem step, as its author runs it, alone on the machine, with samples if the label is `profiled`. Then the
    # hashes of what it wrote. A build gives the step the same number of threads, since it takes no more than there are processors.
    run() (
        sed -E "s|^\./\S+ theorem |$rattle theorem |" "$dev" > "$work/$crate-$1.sh"
        [[ $(grep -cF "$rattle theorem --threads" "$work/$crate-$1.sh") == 1 ]]
        fresh "$work/state"
        cd "$dev.runfiles/_main"
        status=0
        run=(/usr/bin/time -o "$to/$1.usage" -f "%e,%U,%S,%M,%x"
            env RATTLE_DEV_STATE="$work/state" RATTLED_PROOF_TIMES=1 bash "$work/$crate-$1.sh")
        if [[ $1 == profiled ]]; then run=(sampled 47 50 "$rattle" "$to/$crate" "${run[@]}"); fi
        "${run[@]}" > "$work/$crate-$1.log" 2>&1 || status=$?
        # (of the log, only the lines with times, and what the walker says)
        grep -E '^(antt-time-v1 [0-9]+ check|rattle-time-v1) ' "$work/$crate-$1.log" > "$to/$1.log" || :
        grep -E '^(stacks|samples|  not told)' "$work/$crate-$1.log" | tee "$to/$1.walk" || :
        if [[ $status != 0 ]]; then tail -40 "$work/$crate-$1.log"; exit "$status"; fi
        (cd "$work/state/theorem.cache" && find . -type f -print0 | sort -z | xargs -0 sha256sum) > "$work/$crate-$1.files"
        [[ -s $work/$crate-$1.files ]]
    )

    said "$crate, with samples"
    run profiled
    stacks tables "$to/$crate" 47 50 > "$to/tables.txt"
    head -12 "$to/tables.txt"
    gzip -9 "$to/$crate".{frames,nodes,samples,places} "$to/$crate-waits".{frames,nodes,samples,threads}
    stacks summary "$to" > "$to/summary.json"
    if (( $(date +%s) - $(<"$work/began") < 125 * 60 )); then
        said "$crate, without"
        run ordinary
        if cmp "$work/$crate-ordinary.files" "$work/$crate-profiled.files"; then echo same; else echo different; fi > "$to/files"
        wc -l < "$work/$crate-ordinary.files" >> "$to/files"
        stacks summary "$to" > "$to/summary.json"
    fi
    said "$crate is done"
    cat "$to/summary.json"
    [[ ! -f $to/files ]] || cat "$to/files"
    du -sh "$to"
    df -h / | tail -1
    ;;
*) exit 2 ;;
esac
git diff --exit-code --quiet HEAD --
