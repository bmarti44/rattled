#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh STEP, for .github/workflows/diff.yml: check watch prove test end.
#
# Since December 31, 2026 full runs have lost ten machines, by all signs only ones on AWS, and nobody knows why. This runs on up
# to nine such machines the parts that were lost on January 1, as a second attempt of run 53159156359 would, and trial/watch.py
# says every ten seconds how the machine is doing. Part 3 was lost too, but alone it would have to make what other parts give it.
set -euo pipefail
[[ $# == 1 && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
watch=/dev/shm/watch # in memory, since the root disk may be what fails
parts=(14 7 9) at_most=9

case $1 in
    check)
        parent=51d203163d8ddfee8e1acf7bab4550d4b9fff04a
        [[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
        [[ $(git show -s --format=%P HEAD) == "$parent" ]]
        [[ -z $(git diff --name-only --no-renames "$parent" HEAD -- . ':(exclude)trial' ':(exclude).github/workflows/diff.yml') ]]
        [[ -z $(git config --get-all http.https://github.com/.extraheader || true) ]] # no token on the disk
        ;;
    watch)
        # This step alone has the token, and it ends before Bazel starts. The program reads it from a pipe.
        token=${TOKEN:?}
        unset TOKEN
        mkdir "$watch"
        # shellcheck disable=SC2024 # the file is this user's, in memory
        printf '%s' "$token" | sudo -n setsid python3 -IB trial/watch.py "$GITHUB_REPOSITORY" "$GITHUB_SHA" \
            "machine ${MACHINE:?}" "$watch" "$at_most" > "$watch/said" 2>&1 &
        unset token
        for _ in {1..120}; do
            sleep 1
            if [[ -s $watch/place || ! -d /proc/$! ]]; then break; fi # it has a place, or has given up
        done
        cat "$watch/said"
        place=$(< "$watch/place")
        if [[ $place == 0 ]]; then
            echo "$at_most machines on AWS are at work already, so this one ends"
        else
            part=${parts[(place - 1) % ${#parts[@]}]}
            echo "This is machine $place of at most $at_most, and it runs part $part"
            echo "part=$part" >> "$GITHUB_OUTPUT"
        fi
        ;;
    prove)
        tools/ci/measure.py "prove-$PART" python3 tools/ci/shares.py prove "$PART" "$PARTS"
        ;;
    test)
        sudo sysctl --quiet --write kernel.core_pattern=core
        tools/ci/measure.py "part-$PART" tools/ci/tests.py "$PART" "$PARTS" --define=checked=run
        ;;
    end)
        touch "$watch/stop"
        for _ in {1..90}; do
            if ! pgrep -f trial/watch.py > /dev/null; then break; fi
            sleep 1
        done
        cat "$watch/said"
        mkdir kept
        cp "$watch/lines" kept/lines.txt
        cp -- prove-*.json part-*.json costs-*.json.gz kept/ || true
        ;;
    *) exit 1 ;;
esac
