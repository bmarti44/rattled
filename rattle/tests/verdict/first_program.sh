#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Runs ../../verdict.sh in another module for what takes `std`: a first program, and the program that runs a library's tests.
# It proves the library once for both. It needs the network and half an hour.

set -euo pipefail
here=$(dirname "$(realpath "$0")")
# shellcheck source=parts.sh
source "$here/parts.sh" 2 first
# shellcheck source=common.sh
source "$here/common.sh"

# A program at the root of its module, as docs/FIRST_PROGRAM.md has it.
mkdir -p "$work"/midpoint/{probe/,}src
cd "$work/midpoint"
cp "$tree/rattle/tests/outside/.bazelversion" .
echo '/bazel-*' > .gitignore
printf 'bazel_dep(name = "rattle")\nlocal_path_override(module_name = "rattle", path = "%s")\n' "$tree/rattle" > MODULE.bazel
printf '%s\n' 'load("@rattle//bazel:rules.bzl", "rattle_binary")' \
  'rattle_binary(name = "midpoint", deps = ["@rattle//library/std"])' > BUILD.bazel
tail -n +4 "$tree/rattle/tests/first_programs/midpoint/keeps.rt" > src/main.rt
# A library beside it, with a test.
cat > probe/BUILD.bazel << 'END'
load("@rattle//bazel:rules.bzl", "rattle_library", "rattle_test")
rattle_library(name = "probe", crate_features = ["tested"])
rattle_test(name = "probe_test", crate = "probe")
END
printf 'pub fn three() -> u8 {\n    3\n}\n\n#[test]\nfn is_three() {\n    assert!(three() == 3);\n}\n' > probe/src/lib.rt
git init -q
git config user.name "The verdict's test"
git config user.email test@example.invalid
bazelisk --output_base="$work/other" build --nobuild --@rattle//bazel:rattle=@rattle//:bootstrapped //:midpoint
bazelisk --output_base="$work/other" shutdown
git add -A
git commit -qm "A program"
if [[ $part = all || $part = 0 ]]; then
gives //:midpoint "covered: at least what the program reaches of each crate."
grep -qF "A run that can't go on for lack of stack or memory ends with status 133 and no message" "$work/output"
grep -qF "axioms: none" "$work/output"
[ "$(build/verdicts/midpoint.verdict/midpoint)" = $'4\n150' ]
[ -z "$(git status --porcelain)" ]
fi

# The program that runs a library's tests has those in it.
if [[ $part = all || $part = 1 ]]; then
gives //probe:probe_test_harness '  --tests "probe"'
[ "$(grep '^  --' "$work/output" | sort)" = $'  --feature "probe/tested"\n  --tests "probe"' ]
fi
echo "passed"
