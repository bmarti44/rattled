#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Runs AnTT's test programs on Macs, also the long ones.
#
#   antt.sh build ARCHIVE              builds them, and packs all that they start
#   antt.sh run ARCHIVE PART/PARTS     runs those of one part, on any Mac whose checkout lies at the same path
#
# The rest of AnTT's gate, antt/devloop.sh, runs only on Linux: format and clippy, the checks of the sources and of its
# tools, the audit builds, the release build's tests and the doc-tests. The proved kernel runs on Linux alone too
# (antt/docs/core-checker.md). It asks for memory with Linux's numbers, in antt/kernels/proved/store/src/raw.rs, so on a Mac
# it gets none and answers that a limit is met. It accepts nothing. So its two packages are left out, and `antt_core_alone`
# and `antt_core_with_elab`, whose tests ask for that kernel.
#
# If this reads anything new outside antt/, name it in the job `antt-changed` of macos.yml too.

set -euo pipefail
shell=$(cd "$(dirname "$0")" && pwd)/shell.sh archive=$PWD/$2 tests=tools/par-tests
cd "$(dirname "$0")/../../../../antt"

case $1 in
  build)
    python3 $tests/par_tests.py build programs.json --skip antt-core:antt_core_alone --skip antt-core:antt_core_with_elab \
      -- --workspace --exclude antt-proved --exclude antt-proved-store
    # The tests also start AnTT's own programs, load a library, and write to target/tmp. They are much alike, so zstd looks
    # back far. Without these two settings of tar, a Mac packs a file `._NAME` beside each one that has an attribute.
    mkdir -p target/tmp
    { printf '%s\n' programs.json target/tmp; find target/debug -type f -perm -u+x ! -name 'build-script-*'; } |
      COPYFILE_DISABLE=1 tar --no-xattrs -cf - -T - | zstd -T0 --long=27 -q -o "$archive"
    ls -l "$archive"
    ;;
  run)
    brew install --quiet bash coreutils findutils gawk gnu-sed grep
    zstd -dc --long=27 "$archive" | tar -xf -
    time "$shell" python3 $tests/par_tests.py run programs.json --ignored $tests/landing-skip-tests.txt --share "$3"
    ;;
  *) echo "error: the first word is build or run"; exit 2 ;;
esac
