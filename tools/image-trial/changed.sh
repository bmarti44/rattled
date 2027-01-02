#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Trial only. Run an unprofiled control on the same changed sources and machine as both renewal builds.
set -euo pipefail
[[ ${GITHUB_REF:?} == refs/heads/trial/twenty-profile-pinned ]]
work=${RUNNER_TEMP:?}/profile
# Use the manual job's unprofiled control on the very same worker. Keep A and B from its first comparison.
sed '/^case \${1:?} in/,$d' tools/ci/learn-profile > "$work/control.sh"
# shellcheck source=/dev/null
source "$work/control.sh"
compiler U
proofs U
python3 -B tools/ci/profile_steps.py measure "$work" UA | tee learned/stale
python3 -B tools/ci/profile_steps.py measure "$work" UB | tee learned/fresh
git diff --exit-code --quiet HEAD --
