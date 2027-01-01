#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# swap.sh FOLDER TEST WORD...: Bazel runs each test under this. The test then finds recorder.sh where it looks for the
# compiler, and that runs FOLDER/real. All else of the test stays: its words, files, shards and sandbox.
set -euo pipefail
folder=$1 test=$2
shift 2
text=$(< "$test")
count=$({ /usr/bin/grep -o ' RATTLE=[^ ]*' <<< "$text" || true; } | /usr/bin/wc -l)
if ((count == 0)); then exec "$test" "$@"; fi
((count == 1)) && [[ -x $folder/real && -d ${TEST_UNDECLARED_OUTPUTS_DIR:?} ]] ||
  { echo "swap.sh: $count places for the compiler in $test, or nothing to put there"; exit 1; }
here=$TEST_UNDECLARED_OUTPUTS_DIR/recorded
/bin/mkdir "$here"
/bin/cp "${BASH_SOURCE[0]%/*}/recorder.sh" "$here/rattle"
/bin/chmod 700 "$here/rattle"
echo "$folder/real" > "$here/compiler" # no link, since Bazel packs this folder
/bin/mkdir "$here/log"
changed=$here/test
/usr/bin/sed "s| RATTLE=[^ ]*| RATTLE=$here/rattle|" <<< "$text" > "$changed"
/bin/chmod 700 "$changed"
exec "$changed" "$@"
