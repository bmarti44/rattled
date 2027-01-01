#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh check|acquire|compilers resolve|proof_terms, job.sh measure resolve|proof_terms COMPILER: the steps of the two jobs in
# .github/workflows/diff.yml.
# The commits below this one are T42, T41 and T40, and below those the base. What is proved is two commits further down.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES ANTT TIME
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS RATTLED_ORDER_IDENTITY
[[ $# == $([[ ${1:-} == measure ]] && echo 3 || echo 2) && ( $2 == resolve || $2 == proof_terms ) && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
with=$(<trial/change) without=$(<trial/base) proved=$(<trial/proved)
[[ $(git rev-parse HEAD^ HEAD~4 HEAD~6 | xargs) == "$with $without $proved" ]]
git diff --exit-code --quiet HEAD --
out=$PWD/times
pair=${RUNNER_TEMP:?}/pair
if [[ $1 == check ]]; then
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} && ! -e rattle/build && ! -e $out && ! -e $pair ]]
    diff <(git diff --name-only --no-renames HEAD^ HEAD | grep -v '^trial/') <(echo .github/workflows/diff.yml)
    mkdir "$out" "$pair"
    { git rev-parse HEAD HEAD^ HEAD~4 HEAD~6; sha256sum trial/*; } > "$out/inputs"
    exit
fi
if [[ $1 == acquire ]]; then
    image=$(tools/ci/compiler-inputs image)
    antt=$(tools/ci/compiler-inputs antt)
    seed=rattle-dcb64ea5484a4558
    mkdir -p rattle/build/{kept,published}
    gh release download toolchain --repo "$GITHUB_REPOSITORY" --dir rattle/build/published --pattern "$seed.zst"
    zstd -qdf "rattle/build/published/$seed.zst" -o rattle/build/last
    echo '164baff05148da225a38407a2ef39812867ad330f815450d315ae84e9ec4a6a2  rattle/build/last' | sha256sum -c -
    tools/ci/earlier.py "parts-$image" rattle/build/kept
    [[ $(<rattle/build/kept/inputs) == "$image" ]]
    tools/ci/earlier.py "antt-$antt" rattle/build antt
    chmod +x rattle/build/{last,antt} rattle/build/kept/antt
    exit
fi
[[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
if [[ $1 == compilers ]]; then
    lscpu > "$out/lscpu"
    make() { /usr/bin/time -o "$out/made-$1.time" -f %e,%U,%S,%M,%x bash trial/compiler.sh "$pair/made" "${@:2}"; }
    tree() { # Sources to prove, with the logic that this compiler knows
        mkdir "$pair/$1"
        git archive "$proved" -- rattle antt x86-model | tar -xf - -C "$pair/$1"
        rm -rf "$pair/$1/rattle/logic"
        cp -R "$pair/made/rattle/logic" "$pair/$1/rattle/logic"
        mkdir "$pair/$1/rattle/build"
        install -m 700 "$pair/made/rattle/build/stage3/rattle" "$pair/$1/rattle/build/rattle"
        install -m 700 rattle/build/antt "$pair/$1/rattle/build/antt"
    }
    made=(none:"$without" t40:HEAD~3 t40-t41:HEAD~2 all:"$with")
    for it in "${made[@]}"; do
        make "${it%%:*}" "${it#*:}"
        tree "${it%%:*}"
        rm -rf "$pair/made"
    done
    # Nothing but the commits' logic and the compiler differs in what is proved.
    for it in "${made[@]:1}"; do { diff -rq "$pair/none" "$pair/${it%%:*}" || true; } | sed "s|$pair/||g"; done | tee "$out/differs"
    [[ $(grep -cv '^Files none/rattle/\(logic/.*\|build/rattle\) and \|^Only in [a-z0-9-]*/rattle/logic/' "$out/differs") == 0 ]]
    sha256sum "$pair"/*/rattle/build/rattle | tee "$out/compilers"
    df -h / "$pair"
    exit
fi
[[ $1 == measure ]]
status=0
python3 -IB trial/alone.py "$pair" "$2" "$3" || status=$?
git diff --exit-code --quiet HEAD --
exit "$status"
