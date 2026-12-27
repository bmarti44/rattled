#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Runs ../../verdict.sh for a program in another module, and with a release in place of a repository. It needs the network
# and an hour.

set -euo pipefail
# shellcheck source=common.sh
source "$(dirname "$(realpath "$0")")/common.sh"

# A program in another module, whose MODULE.bazel names some other Rattled, and somebody's library by its hash.
mkdir -p "$work"/library/half/src "$work"/own/{tool,probe}/src
cd "$work/library"
printf 'module(name = "half")\nbazel_dep(name = "rattle")\n' > MODULE.bazel
cat > half/BUILD.bazel << 'END'
load("@rattle//bazel:rules.bzl", "rattle_library")
rattle_library(name = "half")
END
printf '#[total]\npub fn half_of_six() -> u8\n    ensures { result ≡ 3 }\n{\n    3\n}\n' > half/src/lib.rt
tar -czf "$work/half.tar.gz" MODULE.bazel half
cd "$work/own"
cp "$work/copy/rattle/.bazelversion" .
cat > MODULE.bazel << END
bazel_dep(name = "rattle")
local_path_override(module_name = "rattle", path = "$tree/rattle")
bazel_dep(name = "half")
archive_override(
    module_name = "half",
    integrity = "sha256-$(openssl dgst -sha256 -binary "$work/half.tar.gz" | base64)",
    urls = ["file://$work/half.tar.gz"],
)
END
cat > tool/BUILD.bazel << 'END'
load("@rattle//bazel:rules.bzl", "rattle_binary")
rattle_binary(
    name = "tool",
    crate_features = ["loud"],
    deps = ["@half//half", "@rattle//library/std"],
    test_deps = ["//probe"],
)
END
cat > probe/BUILD.bazel << 'END'
load("@rattle//bazel:rules.bzl", "rattle_library", "rattle_test")
rattle_library(name = "probe", crate_features = ["tested"])
rattle_test(name = "probe_test", crate = "probe")
END
printf 'pub fn three() -> u8 {\n    3\n}\n\n#[test]\nfn is_three() {\n    assert!(three() == 3);\n}\n' > probe/src/lib.rt
printf '#[never_panics]\nfn main() -> u8\n    ensures { result ≡ 3 }\n{\n    half::half_of_six()\n}\n' > tool/src/main.rt
git init -q
git config user.name "The verdict's test"
git config user.email test@example.invalid
git add -A
git commit -qm "A tool"
package=tool refused "no MODULE.bazel.lock" ""
"$work/bin/bazelisk" --ignore_all_rc_files --output_base="$work/other" build --nobuild \
  --experimental_convenience_symlinks=ignore --@rattle//bazel:rattle=@rattle//:bootstrapped //tool
"$work/bin/bazelisk" --ignore_all_rc_files --output_base="$work/other" shutdown
git add -A
git commit -qm "Its lock"
ours=$(git -C "$work/copy" rev-parse HEAD)
gives //tool "library, logic and rules: Rattled's, commit $ours"
# Only what is in the program counts, and `probe` is only in its tests.
[ "$(grep '^  --' "$work/output")" = '  --feature "tool/loud"' ]
grep -qF "promised of each run, if the machine does what docs/THREAT_MODEL.md assumes: no undefined behavior, no input or" \
  "$work/output"
grep -qF " output, no panic, and what \`main\`'s contract says" "$work/output"
status=0
build/verdicts/tool/tool.verdict/tool || status=$?
[ $status = 3 ]
[ -z "$(git status --porcelain)" ]
# The program that runs a library's tests has those in it.
gives //probe:probe_test_harness '  --tests "probe"'
[ "$(grep '^  --' "$work/output" | sort)" = $'  --feature "probe/tested"\n  --tests "probe"' ]
cp build/verdicts/tool/tool.verdict/tool.verdict.claim "$work/claim"

# What isn't in the commit gets in by no link and no local path, and no other Rattled judges it.
ln -s "$work/half.tar.gz" tool/away
git add -A
git commit -qm "A link to a file elsewhere"
package=tool refused "a link in the commit leads to files that aren't: tool/away" ""
git reset -q --hard HEAD~
sed -i '/^archive_override/,$d' MODULE.bazel
echo "local_path_override(module_name = \"half\", path = \"$work/library\")" >> MODULE.bazel
git commit -qam "A library as it is there"
package=tool refused "these come from a local path outside of the commit: half+" ""
git reset -q --hard HEAD~
package=tool refused "its rules are of another Rattled" "" "sed -i '1s/rattle+/some_fork+/' tool.verdict.rests_on"

# A program beside an unproved library says nothing about it, even if it has the name of a proved library's.
mkdir -p open/src
echo 'pub fn four() -> u8 { 4 }' > open/src/lib.rt
echo 'fn main() -> u8 { 3 }' > open/src/main.rt
for proved in False None; do # the rules take None for no proof, and Bazel for the default
  printf '%s\n' 'load("@rattle//bazel:rules.bzl", "rattle_binary", "rattle_library")' \
    "rattle_library(name = \"open\", proved = $proved)" 'rattle_binary(name = "open_verdict")' > open/BUILD.bazel
  git add -A
  git commit -qm "A library with \`proved = $proved\`"
  package=open refused "no program links all of it" ""
done
git reset -q --hard HEAD~2

# A weaker contract of `main` shows in the claim. It has the same words, so nothing else changes there.
sed -i 's/result ≡ 3/result ≡ result/' tool/src/main.rt
git commit -qam "A weaker promise"
gives //tool "axioms: none"
changed=$(diff "$work/claim" build/verdicts/tool/tool.verdict/tool.verdict.claim | grep '^[<>] .' || true)
[ -n "$changed" ]
if grep -v '^[<>] "Rattle-tool-contracts\.main-' <<< "$changed"; then exit 1; fi
sed -i 's/result ≡ result/result ≡ 3/; s/half::half_of_six()/{ let three = half::half_of_six(); three }/' tool/src/main.rt
git commit -qam "The first promise, and other code"

# A program at the root of its module, as docs/FIRST_PROGRAM.md has it.
mkdir "$work/midpoint"
cd "$work/midpoint"
cp "$tree/rattle/tests/outside/.bazelversion" .
echo '/bazel-*' > .gitignore
printf 'bazel_dep(name = "rattle")\nlocal_path_override(module_name = "rattle", path = "%s")\n' "$tree/rattle" > MODULE.bazel
printf '%s\n' 'load("@rattle//bazel:rules.bzl", "rattle_binary")' \
  'rattle_binary(name = "midpoint", deps = ["@rattle//library/std"])' > BUILD.bazel
mkdir src
tail -n +4 "$tree/rattle/tests/first_programs/midpoint/keeps.rt" > src/main.rt
git init -q
git config user.name "The verdict's test"
git config user.email test@example.invalid
bazelisk --output_base="$work/other" build --nobuild --@rattle//bazel:rattle=@rattle//:bootstrapped //:midpoint
bazelisk --output_base="$work/other" shutdown
git add -A
git commit -qm "A program"
gives //:midpoint "covered: at least what the program reaches of each crate."
grep -qF "A run that can't go on for lack of stack or memory ends with status 133 and no message" "$work/output"
grep -qF "axioms: none" "$work/output"
[ "$(build/verdicts/midpoint.verdict/midpoint)" = $'4\n150' ]
[ -z "$(git status --porcelain)" ]

# These aren't targets, and nothing is deleted for them, also not one folder higher.
mkdir build/x.verdict
for it in // //: //..:x //a/../b //a:.. "//:x y"; do
  if "$work/copy/rattle/verdict.sh" "$it" > "$work/output"; then exit 1; fi
  grep "^NO VERDICT: usage: " "$work/output"
done
rmdir build/x.verdict
cd "$work/own"

# The same with a release, which has a list of its files in place of a repository.
git -C "$work/copy" ls-tree -r HEAD > "$work/copy/rattle/build/files"
echo "rattled 0.0.1 for x86_64-linux, commit $ours" > "$work/copy/rattle/build/VERSION"
rm -rf "$work/copy/.git"
gives //tool "library, logic and rules: Rattled's, commit $ours"
diff "$work/claim" build/verdicts/tool/tool.verdict/tool.verdict.claim
echo "-- more" >> "$work/copy/rattle/logic/triples/src/Lib.antt"
package=tool refused "a copy has other files than the commit" ""
echo "passed"
