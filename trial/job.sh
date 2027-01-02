#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh check|compilers|measure small|resolve|simplify|proof_terms|faults: the steps of a job in .github/workflows/diff.yml.
# The commits below this one are T42, T41 and T40, which are B, and below those is the base, A. What is proved is the base.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES ANTT TIME
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS RATTLED_ORDER_IDENTITY
[[ $# == 2 && $2 =~ ^(small|resolve|simplify|proof_terms|faults)$ && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
with=$(<trial/change) without=$(<trial/base)
[[ $(git rev-parse HEAD^ HEAD~4 | xargs) == "$with $without" ]]
git diff --exit-code --quiet HEAD --
out=$PWD/times
pair=${RUNNER_TEMP:?}/pair
faults=(type bound target others locks ended deeper shallower another twice)
if [[ $1 == check ]]; then
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} && ! -e rattle/build && ! -e $out && ! -e $pair ]]
    python3 -IB trial/test_batch.py
    python3 -IB trial/test_walk.py
    diff <(git diff --name-only --no-renames HEAD^ HEAD | grep -v '^trial/') <(echo .github/workflows/diff.yml)
    mkdir "$out" "$pair"
    { git rev-parse HEAD HEAD^ HEAD~4; git ls-files -z trial | xargs -0 sha256sum; } > "$out/inputs"
    # The libraries of the logic in which the commits change a source. Tests are in none.
    git diff --name-only --no-renames "$without" "$with" -- rattle/logic | python3 -IB trial/libraries.py > "$out/libraries.json"
    cat "$out/libraries.json"
    exit
fi
if [[ $1 == compilers ]]; then
    : "${GH_TOKEN:?get-compiler downloads the published compiler}"
    lscpu > "$out/lscpu"
    # With a name it always builds, and then all that the other compilers need is there. What it builds here is B.
    last=$(gh release view toolchain --repo "$GITHUB_REPOSITORY" --json assets \
        --jq '.assets | sort_by(.createdAt)[].name | select(endswith(".sha256")) | rtrimstr(".sha256")' | tail -n 1)
    echo "$last" | tee -a "$out/inputs"
    /usr/bin/time -o "$out/made-first.time" -f %e,%U,%S,%M,%x tools/ci/get-compiler . trial "$last"
    unset GH_TOKEN
    make() { /usr/bin/time -o "$out/made-$1.time" -f %e,%U,%S,%M,%x bash trial/compiler.sh "$pair/made" "${@:2}"; }
    tree() { # The base's sources, with the logic that this compiler knows, and the one crate of our own
        mkdir "$pair/$1"
        git archive "$without" -- rattle antt x86-model | tar -xf - -C "$pair/$1"
        rm -rf "$pair/$1/rattle/logic"
        cp -R "$pair/made/rattle/logic" "$pair/$1/rattle/logic"
        cp -R trial/ended "$pair/$1/rattle/compiler/proving/proof-terms/tests/examples/resources/ended"
        mkdir "$pair/$1/rattle/build"
        install -m 700 "$pair/made/rattle/build/stage3/rattle" "$pair/$1/rattle/build/rattle"
    }
    make A "$without"; tree A; rm -rf "$pair/made"
    make B "$with"; tree B; rm -rf "$pair/made"
    # Says whether compiler.sh makes what get-compiler makes. Both sides here come from compiler.sh, so it changes no comparison.
    cmp "$pair/B/rattle/build/rattle" rattle/build/rattle && echo "B is what get-compiler makes" || echo "B isn't what get-compiler makes"
    # Nothing but the three commits' logic differs in what is proved.
    { diff -rq "$pair/A" "$pair/B" || true; } | sed "s|$pair/||g" | tee "$out/differs"
    grep -q '^Files A/rattle/build/rattle and ' "$out/differs"
    [[ $(grep -cv '^Files A/rattle/\(logic/.*\|build/rattle\) and \|^Only in B/rattle/logic/' "$out/differs") == 0 ]]
    if [[ $2 == faults ]]; then
        for name in "${faults[@]}"; do
            if make "fault-$name" "$with" "fault-$name"; then
                install -m 700 "$pair/made/rattle/build/stage3/rattle" "$pair/fault-$name"
            else
                echo "$name doesn't build"
            fi
            rm -rf "$pair/made"
        done
    fi
    rm -rf rattle/build
    find "$pair" -maxdepth 4 -type f \( -path '*/rattle/build/*' -o -name 'fault-*' \) -print0 | sort -z | xargs -0 sha256sum | tee "$out/compilers"
    df -h / "$pair"
    exit
fi
[[ $1 == measure && -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
status=0
python3 -IB trial/batch.py "$pair" "$2" || status=$?
git diff --exit-code --quiet HEAD --
exit "$status"
