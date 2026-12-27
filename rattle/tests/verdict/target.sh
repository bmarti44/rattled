#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Runs ../../verdict.sh with a compiler in build/rattle that isn't for x86-64 Linux. The workflow macos.yml does this on
# Linux, since no target of Bazel has that compiler, and command.sh does it on ARM64. It needs the network and an hour.

set -euo pipefail
# shellcheck source=common.sh
source "$(dirname "$(realpath "$0")")/common.sh"

package=tests/programs/hello
compiled_for=$(build/rattle --version | sed -nE 's/^[^,]* for ([a-z0-9_]+-[a-z0-9]+),.*/\1/p')
about=targets/$compiled_for/verdict.txt
of_target() { sed -nE "s/^$1: ?//p" "$about"; }

gives "//$package" "target: $compiled_for, as the compiler says"
grep -qF "or $(of_target system) kills it (status 137)" "$work/output"
grep -qF "settings: $(of_target processor), no crate's tests" "$work/output"
if grep "^other programs: \|x86-64-v3" "$work/output"; then exit 1; fi
of_target page > "$work/page"
[ -s "$work/page" ]
grep -xFf "$work/page" "$work/output" | cmp "$work/page" -

# The first of the bytes that name the processor.
case $compiled_for in
  aarch64-macos) at=4 ;;
  aarch64-linux) at=18 ;;
esac
refused "its executable isn't one for $compiled_for" "" "printf '\\7' | dd conv=notrunc bs=1 seek=$at of=hello"

package=tests/programs/cat/vectored refused "a proof of it fails" "makes the system call \`readv\`"

git rm -q "$about"
git commit -qm "No words for this target"
refused "the compiler is for $compiled_for, where this gives no verdict yet" ""
echo "passed"
