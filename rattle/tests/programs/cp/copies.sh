#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: `whole` is new.

# copies.sh CP NAMED WHOLE: each copies a file that takes several reads, over a longer one.
set -euo pipefail

cp=$(realpath "$1") named=$(realpath "$2") whole=$(realpath "$3")
cd "$TEST_TMPDIR"
seq 3000 > in

seq 4000 > out
"$cp"
cmp in out

seq 4000 > other
"$named" in other
cmp in other

seq 4000 > last
"$whole" in last
cmp in last

# A file that isn't there leaves the other as it is.
status=0
"$whole" missing last || status=$?
[[ $status == 1 ]]
cmp in last
