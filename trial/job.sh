#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh check|compiler|library|measure cost|edits, the steps of .github/workflows/diff.yml. `cost` measures what the proofs of core
# and std cost when they also write records of single declarations. `edits` runs four programs of variants_test without and with
# such records, and then has AnTT read records that lack a read. see.py stands before the compiler in each run.
set -euo pipefail
export LC_ALL=C
[[ ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch && $2 == @(cost|edits) ]]
[[ $(uname -sm) == 'Linux x86_64' && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
base=$(< trial/base)
[[ $base =~ ^[0-9a-f]{40}$ ]]
root=$PWD out=$PWD/times script=rattle/tests/programs/variants.sh target=//tests/programs:variants_test
seen=${RUNNER_TEMP:?}/seen # Bazel's sandbox lets a test write only below its own folders, so this is made writable below

if [[ $1 == check ]]; then
    git diff --exit-code --quiet HEAD --
    mkdir "$out"
    # The trial is one commit on the branch that it tries, and changes nothing else.
    [[ $(git rev-parse HEAD^) == "$base" ]]
    diff -u <(printf '%s\n' .github/workflows/diff.yml \
        trial/{audit.py,base,costs.py,job.sh,limits.json,packs.py,records.sh,see.patch,see.py}) \
        <(git diff --name-only --no-renames HEAD^ HEAD)
    git apply --check trial/see.patch
    python3 -IB -c 'import ast, sys; [ast.parse(open(it).read()) for it in sys.argv[1:]]' trial/*.py
    bash -n trial/records.sh
    [[ -x trial/see.py ]]
    lscpu > "$out/lscpu"
    exit
fi
if [[ $1 == compiler ]]; then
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
kept=$seen/kept
mkdir -p "$kept"
git apply trial/see.patch
trap 'git checkout --quiet HEAD -- "$script"' EXIT

# run FOLDER PROGRAM [NAME=VALUE...]: one program of the test, with a thread for each processor and these variables. Its log and
# its notes go to those of the folder in times.
run() {
    local to=${1:?} program=${2:?} it more=()
    for it in "${@:3}"; do more+=(--test_env="$it"); done
    mkdir -p "$out/$to/seen" "$seen/$to"
    echo "== $to: $program at $SECONDS s"
    (cd rattle && /usr/bin/time -a -o "$out/$to/test.time" -f "$program,%e,%U,%S,%M,%x" bazelisk test "${bazel[@]}" \
        --test_env="VARIANTS=$program" --test_env="SEE=$root/trial/see.py" --test_env="TRIAL=$root/trial" \
        --test_env="SEEN_OUT=$seen/$to" --test_env="SEEN_THREADS=$(nproc)" "${more[@]}" \
        --sandbox_writable_path="$seen" --nocache_test_results "$target") || { echo "FAILED: $to $program"; status=1; }
    cat rattle/bazel-testlogs/tests/programs/variants_test/test.log >> "$out/$to/test.log"
    cp -r "$seen/$to/." "$out/$to/seen/"
    free -m
    df -h /
}

if [[ $2 == cost ]]; then
    for crate in core std; do run cost cost_$crate; done
    grep -E '^(==|OTHER|core|std)' "$out/cost/test.log" | tee "$out/files.txt"
    ! grep -q '^OTHER' "$out/files.txt" || status=1
    python3 -IB trial/costs.py "$out/cost/seen" | tee "$out/costs.txt" || status=1
    exit $status
fi

run make make_records KEEP="$kept"
[[ $status == 0 ]] || exit 1
grep -E '^(OTHER|core|std)' "$out/make/test.log" | tee "$out/files.txt"
! grep -q '^OTHER' "$out/files.txt" || status=1
chmod -R a-w "$kept"
du -sh "$kept"

# Which way comes first changes, so that neither always finds the files of the other in memory.
turn=0
for program in options digits_core defaults cells; do
    ways=(before after)
    ((turn++ % 2 == 0)) || ways=(after before)
    for way in "${ways[@]}"; do
        if [[ $way == after ]]; then run after $program WITH_RECORDS="$kept"; else run before $program; fi
    done
done
python3 -IB trial/audit.py "$out/before" "$out/after" | tee "$out/comparison.txt" || status=1

# This one says what AnTT does. None of its outcomes fails the job, but it has to come to its end.
run lacking lacking WITH_RECORDS="$kept"
grep -E '^(==|antt: cache|[0-9]+ )' "$out/lacking/test.log" | tee "$out/lacking.txt"
[[ $(grep -cE '^== (whole|one|all): ' "$out/lacking.txt") == 3 ]] || status=1
chmod -R u+w "$kept"
exit $status
