#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh STEP, for .github/workflows/diff.yml: check beat prove test end.
#
# Part 12 of run 457 lost its machine in both attempts, and nobody knows why. This runs it again as the second attempt did, which
# took nothing from other parts, and trial/beat.py says every 20 seconds how the machine is doing. LIMIT tells the two kinds of job
# apart:
#
#   outside   as in run 457. kept_antt.py starts Bazel's server before measure.py runs, so its steps have no limit of memory and
#             share a control group with GitHub's agent
#   inside    Bazel's server is stopped before each measure.py, which then starts it anew within its limit
#
# All else is as in tests.yml, with the compiler and AnTT that run 457 made from the parent of this commit.
set -euo pipefail
[[ $# == 1 && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ $LIMIT == outside || $LIMIT == inside ]]
beat=${RUNNER_TEMP:?}/beat

# followed COMMAND...: the command, with the lines of beat.py among its own. They stay in the log up to the end.
followed() {
    local status=0 tail
    tail -n 0 -F "$beat" 2> /dev/null &
    tail=$!
    if [[ $LIMIT == inside ]]; then (cd rattle && bazelisk shutdown); fi
    "$@" || status=$?
    kill "$tail" || true
    return "$status"
}

case $1 in
    check)
        parent=7bf480efaef4083f558f71090391705b4d54aa9b
        [[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
        [[ $(git show -s --format=%P HEAD) == "$parent" ]]
        [[ -z $(git diff --name-only --no-renames "$parent" HEAD -- . ':(exclude)trial' ':(exclude).github/workflows/diff.yml') ]]
        [[ -z $(git config --get-all http.https://github.com/.extraheader || true) ]] # no token on the disk
        ;;
    beat)
        # Only this step has the token, and it ends before Bazel starts. The program reads it from a pipe.
        token=${GH_TOKEN:-}
        unset GH_TOKEN
        printf '%s' "$token" | setsid python3 -IB trial/beat.py "$beat" "trial of a lost machine, limit $LIMIT, $MACHINE" > "$beat.err" 2>&1 &
        line='^\[beat\] [0-9:]{8} .* waited % memory [0-9]+/[0-9]+, disk [0-9]+/[0-9]+, processor [0-9]+ '
        for _ in {1..90}; do
            sleep 1
            if grep -Eq "$line" "$beat" 2> /dev/null; then break; fi
        done
        cat "$beat" "$beat.err"
        grep -Eq "$line" "$beat" # without these numbers the job would say nothing, so it ends here
        ;;
    prove)
        followed tools/ci/measure.py "prove-$PART" python3 tools/ci/shares.py prove "$PART" "$PARTS"
        ;;
    test)
        sudo sysctl --quiet --write kernel.core_pattern=core
        followed tools/ci/measure.py "part-$PART" tools/ci/tests.py "$PART" "$PARTS" --define=checked=run
        ;;
    end)
        touch "$beat.stop"
        for _ in {1..60}; do
            sleep 1
            if [[ $(tail -n 1 "$beat") == '[beat] ended' ]] && ! pgrep -f trial/beat.py > /dev/null; then break; fi
        done
        cat "$beat.err"
        mkdir -p kept
        cp "$beat" kept/beat.txt
        cp -- prove-*.json part-*.json costs-*.json.gz times-*.log.gz profile-*.gz results-*.json kept/ || true
        ;;
    *) exit 1 ;;
esac
