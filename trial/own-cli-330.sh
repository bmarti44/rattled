#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -eu -o pipefail
tools/ci/use-antt
cd rattle
bazelisk build --noshow_progress --norun_validations --define=checked=off --output_groups=own_proofs //compiler/cli/rattle:rattle.crate
file=bazel-bin/compiler/cli/rattle/rattle.crate.theorem
test -s "$file"
sha256sum "$file"
ls -l bazel-bin/compiler/cli/rattle/*.theorem
