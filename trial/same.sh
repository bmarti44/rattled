#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# same.sh: the trial is one commit on the base, and changes no file but its own.
set -euo pipefail
parent=$(<trial/parent)
[[ $parent =~ ^[a-f0-9]{40}$ && $(git show -s --format=%P HEAD) == "$parent" ]]
diff -u <(printf '%s\n' .github/workflows/diff.yml trial/{audit.py,compiler.sh,hints.patch,job.sh,limits.json,parent,pilot.py,same.sh}) \
    <(git diff --name-only --no-renames "$parent" HEAD)
git diff --exit-code --quiet HEAD --
