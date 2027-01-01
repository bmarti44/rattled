#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# caches.sh FOLDER: lists, in order, the caches that `bazel build //FOLDER` left as it proved that program.
# Changed by the Rattled project: it also works for programs that aren't the compiler, and for another target in the tree
# that for-target.sh lays out, with BIN. It ends with an error if the proof of a crate isn't there, if its step was told to
# leave no files of the modules that it checked, or if its folder has none, as after a step that took its results from another
# build.

set -euo pipefail
shopt -s inherit_errexit
cd "$(dirname "$0")/../.."
source bootstrap/steps.sh
bin=$(realpath "${BIN:-bazel-bin}")

# Most programs use no logic beside the shared one, so none of these has to be there. antt-core refuses a proof that uses
# one which is missing.
shopt -s nullglob
printf '%s\n' "$bin"/bazel/checked_linux_logic.logic "$bin"/compiler/*.logic "$bin"/targets/*/*/*.logic "$bin"/targets/*/*/*/*.logic

listed=$(crates "$1")
for crate in $listed; do
  own=$bin/${crate%:*}/$(name "$crate")
  # `crates` also takes what BUILD.bazel names for another target or another case. Such a crate has no cache at all, and gets
  # only a note. If the program does use it, antt-core refuses the proof.
  [ "$crate" = "$1" ] || compgen -G "$own.*.cache" > /dev/null || { echo "note: no proof of $crate in $bin" >&2; continue; }
  # No other crate reads a program's contracts and types, so its theorem and its verdict check them. A verdict also type
  # checks its own part of each sliced crate.
  if [ "$crate" = "$1" ]; then steps='theorem verdict'
  elif grep -q 'sliced = True' "${crate%:*}/BUILD.bazel"; then steps='contracts theorem'
  else steps='contracts theorem typing'; fi
  for step in $steps; do
    [ -d "$own.$step.cache" ] || { echo "error: no $step of $crate in $bin, so nothing shows that it was proved" >&2; exit 1; }
    [ ! -e "$own.$step.cache/no-module-files" ] || {
      echo "error: the $step of $crate left no module files in $bin, so no kernel can check it again. Build it without --define module_files=needed" >&2
      exit 1
    }
    # antt-core reads only the files right in it and in its `long`.
    found=$(cd "$own.$step.cache" && find -L . -maxdepth 2 -type f -name '*.oantt' \( -path './long/*' -o ! -path './*/*' \) -print -quit) || {
      echo "error: the cache of the $step of $crate in $bin can't be read" >&2
      exit 1
    }
    [ -n "$found" ] || {
      echo "error: the $step of $crate has no checked modules in $bin, so nothing shows that it was proved. Build it with --define checked=off" >&2
      exit 1
    }
    echo "$own.$step.cache"
  done
done
