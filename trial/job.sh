#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh check|compiler|library|measure PART, the steps of .github/workflows/diff.yml. One part of variants_test runs twice on one
# machine: as the parent's options have it, and as this branch has it. see.py stands before the compiler in both.
set -euo pipefail
export LC_ALL=C
[[ ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch && $2 == [1-4] ]]
[[ $(uname -sm) == 'Linux x86_64' && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
base=$(< trial/base)
[[ $base =~ ^[0-9a-f]{40}$ ]]
part=$2 root=$PWD out=$PWD/times script=rattle/tests/programs/variants.sh target=//tests/programs:variants_test
seen=${RUNNER_TEMP:?}/seen # Bazel's sandbox lets a test write only below its own folders, so this is made writable below

if [[ $1 == check ]]; then
    git diff --exit-code --quiet HEAD --
    mkdir "$out"
    # The trial is one commit on the branch, and the branch changes nothing that the compiler is made of.
    diff -u <(printf '%s\n' .github/workflows/diff.yml trial/{audit.py,base,before.patch,job.sh,limits.json,see.patch,see.py}) \
        <(git diff --name-only --no-renames HEAD^ HEAD)
    diff -u <(printf '%s\n' rattle/bazel/logic.bzl rattle/tests/programs/{BUILD.bazel,variants.sh}) \
        <(git diff --name-only --no-renames "$base" HEAD^)
    # Both patches fit, and the first only gives the library's crates the options that they had.
    for patch in before see; do git apply --check "trial/$patch.patch"; done
    python3 -IB -c 'import ast, sys; [ast.parse(open(it).read()) for it in sys.argv[1:]]' trial/see.py trial/audit.py
    [[ -x trial/see.py ]]
    lscpu > "$out/lscpu"
    exit
fi
if [[ $1 == compiler ]]; then
    # Both runs use the compiler of the base. The rule in logic.bzl counts among its inputs, but no compiler reads it.
    from=$RUNNER_TEMP/base
    git worktree add --detach "$from" "$base"
    "$from/tools/ci/get-compiler" "$from" trial
    mkdir -p rattle/build
    for made in rattle antt; do
        [[ ! -f $from/rattle/build/$made ]] || install "$from/rattle/build/$made" rattle/build/
    done
    git worktree remove --force "$from"
    sha256sum rattle/build/* | tee "$out/compiler"
    git diff --exit-code --quiet HEAD --
    exit
fi
[[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
bazel=(--noshow_progress --define=checked=off)
[[ ! -f rattle/build/antt ]] || bazel+=(--//bazel:antt=//:build/antt)
if [[ $1 == library ]]; then
    sudo sysctl --quiet --write kernel.core_pattern=core # as in tests.yml
    cd rattle
    /usr/bin/time -o "$out/library.time" -f %e,%U,%S,%M,%x bazelisk build "${bazel[@]}" "$target"
    df -h /
    exit
fi
[[ $1 == measure ]]
status=0

# run ARM FOLDER VARIANTS [THREADS]: the test with this arm's options, and its notes in times/FOLDER.
run() {
    local arm=$1 to=$2 variants=$3
    git checkout --quiet HEAD -- "$script"
    git apply trial/see.patch
    [[ $arm == after ]] || git apply trial/before.patch
    mkdir -p "$out/$to" "$seen/$to"
    echo "== $to: VARIANTS=$variants"
    (cd rattle && /usr/bin/time -o "$out/$to/test.time" -f %e,%U,%S,%M,%x bazelisk test "${bazel[@]}" \
        --test_env="VARIANTS=$variants" --test_env="SEE=$root/trial/see.py" \
        --test_env="SEEN_OUT=$seen/$to" --test_env="SEEN_THREADS=${4:-}" \
        --sandbox_writable_path="$seen" --nocache_test_results "$target") || status=1
    cp -L rattle/bazel-testlogs/tests/programs/variants_test/test.log "$out/$to/test.log"
    cp -r "$seen/$to" "$out/$to/seen"
    git checkout --quiet HEAD -- "$script"
    free -m
    df -h /
}

# Which comes first changes with the part, so that neither always finds the files of the other in memory.
arms=(before after)
((part % 2)) || arms=(after before)
for arm in "${arms[@]}"; do run "$arm" "$arm" "$part/4"; done
python3 -IB trial/audit.py "$out/before" "$out/after" | tee "$out/comparison.txt" || status=1

# In the test up to four programs share four processors, and AnTT's own times are elapsed ones. So one program that edits the
# library runs alone too, with a thread for each processor. There they say how a proof divides into elaboration, kernel and the
# rest. The four edit core, std, alloc, and the last two together.
alone=(options streams vectors collections)
if ((SECONDS < 7200)); then
    for arm in "${arms[@]}"; do run "$arm" "alone-$arm" "${alone[part - 1]}" "$(nproc)"; done
    python3 -IB trial/audit.py "$out/alone-before" "$out/alone-after" | tee "$out/comparison-alone.txt" || status=1
else
    echo "No time is left for ${alone[part - 1]} alone" | tee "$out/comparison-alone.txt"
fi
exit $status
