#!/usr/bin/env bash
# By the Rattled project. Check proofs for the program crates without trying to link them.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
export LC_ALL=C
case $1 in aarch64-linux|aarch64-macos) ;; *) exit 2 ;; esac
tools/ci/use-antt
sha256sum rattle/build/rattle
# Stop when both compilers that run on x86-64 have been made. There is no native compiler in this trial.
file=rattle/targets/aarch64-linux/tests/whole.sh
grep -qx 'compiler build/rattle' "$file"
bash -c "$(sed '/^compiler build\/rattle$/q' "$file")" "$file" "$1"
sha256sum rattle/build/rattle{,.ordered}
rattle/build/rattle --version
rattle/build/rattle.ordered --version
mkdir -p answers
target=$1
cd rattle
build=(bazelisk build --noshow_progress "--define=target=$target")
if [[ $target = aarch64-macos ]]; then build+=(--define=library=macos); fi
grep -F ' --output_groups=crate_theorem ' ../.github/workflows/macos.yml
"${build[@]}" --output_groups=crate_theorem //tests/programs/reopen //examples/ray_tracer/claim
test -s bazel-bin/tests/programs/reopen/reopen.theorem
test -s bazel-bin/examples/ray_tracer/claim/claim.theorem
sha256sum bazel-bin/tests/programs/reopen/reopen.theorem bazel-bin/examples/ray_tracer/claim/claim.theorem > ../answers/theorems
cat ../answers/theorems
for file in bazel-bin/tests/programs/reopen/reopen bazel-bin/examples/ray_tracer/claim/claim;do
  test ! -e "$file"
  test ! -e "$file.verdict"
done
# Prove that changing a claim to a false one is caught in this very group.
grep -q 'is_unwanted call = is_among call' tests/programs/reopen/proofs/Refutations.antt
sed -i 's/is_among call \[ "lseek"/is_among call [ "write", "lseek"/' tests/programs/reopen/proofs/Refutations.antt
git diff --exit-code tests/programs/reopen/proofs/Refutations.antt && exit 1
if "${build[@]}" --output_groups=crate_theorem //tests/programs/reopen > ../answers/expected 2>&1; then
  echo "The checker accepted an intentionally false statement"; exit 1
fi
grep -E 'error|Refutations' ../answers/expected | tail -12
grep -Fq 'Refutations.antt' ../answers/expected
