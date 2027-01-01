#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# same.sh: the trial is one commit on the change, and that is one commit on the base. The trial changes no file but its own.
set -euo pipefail
parent=$(<trial/parent) base=$(<trial/base)
[[ $parent =~ ^[a-f0-9]{40}$ && $(git show -s --format=%P HEAD) == "$parent" ]]
[[ $base =~ ^[a-f0-9]{40}$ && $(git show -s --format=%P "$parent") == "$base" ]]
diff -u <(printf '%s\n' .github/workflows/diff.yml trial/{audit.py,base,compiler.sh,fault-inherited-{lost,uncalled}.patch,job.sh,limits.json,ordinary,parent,pilot.py,same.sh,test_audit.py}) \
    <(git diff --name-only --no-renames "$parent" HEAD)
git diff --exit-code --quiet HEAD --
