#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Only for a trial. theorem.sh LABEL: makes the theorem of one crate, with every proof step below it, and fails if the file isn't there.
#
# Bazel ends with 0 and makes nothing if it is asked for the theorem of a target that has none, like a program with `cc_deps`, whose
# crate is the target NAME.crate. So this asks first which file the target gives, and makes sure that it refuses such a program.
set -euo pipefail
cd "$(dirname "$0")/../rattle"
without=//compiler/cli/rattle # a program with `cc_deps`
# No step takes its result from an earlier run, and none leaves it for another.
options=(--noshow_progress --define=checked=off --disk_cache= --remote_cache= --output_groups=crate_theorem)

# file_of LABEL: prints the one theorem that Bazel would make for it.
file_of() {
  local files
  files=$(bazelisk cquery "${options[@]}" --output=files "$1" 2> cquery.log) || { cat cquery.log >&2; return 2; }
  files=$(grep '\.theorem$' <<< "$files") || { echo "error: $1 makes no theorem" >&2; return 1; }
  [[ $files != *$'\n'* ]] || { echo "error: $1 makes more than one theorem: $files" >&2; return 2; }
  echo "$files"
}

for it in user.bazelrc build/checked build/compiler-theorems build/given-steps build/run-steps; do
  [[ ! -e $it ]] || { echo "error: $it is here, and proof steps could come from there"; exit 1; }
done
out=$(bazelisk info output_path)
made() { find "$out" -name '*.theorem' -o -name '*.contracts' -o -name '*.typing' -o -name '*.logic' 2> /dev/null; }
[[ -z $(made | head -n 1) ]] || { echo "error: a proof step has left its file already"; exit 1; }

status=0
file_of "$without" || status=$?
[[ $status == 1 ]] || { echo "error: $without has to be refused for having no theorem, and the status was $status"; exit 1; }
echo "That is as it has to be."

file=$(file_of "$1")
echo "$1 gives $file"
touch ../began
SECONDS=0
bazelisk build "${options[@]}" "$1"
echo "Bazel took $SECONDS s"
file=$(bazelisk info execution_root)/$file
[[ -f $file && -s $file && $file -nt ../began ]] || { echo "error: $file isn't there, is empty or is older than this build"; exit 1; }
echo "Of $(made | wc -l) files of proof steps, this is the one that was asked for:"
ls -l "$file"
sha256sum "$file"
