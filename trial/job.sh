#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh check|compilers|measure resolve|proof_terms: the steps of the two jobs in .github/workflows/diff.yml.
# The trial is one commit on the base, and changes no file but its own.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES ANTT TIME
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS RATTLED_ORDER_IDENTITY
[[ $# == 2 && ( $2 == resolve || $2 == proof_terms ) && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
[[ $(git rev-parse HEAD^) == "$(<trial/base)" ]]
git diff --exit-code --quiet HEAD --
out=$PWD/times
pair=${RUNNER_TEMP:?}/pair
if [[ $1 == check ]]; then
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} && ! -e rattle/build && ! -e $out && ! -e $pair ]]
    diff <(git diff --name-only --no-renames HEAD^ HEAD | grep -v '^trial/') <(echo .github/workflows/diff.yml)
    python3 -IB trial/test_sizes.py
    mkdir "$out" "$pair"
    { git rev-parse HEAD HEAD^; sha256sum trial/*; } > "$out/inputs"
    exit
fi
if [[ $1 == compilers ]]; then
    : "${GH_TOKEN:?get-compiler downloads the published compiler}"
    lscpu > "$out/lscpu"
    # With a name it always builds, and then all that the other two compilers need is there.
    last=$(gh release view toolchain --repo "$GITHUB_REPOSITORY" --json assets \
        --jq '.assets | sort_by(.createdAt)[].name | select(endswith(".sha256")) | rtrimstr(".sha256")' | tail -n 1)
    echo "$last" | tee -a "$out/inputs"
    /usr/bin/time -o "$out/made-A.time" -f %e,%U,%S,%M,%x tools/ci/get-compiler . trial "$last"
    unset GH_TOKEN
    bash trial/compilers.sh "$pair"
    rm -rf rattle/build
    df -h / "$pair"
    exit
fi
[[ $1 == measure && -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
status=0
python3 -IB trial/sizes.py "$pair" "$2" || status=$?
git diff --exit-code --quiet HEAD --
exit "$status"
