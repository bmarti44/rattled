#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh check|acquire|compilers|measure order|branches: the steps of the two jobs in .github/workflows/diff.yml.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES ANTT TIME
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS RATTLED_ORDER_IDENTITY
[[ $# == 2 && ( $2 == order || $2 == branches ) && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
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
    sha256sum trial/* .github/workflows/diff.yml tools/ci/{compiler-inputs,earlier.py,make-room} > "$out/scripts.sha256"
    exit
fi
sha256sum --check --quiet "$out/scripts.sha256"
if [[ $1 == acquire ]]; then
    [[ -n ${GH_TOKEN:-} && ! -e rattle/build ]]
    image=$(tools/ci/compiler-inputs image)
    printf '%s\n' "$image" >> "$out/inputs"
    # The published compiler that built the base's compiler in run 53111898556, and the image and small AnTT that earlier runs
    # of ours kept under the hash of their sources. All compilers here get the same ones, so they can't favor one. No target
    # of the trial needs AnTT's own program.
    seed=rattle-01e356a592b27eb5
    mkdir -p rattle/build/{kept,published}
    for end in zst sha256; do
        gh release download toolchain --repo "$GITHUB_REPOSITORY" --dir rattle/build/published --pattern "$seed.$end"
    done
    zstd -qdf "rattle/build/published/$seed.zst" -o rattle/build/last
    echo "$(cut -d ' ' -f 1 "rattle/build/published/$seed.sha256")  rattle/build/last" | sha256sum -c -
    echo '88f842a2ab86b3c102e1f2439fd3df1366ddd0bde036d3dc7aa0b7a92dfd5d00  rattle/build/last' | sha256sum -c -
    tools/ci/earlier.py "parts-$image" rattle/build/kept
    [[ $(<rattle/build/kept/inputs) == "$image" ]]
    unset GH_TOKEN
    chmod +x rattle/build/last rattle/build/kept/antt
    sha256sum rattle/build/last rattle/build/kept/* > "$out/ordinary.sha256"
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
    make A HEAD^^
    make B HEAD^ "$pair/made-A"
    arms=(A B)
    if [[ $2 == branches ]]; then
        for patch in trial/fault-*.patch; do
            name=${patch#trial/fault-}
            arms+=("${name%.patch}")
            # A fault that doesn't build costs only its own stage.
            make "${name%.patch}" HEAD^ "$pair/made-A" "${patch#trial/}" || echo "$name is missing"
        done
    fi
    # What the compilers prove: copies of the base. Each keeps its own compiler until the end.
    for arm in "${arms[@]}"; do
        [[ -f $pair/made-$arm/rattle/build/id ]] || continue
        mkdir "$pair/$arm"
        git archive HEAD^^ -- rattle antt x86-model | tar -xf - -C "$pair/$arm"
        mkdir "$pair/$arm/rattle/build"
        install -m 700 "$pair/made-$arm/rattle/build/stage3/rattle" "$pair/$arm/rattle/build/rattle"
    done
    python3 -IB trial/pilot.py compilers "$pair" "$2"
    # The faulty ones are done but for what they prove.
    for arm in "${arms[@]:2}"; do rm -rf "$pair/made-$arm"; done
    df -h / "$pair"
    exit
fi
[[ $1 == measure ]]
status=0
python3 -IB trial/pilot.py run "$pair" "$2" || status=$?
# This also says what a run that stopped early has shown.
python3 -IB trial/pilot.py report "$2" | tee "$out/comparison.json" || status=1
sha256sum --check --quiet "$out/ordinary.sha256" "$out/scripts.sha256"
git diff --exit-code --quiet HEAD --
exit "$status"
