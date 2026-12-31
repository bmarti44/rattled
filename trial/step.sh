#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Has Bazel check the contracts of std, with the options of the tests that failed. It keeps its profile, which has the memory in use.
set -euo pipefail
cd "$(dirname "$0")/../rattle"
exec bazelisk build --noshow_progress --norun_validations --profile="$PWD/../crash/profile.gz" //tests/maccrash:std
