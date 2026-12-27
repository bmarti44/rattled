#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Runs ../../verdict.sh with a compiler for macOS in build/rattle, on Linux. The workflow macos.yml does this, since no
# target of Bazel has that compiler. It needs the network and an hour.

set -euo pipefail
# shellcheck source=common.sh
source "$(dirname "$(realpath "$0")")/common.sh"

package=tests/programs/hello
about=targets/aarch64-macos/verdict.txt

gives "//$package" "target: aarch64-macos, as the compiler says"
grep -qF "or macOS kills it (status 137)" "$work/output"
grep -qF "settings: an Apple processor with macOS 15 or later, no crate's tests" "$work/output"
if grep "^other programs: \|x86-64-v3" "$work/output"; then exit 1; fi
grep "^page: " "$about" | cut -d' ' -f2- > "$work/page"
[ -s "$work/page" ]
grep -xFf "$work/page" "$work/output" | cmp "$work/page" -

# A Mach-O file names its processor at byte 4.
refused "its executable isn't one for aarch64-macos" "" "printf '\\7' | dd conv=notrunc bs=1 seek=4 of=hello"

package=tests/programs/cat/vectored refused "a proof of it fails" "makes the system call \`readv\`"

git rm -q "$about"
git commit -qm "No words for this target"
refused "the compiler is for aarch64-macos, where this gives no verdict yet" ""
echo "passed"
