#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# What the parts of a large join still owe Linux and a full run doesn't show. One machine, AnTT alone, no compiler of Rattle.
# Three programs: main, engine (three commits on it, which promise the same steps) and join (engine and the other parts, this commit's parent).
# At each limit all three have to accept the same and refuse the same, with the same words.
# The join holds these tips, put on main one after the other: engine 743a5f4f6, digests d5f3a84bc, prelude 4bef1bf53 and names b264e9353.
# If one that changes antt/crates is exchanged later, what the third program shows no longer holds for the join. What the second shows stays.
set -Eeuo pipefail
trap 'echo "error: job.sh stopped at line $LINENO"' ERR
export LC_ALL=C
main=e62b1a4e1
engine=743a5f4f6
join=$(git rev-parse --short=9 HEAD^)
out=$PWD/times work=${WORK:-${RUNNER_TEMP:?}/parts}

case ${1:?} in
check)
    [[ $(git rev-list --count "$main..$engine") == 3 ]]
    git merge-base --is-ancestor "$engine" "$join"
    # the trial changes nothing that is built or read, and all three read the same texts
    git diff --quiet "$join" HEAD -- antt rattle
    git diff --quiet "$main" HEAD -- antt/lib rattle/logic/types
    for arm in "$engine" "$join"; do if git diff --quiet "$main" "$arm" -- antt/crates; then exit 1; fi; done
    python3 -IB trial/test_limits.py
    ;;
build)
    mkdir -p "$out" "$work/programs"
    git worktree add --quiet --detach "$work/tree" "$main"
    cd "$work/tree/antt"
    if [[ ${GITHUB_ACTIONS:-} ]]; then rustup toolchain install; fi
    rustc -vV | tee "$out/toolchain"
    export CARGO_TARGET_DIR=$work/target CARGO_INCREMENTAL=0
    for arm in main engine join; do
        # (a checkout gives each file that differs the time of now, so Cargo builds it again)
        git checkout --quiet --detach "${!arm}"
        cargo build --locked --release --bin antt --config profile.release.lto=false --config profile.release.codegen-units=16
        [[ ! $(git status --short) ]]
        cp "$work/target/release/antt" "$work/programs/$arm"
        echo "$arm ${!arm} $(sha256sum "$work/programs/$arm" | cut -d ' ' -f 1)" | tee -a "$out/programs"
    done
    ;;
limits)
    # The two numbers were measured on a Mac with main 51d203163 and with engine: one step less stops it, in both.
    python3 -IB trial/limits.py "$work/programs" "$out" antt/lib:28320:1000 rattle/logic/types:249560:12
    ;;
*) exit 2 ;;
esac
