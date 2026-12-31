#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh check|acquire|compilers|measure, the steps of .github/workflows/diff.yml.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES ANTT TIME
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS RATTLED_ORDER_IDENTITY
[[ $# == 1 && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
parent=$(<trial/parent)
[[ $parent =~ ^[a-f0-9]{40}$ && $(git show -s --format=%P HEAD) == "$parent" ]]
diff -u <(printf '%s\n' .github/workflows/diff.yml trial/{audit.py,combined.patch,compiler.sh,expected.json,job.sh,limits.json,parent,pilot.py,test_audit.py}) \
    <(git diff --name-only --no-renames "$parent" HEAD)
git diff --exit-code --quiet HEAD --
out=$PWD/times
pair=${RUNNER_TEMP:?}/pair
[[ "$pair/" != "$PWD/"* && "$pair" =~ ^[A-Za-z0-9_./-]+$ ]]
if [[ $1 == check ]]; then
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} && ! -e rattle/build && ! -e "$out" && ! -e "$pair" ]]
    python3 -IB trial/pilot.py check
    python3 -IB trial/test_audit.py
    mkdir "$out"
    git rev-parse HEAD HEAD^ HEAD:rattle HEAD:antt HEAD:x86-model HEAD:tools/ci > "$out/inputs"
    sha256sum trial/* .github/workflows/diff.yml tools/ci/{get-compiler,compiler-inputs,earlier.py} > "$out/scripts.sha256"
    exit
fi
sha256sum --check --quiet "$out/scripts.sha256"
if [[ $1 == acquire ]]; then
    [[ -n ${GH_TOKEN:-} && ! -e rattle/build ]]
    { tools/ci/compiler-inputs; tools/ci/compiler-inputs image; tools/ci/compiler-inputs antt; } >> "$out/inputs"
    seed=rattle-dcb64ea5484a4558
    # `trial` lets the unmodified script take the image and AnTT that an earlier run of ours made from the same sources.
    # Run 52908090395 kept them on 2026-12-31 for a week, and without them this step takes 14 minutes more. All compilers here
    # get the same image, so that can't favor one.
    /usr/bin/time -o "$out/ordinary.time" -f %e,%U,%S,%M,%x tools/ci/get-compiler . trial "$seed"
    unset GH_TOKEN
    [[ $(<rattle/build/built-with) == "$seed" ]]
    echo '164baff05148da225a38407a2ef39812867ad330f815450d315ae84e9ec4a6a2  rattle/build/last' | sha256sum -c -
    cmp rattle/build/{stage3/rattle,rattle}
    if [[ -d rattle/build/cargo/antt ]]; then echo 'built here'; else echo 'taken from an earlier run or a published compiler'; fi > "$out/image"
    sha256sum rattle/build/{last,built-with,rattle,stage3/rattle,inputs,cargo/x86_64-unknown-linux-musl/release/image} > "$out/ordinary.sha256"
    if [[ -f rattle/build/antt ]]; then
        chmod +x rattle/build/antt
        sha256sum rattle/build/antt >> "$out/ordinary.sha256"
    fi
    exit
fi
[[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
sha256sum --check --quiet "$out/ordinary.sha256"
if [[ $1 == compilers ]]; then
    mkdir "$pair"
    lscpu > "$out/lscpu"
    grep -E '^(MemTotal|SwapTotal)' /proc/meminfo > "$out/memory"
    # What each compiler proves: the parent, and for B the parent with the patch. Each keeps its own compiler until the end.
    for arm in A B; do
        patches=()
        if [[ $arm == B ]]; then patches=(combined.patch); fi
        echo "Compiler $arm: ${patches[*]:-the parent}"
        /usr/bin/time -o "$out/made-$arm.time" -f %e,%U,%S,%M,%x bash trial/compiler.sh "$pair/made-$arm" "${patches[@]}"
        mkdir "$pair/$arm"
        git archive HEAD^ -- rattle antt x86-model | tar -xf - -C "$pair/$arm"
        for patch in "${patches[@]}"; do (cd "$pair/$arm" && git apply --whitespace=error-all "$OLDPWD/trial/$patch"); done
        mkdir "$pair/$arm/rattle/build"
        install -m 700 "$pair/made-$arm/rattle/build/stage3/rattle" "$pair/$arm/rattle/build/rattle"
        if [[ -f rattle/build/antt ]]; then install -m 700 rattle/build/antt "$pair/$arm/rattle/build/antt"; fi
    done
    python3 -IB trial/pilot.py compilers "$pair"
    df -h / "$pair"
    exit
fi
[[ $1 == measure ]]
status=0
python3 -IB trial/pilot.py run "$pair" || status=$?
# This also says what a run that stopped early has shown.
python3 -IB trial/pilot.py report | tee "$out/comparison.json" || status=1
sha256sum --check --quiet "$out/ordinary.sha256" "$out/scripts.sha256"
git diff --exit-code --quiet HEAD --
exit "$status"
