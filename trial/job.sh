#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# job.sh: what .github/workflows/diff.yml does in this trial. It runs the test that names the libraries which a compiler is built
# with, for all three targets, without a fault and with seven. Every fault stays on the machine, and no compiler is made.
set -euo pipefail
[[ ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch && $(uname -sm) == 'Linux x86_64' ]]
root=$PWD out=$PWD/said
mkdir -p "$out"
bazel=(bazelisk test --noshow_progress --norun_validations --keep_going --cache_test_results=no --test_output=all)

cd rattle
wrong=
for fault in none lost stated swapped foreign swapping order merge; do
  [ $fault = none ] || python3 -B "$root/trial/plant.py" $fault "$root"
  for target in x86_64-linux aarch64-linux aarch64-macos; do
    status=0
    "${bazel[@]}" "--define=target=$target" //compiler/proving/logic-hashes/tests:libraries_test \
      > "$out/lists-$fault-$target.log" 2>&1 || status=$?
    case $fault-$target in
      none-* | lost-x86_64-linux | stated-x86_64-linux | swapped-x86_64-linux | merge-*-linux) expected=0 ;; # nothing changes there
      *) expected=3 ;; # a test that fails, and no failed build
    esac
    echo "$fault $target: $status, expected $expected" | tee -a "$out/lists"
    [ $status = $expected ] || wrong=yes
  done
  git -C "$root" checkout -q -- rattle/bazel rattle/targets rattle/compiler
done
[ -z "$wrong" ]
