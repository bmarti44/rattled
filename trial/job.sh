#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh check|acquire|compilers|measure, the steps of .github/workflows/diff.yml. What it is for is in inputs.txt and limits.json.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES RATTLED_HANDED RATTLED_HANDED_STEPS ANTT TIME
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS
[[ $# == 1 && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
# The trial's own commits, one after the other on its parent, change only these files.
parent=$(<trial/parent)
[[ $parent =~ ^[a-f0-9]{40}$ && $(git rev-parse HEAD~2) == "$parent" && $(git rev-list --count --min-parents=2 "$parent..HEAD") == 0 ]]
diff -u <(printf '%s\n' .github/workflows/diff.yml trial/{audit.py,bazel.patch,compilers.sh,earlier-pool.patch,earlier-typeck.patch,handed.patch,inputs.txt,job.sh,known.json,limits.json,parent,run.py,test_audit.py,tools.py,weights.json}) \
    <(git diff --name-only --no-renames "$parent" HEAD)
git diff --exit-code --quiet HEAD --
out=$PWD/times
work=${RUNNER_TEMP:?}/inputs
[[ "$work/" != "$PWD/"* && "$work" =~ ^[A-Za-z0-9_./-]+$ ]]
if [[ $1 == check ]]; then
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} && ! -e rattle/build && ! -e "$out" && ! -e "$work" ]]
    python3 -EsB trial/test_audit.py
    for patch in trial/*.patch; do git apply --check --whitespace=error-all "$patch"; done
    mkdir "$out"
    git rev-parse HEAD "$parent" HEAD:rattle HEAD:antt HEAD:x86-model HEAD:tools/ci > "$out/inputs"
    sha256sum trial/* .github/workflows/diff.yml tools/ci/{get-compiler,compiler-inputs,earlier.py} > "$out/scripts.sha256"
    exit
fi
sha256sum --check --quiet "$out/scripts.sha256"
if [[ $1 == acquire ]]; then
    [[ -n ${GH_TOKEN:-} && ! -e rattle/build ]]
    seed=rattle-dcb64ea5484a4558
    # `trial` lets the unmodified script take the image and AnTT that an earlier run of ours made from the same sources.
    # Run 52908090395 kept them on 2026-12-31 for a week, and without them this step takes 14 minutes more.
    /usr/bin/time -o "$out/ordinary.time" -f %e,%U,%S,%M,%x tools/ci/get-compiler . trial "$seed"
    unset GH_TOKEN
    [[ $(<rattle/build/built-with) == "$seed" ]]
    echo '164baff05148da225a38407a2ef39812867ad330f815450d315ae84e9ec4a6a2  rattle/build/last' | sha256sum -c -
    cmp rattle/build/{stage3/rattle,rattle}
    if [[ -f rattle/build/antt ]]; then chmod +x rattle/build/antt; fi
    find rattle/build -maxdepth 1 -type f -exec sha256sum {} + > "$out/ordinary.sha256"
    exit
fi
[[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
sha256sum --check --quiet "$out/ordinary.sha256"
if [[ $1 == compilers ]]; then
    mkdir "$work"
    lscpu > "$out/lscpu"
    grep -E '^(MemTotal|SwapTotal)' /proc/meminfo > "$out/memory"
    # The most memory of a single process, which is the image's last step.
    /usr/bin/time -o "$out/compilers.time" -f %e,%U,%S,%M,%x bash trial/compilers.sh "$work"
    df -h / "$work"
    exit
fi
[[ $1 == measure ]]
status=0
python3 -EsB trial/run.py measure "$work" || status=$?
# This also says what a run that stopped early has shown.
python3 -EsB trial/audit.py "$out" || status=1
sha256sum --check --quiet "$out/ordinary.sha256" "$out/scripts.sha256"
git diff --exit-code --quiet HEAD --
exit "$status"
