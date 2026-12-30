#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -eu -o pipefail
tools/ci/use-antt
mkdir -p rattle/build/compiler-theorems
where=rattle/build/compiler-theorems
bin=rattle/bazel-bin/compiler
function prove_both() {
    (cd rattle && bazelisk build --noshow_progress --define=checked=compiler --output_groups=crate_theorem //compiler/base:base //compiler/limits:limits)
}
prove_both
base=$bin/base/base.theorem.compiler-record
limits=$bin/limits/limits.theorem.compiler-record
ls -lh "$base" "$limits"
cp "$base"/*.tar "$where/"
cp "$base"/*.tar wanted.tar
printf '{}\n' > "$where/sample.json"
# One hit outside the withheld sample, alongside an unrelated fresh proof.
prove_both
test -f "$base"/*.taken
test -f "$limits"/*.tar
stat -c '%i %y %z %s' "$limits"/*.tar > first
sha256sum "$limits"/*.tar > before
PART=12 python3 -B tools/ci/target_proofs.py compare x86_64 compiler success compiler
test -f "$base"/*.tar
cmp "$base"/*.tar wanted.tar
[ -z "$(find "$where" -name '*.tar' -print -quit)" ]
stat -c '%i %y %z %s' "$limits"/*.tar > second
diff -u first second
sha256sum -c before
echo 'Rebuilt just the missing proof and retained the unrelated one'

