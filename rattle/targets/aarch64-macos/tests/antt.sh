#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# antt.sh PART/PARTS: builds AnTT's test programs on a Mac and runs those of one part, also the long ones. The rest of its
# gate, antt/devloop.sh, runs only on Linux: format and clippy, the checks of the sources and of its tools, the audit
# builds, the release build's tests and the doc-tests. The proved kernel runs on Linux alone too (antt/docs/core-checker.md).
# It asks for memory with Linux's numbers, in antt/kernels/proved/store/src/raw.rs, so on a Mac it gets none and answers
# that a limit is met. It accepts nothing. So its two packages are left out, and `antt_core_alone` and `antt_core_with_elab`,
# whose tests ask for that kernel.
#
# macos.yml doesn't run it again if all parts have passed with the same antt/, shell.sh and this file. So whatever else it
# reads has to stand there too.

set -euo pipefail
shell=$(cd "$(dirname "$0")" && pwd)/shell.sh
cd "$(dirname "$0")/../../../../antt"

brew install --quiet bash coreutils findutils gawk gnu-sed grep
tests=tools/par-tests
python3 $tests/par_tests.py build programs.json --skip antt-core:antt_core_alone --skip antt-core:antt_core_with_elab \
  -- --workspace --exclude antt-proved --exclude antt-proved-store
time "$shell" python3 $tests/par_tests.py run programs.json --ignored $tests/landing-skip-tests.txt --share "$1"
