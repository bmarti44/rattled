#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Runs ../../verdict.sh with a compiler in build/rattle that isn't for x86-64 Linux. The workflow macos.yml does this on
# Linux, since no target of Bazel has that compiler, and command.sh does it on ARM64. It needs the network and half an hour.
# What is about programs with threads is in ordered.sh.

set -euo pipefail
# shellcheck source=common.sh
source "$(dirname "$(realpath "$0")")/common.sh"

package=tests/programs/hello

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

case $compiled_for in
  aarch64-macos)
    package=library/std/tests/system/files_and_peers refused "a proof of it fails" "makes the system call \`sendmsg\`"
    ;;
  aarch64-linux)
    # A stream writes several buffers at once. The other program also receives a message with a peer address.
    for example in library/std/tests/system/files_and_peers tests/buffer_lists/messages; do
      gives "//$example" "target: $compiled_for, as the compiler says"
      grep -qF "settings: $(of_target processor), no crate's tests" "$work/output"
      grep -qxF 'axioms: none' "$work/output"
      name=${example##*/}
      file=build/verdicts/$example/$name.verdict/$name
      digest=$(sha256sum < "$file" | cut -d' ' -f1)
      grep -qxF "executable: $PWD/$file, SHA-256 $digest" "$work/output"
      # Run the file that the verdict names, in addition to the ordinary program tests.
      if [ "$(uname -sm)" = "Linux aarch64" ]; then
        if [ "$name" = files_and_peers ]; then
          mkdir "$work/peers"
          timeout 60 "$file" "$work/peers" > "$work/actual"
          cmp "$example/expected.txt" "$work/actual"
        else
          timeout 60 "$file" > "$work/actual"
          [ ! -s "$work/actual" ]
        fi
      fi
    done
    package=tests/programs/linux/others refused "a proof of it fails" "makes the system call \`openat2\`"
    ;;
esac

# Before the proofs, the script asks whether the program can start a thread, and then takes another compiler. ordered.sh is about
# that. With a wrong answer, the last step refuses the program.
if [ "$(of_target "options with ordered loads")" ]; then
  sed -i 's/if grep -q " starts a thread, /if ! grep -q " starts a thread, /' verdict.sh
  git commit -q -m "The answer turned round" verdict.sh
  package=tests/programs/counter refused "a proof of it fails" "starts a thread, which a verdict by this compiler doesn't allow"
  git reset -q --hard HEAD~
fi

git rm -q "$about"
git commit -qm "No words for this target"
refused "the compiler is for $compiled_for, where this gives no verdict yet" ""
echo "passed"
