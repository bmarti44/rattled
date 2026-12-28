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

package=library/std/tests/system/files_and_peers refused "a proof of it fails" "makes the system call \`sendmsg\`"

# A program that can start threads has another compiler there, build/rattle.ordered, which whole.sh makes too.
in_order=" with ordered loads"
if [ "$(of_target "options$in_order")" ]; then
  if grep "FEAT_LRCPC2" "$work/page"; then exit 1; fi
  of_target "page$in_order" > "$work/page"
  gives_in_order() {
    gives "//$1" "settings: $(of_target "processor$in_order"), no crate's tests"
    grep -xFf "$work/page" "$work/output" | cmp "$work/page" -
    ran=0
    [ "$(uname -m)" != aarch64 ] || "build/verdicts/$1/${1##*/}.verdict/${1##*/}" > /dev/null || ran=$?
  }
  threaded=tests/programs/counter
  gives_in_order $threaded
  sed -nE 's/^ *status = ([0-9]+),$/\1/p' $threaded/BUILD.bazel > "$work/status"
  [ "$(uname -m)" != aarch64 ] || [ $ran = "$(cat "$work/status")" ]
  # macos.yml starts it on Macs, once it has compared the file with its page.
  [ -z "${KEEP:-}" ] || cp build/verdicts/$threaded/counter.verdict/counter "$work/output" "$work/status" "$KEEP"

  # The answer before the proofs only picks a compiler. With a wrong one, the last step refuses the program, or the verdict
  # is by the theorem for threads, which holds of one thread too.
  sed -i 's/if grep -q " starts a thread, /if ! grep -q " starts a thread, /' verdict.sh
  git commit -q -m "The answer turned round" verdict.sh
  package=$threaded refused "a proof of it fails" "starts a thread, which a verdict by this compiler doesn't allow"
  gives_in_order tests/programs/hello
  [ $ran = 0 ]
  git reset -q --hard HEAD~

  mv build/rattle.ordered "$work"
  package=$threaded refused "it can start a thread, which takes the compiler build/rattle.ordered, and there is none" ""
fi

git rm -q "$about"
git commit -qm "No words for this target"
refused "the compiler is for $compiled_for, where this gives no verdict yet" ""
echo "passed"
