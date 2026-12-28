#!/bin/sh
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Tries on one of GitHub's Macs what the model in `../src` says of macOS and of libSystem's functions.
# `start.py` tries what it says of a process at its start, and needs a program that our compiler or its writer wrote.
set -eu
if [ "${GITHUB_ACTIONS:-}" != true ]; then
  echo "error: this tests macOS itself with code from a port, so it runs only on GitHub's Macs, by the workflow macos.yml" >&2
  exit 1
fi
here=$(cd "$(dirname "$0")" && pwd)
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
clang -DON_GITHUBS_MACS -O1 -Wall -o "$out/facts" "$here/facts.c"
clang -DON_GITHUBS_MACS -O1 -Wall -o "$out/answers" "$here/answers.c" "$here/call.s"
clang -DON_GITHUBS_MACS -O1 -Wall -o "$out/frames" "$here/frames.c" "$here/measure.s"
failed=0
for test in facts answers frames; do
  echo "== $test"
  "$out/$test" || failed=1
done
exit "$failed"
