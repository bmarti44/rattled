#!/bin/sh
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Tries on this Mac what the model in `../src` says of macOS and of libSystem's functions.
# `start.py` tries what it says of a process at its start, and needs a program that our compiler or its writer wrote.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
clang -O1 -Wall -o "$out/facts" "$here/facts.c"
clang -O1 -Wall -o "$out/answers" "$here/answers.c" "$here/call.s"
clang -O1 -Wall -o "$out/frames" "$here/frames.c" "$here/measure.s"
failed=0
for test in facts answers frames; do
  echo "== $test"
  "$out/$test" || failed=1
done
exit "$failed"
