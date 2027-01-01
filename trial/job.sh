#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh check|acquire|compilers|measure, the steps of the job `files` in .github/workflows/diff.yml.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES ANTT TIME
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS RATTLED_ORDER_IDENTITY
[[ $# == 1 && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
bash trial/same.sh
out=$PWD/times
pair=${RUNNER_TEMP:?}/pair
[[ "$pair/" != "$PWD/"* && "$pair" =~ ^[A-Za-z0-9_./-]+$ ]]
if [[ $1 == check ]]; then
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} && ! -e rattle/build && ! -e "$out" && ! -e "$pair" ]]
    python3 -IB trial/pilot.py check
    python3 -IB trial/test_audit.py
    mkdir "$out"
    git rev-parse HEAD HEAD^ HEAD^^ HEAD^^:rattle HEAD^^:antt HEAD^^:x86-model HEAD:tools/ci > "$out/inputs"
    sha256sum trial/* .github/workflows/diff.yml tools/ci/{compiler-inputs,earlier.py} > "$out/scripts.sha256"
    exit
fi
sha256sum --check --quiet "$out/scripts.sha256"
if [[ $1 == acquire ]]; then
    [[ -n ${GH_TOKEN:-} && ! -e rattle/build ]]
    image=$(tools/ci/compiler-inputs image)
    antt=$(tools/ci/compiler-inputs antt)
    printf '%s\n' "$image" "$antt" >> "$out/inputs"
    # The published compiler that builds all the compilers here, and the image and AnTT that earlier runs of ours
    # kept under the hashes of their sources. All compilers here get the same ones, so they can't favor one.
    seed=rattle-dcb64ea5484a4558
    mkdir -p rattle/build/{kept,published}
    for end in zst sha256; do
        gh release download toolchain --repo "$GITHUB_REPOSITORY" --dir rattle/build/published --pattern "$seed.$end"
    done
    zstd -qdf "rattle/build/published/$seed.zst" -o rattle/build/last
    echo "$(cut -d ' ' -f 1 "rattle/build/published/$seed.sha256")  rattle/build/last" | sha256sum -c -
    echo '164baff05148da225a38407a2ef39812867ad330f815450d315ae84e9ec4a6a2  rattle/build/last' | sha256sum -c -
    tools/ci/earlier.py "parts-$image" rattle/build/kept
    [[ $(<rattle/build/kept/inputs) == "$image" ]]
    tools/ci/earlier.py "antt-$antt" rattle/build antt
    unset GH_TOKEN
    chmod +x rattle/build/{last,antt} rattle/build/kept/antt
    sha256sum rattle/build/{last,antt} rattle/build/kept/* > "$out/ordinary.sha256"
    exit
fi
[[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
sha256sum --check --quiet "$out/ordinary.sha256"
if [[ $1 == compilers ]]; then
    mkdir "$pair"
    lscpu > "$out/lscpu"
    grep -E '^(MemTotal|SwapTotal)' /proc/meminfo > "$out/memory"
    make() {
        echo "Compiler $1 from ${*:2}" >&2
        /usr/bin/time -o "$out/made-$1.time" -f %e,%U,%S,%M,%x bash trial/compiler.sh "$pair/made-$1" "${@:2}"
    }
    # As pilot.py has them in COMPILERS, where it is said what each is for.
    make A HEAD^^ - stages.patch
    make B HEAD^ "$pair/made-A" stages.patch
    make X HEAD^^ "$pair/made-A" stages.patch fault-two-old.patch
    make Y HEAD^ "$pair/made-A" stages.patch fault-two-new.patch
    make F HEAD^ "$pair/made-A" stages.patch fault-two-new.patch fault-order.patch
    # What A and B prove: copies of the base. Each keeps its own compiler until the end.
    for arm in A B; do
        mkdir "$pair/$arm"
        git archive HEAD^^ -- rattle antt x86-model | tar -xf - -C "$pair/$arm"
        mkdir "$pair/$arm/rattle/build"
        install -m 700 "$pair/made-$arm/rattle/build/stage3/rattle" "$pair/$arm/rattle/build/rattle"
        install -m 700 rattle/build/antt "$pair/$arm/rattle/build/antt"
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
