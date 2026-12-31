#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES ANTT TIME
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS RATTLED_ORDER_IDENTITY
[[ $# == 1 && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
parent=$(<trial/parent)
[[ $parent =~ ^[a-f0-9]{40}$ && $(git show -s --format=%P HEAD) == "$parent" ]]
git diff --exit-code --quiet "$parent" HEAD -- . ':(exclude)trial' ':(exclude).github/workflows/diff.yml'
diff -u <(printf '%s\n' .github/workflows/diff.yml trial/{audit.py,check_identity.py,job.sh,parent,pilot.py,qualification.json}) \
    <(git diff --name-only --no-renames "$parent" HEAD)
git diff --exit-code --quiet HEAD --
out=$PWD/times
if [[ $1 == check ]]; then
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} && ! -e rattle/build && ! -e "$out" ]]
    python3 -IB trial/pilot.py check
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
    /usr/bin/time -o "$out/compiler.time" -f %e,%U,%S,%M,%x tools/ci/get-compiler . trial "$seed"
    unset GH_TOKEN
    [[ $(<rattle/build/built-with) == "$seed" ]]
    echo '164baff05148da225a38407a2ef39812867ad330f815450d315ae84e9ec4a6a2  rattle/build/last' | sha256sum -c -
    cmp rattle/build/{stage3/rattle,rattle}
    sha256sum rattle/build/{last,built-with,rattle,stage3/rattle,inputs} > "$out/compiler.sha256"
    if [[ -f rattle/build/antt ]]; then
        chmod +x rattle/build/antt
        sha256sum rattle/build/antt >> "$out/compiler.sha256"
    fi
    python3 -IB trial/pilot.py receipt
    exit
fi
[[ $1 == measure && -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
sha256sum --check --quiet "$out/compiler.sha256"
lscpu > "$out/lscpu"
grep -E '^(MemTotal|SwapTotal)' /proc/meminfo > "$out/memory"
work=$(mktemp -d "${RUNNER_TEMP:?}/proofs.XXXXXXXX")
[[ "$work/" != "$PWD/"* && "$work" =~ ^[A-Za-z0-9_./-]+$ ]]
cleanup() {
    find -P "$work" -type d -exec chmod u+rwx {} + || :
    rm -rf -- "$work"
}
trap cleanup EXIT
python3 -IB trial/pilot.py run "$work"
sha256sum --check --quiet "$out/compiler.sha256" "$out/scripts.sha256"
git diff --exit-code --quiet HEAD --
for part in A1 B1 B2 A2; do
    python3 -IB tools/ci/theorem_times.py "$out/$part/profile.gz" \
        --proofs "$out/$part/proofs-sampled.json.gz" > "$out/$part/ranked.txt"
done
python3 -IB trial/pilot.py report | tee "$out/comparison.json"
