#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Runs every case, in a cache that has what the build checked of the logic.
set -euo pipefail

mkdir -p "$1"
cp -RL "$CHECKED_LOGIC/." "$1"
chmod -R u+w "$1"
exec "$(dirname "$0")/check" "$@"
