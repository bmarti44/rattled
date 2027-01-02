#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# A new repository without parents, alternates or a path back to files outside the input set.
set -euo pipefail
cd "$1"
mapfile -t files < rattle/tests/verdict/inputs
git --literal-pathspecs archive HEAD -- "${files[@]}" | tar -xf - -C "$2"
git init -q "$2"
git -C "$2" add -f -- .
git -C "$2" -c user.name=verdict -c user.email=verdict@example.invalid -c commit.gpgsign=false commit -qm Inputs
# No attributes filter, ignored file, altered mode or changed line ending may affect what was copied.
git --literal-pathspecs ls-tree -rz HEAD -- "${files[@]}" > "$2/.git/expected"
git -C "$2" ls-tree -rz HEAD | cmp - "$2/.git/expected"
find "$2" -type l -print0 | while IFS= read -rd '' link; do
  [[ $(realpath -m "$link") == "$2"/* ]] || { echo "link leaves the verdict inputs: $link" >&2; exit 1; }
done
