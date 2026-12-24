#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Checks that core, compiled five times, gives the same interfaces and object each time.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
root=$(realpath -s "$(dirname "$0")/../../library/core/src/lib.rt")
mkdir -p "$1"
cd "$1"

words=(--crate-name core --proved --library-crates core "$root")
for run in 1 2 3 4 5; do
    "$rattle" interface --output $run.rti --codegen-output $run.rtc "${words[@]}"
    "$rattle" object --baseline --output $run.rto "${words[@]}"
    [ $run = 1 ] || for file in rti rtc rto; do cmp 1.$file $run.$file; done
done
