#!/bin/sh
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# names.sh TABLE: prints src/calls/names.rt, the names in the table that the logic has, so that they stand in one place, and the
# two that no row has: a panic's message, which the runtime writes, and the exit. If this misread a row, the crate's proof would
# fail.

set -eu
rows=$(grep -oE '(\("|name = ")[a-z0-9_]+"' "$1")
echo 'pub(crate) const NAMES: &[&str] = &["report", "exit_group",'
echo "$rows" | sed -E 's/^[^"]*(.*)/    \1,/'
echo '];'
