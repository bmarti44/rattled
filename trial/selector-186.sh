#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
tools/ci/use-antt
cd rattle
for mode in keep take record off; do
  echo "Checking $mode"
  /usr/bin/time -f '%e seconds' bazelisk aquery --noshow_progress --define=checked="$mode" --output=text --include_commandline=false \
    'set(//compiler/resolve:resolve //compiler/resolve:resolve.tests //compiler/base/memo //library/core)' > "$RUNNER_TEMP/$mode"
  awk '/^action /{check=0} /Inputs:.*bazel\/checked.sh/{check=1} /Outputs:.*\.(theorem|contracts|typing)([^/a-zA-Z]|$)/{print check,substr($0,1,360)}' "$RUNNER_TEMP/$mode" |head -26
  awk '/Output.*resolve.theorem[, ]/{print;exit}' "$RUNNER_TEMP/$mode" |cut -c1-412
  grep -c 'checked.sh' "$RUNNER_TEMP/$mode" || true
done
