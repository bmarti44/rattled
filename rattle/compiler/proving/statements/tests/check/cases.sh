#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Each shard keeps its own earlier cases, summaries, interfaces and private writable cache.
# Compare the prepared files after every shard, including the cold controls in the trial.
set -euo pipefail
prepared=$(realpath "$(dirname "$0")/case_core.modules")
mkdir -p "$1"
cp -RL "$CHECKED_LOGIC/." "$1"
if [[ ${COLD_CASES:-no} != yes ]]; then
    cp -L "$prepared"/Rattle.core.*.oantt "$1"
    # Each shard rechecks one module, even when AnTT can reuse the rest.
    sample=$(awk -v n="$((${TEST_SHARD_INDEX:-0} + 1))" 'NR == n { print $2 }' "$prepared/sums")
    [[ $sample == Rattle.core.*.oantt && $sample != */* ]]
    rm "$1/$sample"
fi
chmod -R u+w "$1"
export CASE_INTERFACE=$1/core.interface
"$(dirname "$0")/check" "$@"
cmp "$prepared/core.interface" "$CASE_INTERFACE"
(cd "$1" && sha256sum -c "$prepared/sums" > /dev/null)
echo "statement core agrees in shard ${TEST_SHARD_INDEX:-0} ($(wc -l < "$prepared/sums") modules)"
