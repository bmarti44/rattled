#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# By the Rattled project, after https://github.com/anthropics/rattle/pull/171.

# check.sh fails if a case prints its error and then ends with any status but 1.
set -eu

here=$(realpath "$(dirname "$0")")
cases=$TEST_TMPDIR/readme/tests/unsupported
mkdir -p "$cases/case/src"
cp "$here/compare.awk" "$cases"
cd "$TEST_TMPDIR"
printf '## What is unsupported\n\n- A limit.\n' > readme/README.md
printf '// Limit: A limit.\n// Error: refused\nfn case() {}\n' > "$cases/case/src/lib.rt"

for status in 0 1 7; do
  printf '#!/bin/bash\nprintf "error: refused\\n --> %s:3:1\\n"\nexit %s\n' readme/tests/unsupported/case/src/lib.rt $status > case.sh
  chmod +x case.sh
  mkdir "$status"
  got=0
  TEST_TMPDIR=$TEST_TMPDIR/$status "$here/check.sh" readme/README.md case.sh > out 2>&1 || got=$?
  if [ $((got == 0)) != $((status == 1)) ]; then
    cat out
    echo "check.sh ended with status $got for a case that ends with $status"
    exit 1
  fi
done
