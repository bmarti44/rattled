#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -eu -o pipefail
tools/ci/use-antt
cd rattle
bazelisk test --noshow_progress --test_output=all --test_env=RATTLED_PROOF_TIMES=1 //compiler/antt-facade:stacks_test //compiler/antt-facade:axioms_test //compiler/antt-facade:pieces_test //compiler/antt-facade:held_test > "$RUNNER_TEMP/roots" 2>&1 || { tail -100 "$RUNNER_TEMP/roots"; exit 1; }
tail -9 "$RUNNER_TEMP/roots"
grep -m2 'antt-time-v1 .* check ' "$RUNNER_TEMP/roots"
