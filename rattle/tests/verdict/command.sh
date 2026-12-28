#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Runs ../../verdict.sh in a clone of this repository, once as it is, and then with one fault each time that it has to
# refuse. It needs the network and an hour.

set -euo pipefail
here=$(dirname "$(realpath "$0")")
[ "$(uname -m)" != aarch64 ] || exec "$here/target.sh"
# shellcheck source=common.sh
source "$here/common.sh"

package=tests/prover/axioms/classical # a small program whose proof uses three axioms

# The program's own verdict, after which the executable is there and runs.
passes() {
  gives "//$package" "axioms: Postulates.digit Prim.Axiom.ac Prim.Axiom.lem"
  grep -qF "no undefined behavior, no input or output but what a panic prints, and what" "$work/output"
  grep -qF "target: x86_64-linux, as the compiler says" "$work/output"
  grep -qF '"RattleLanguage.Target.x86_64" = record {pointer_size = ' "build/verdicts/$package/classical.verdict/classical.verdict.claim"
  status=0
  "build/verdicts/$package/classical.verdict/classical" || status=$?
  [ $status = 10 ]
  if grep "^other programs: " "$work/output"; then exit 1; fi
}

# edited FILE EDIT COMMAND...: runs the command while the last commit has sed's edit of the file.
edited() {
  sed -i "$2" "$1"
  git commit -q -m "An edit" "$1" # it fails if nothing changed
  "${@:3}"
  git reset -q --hard HEAD~
}

passes
edited tests/prover/axioms/digits/src/lib.rt 's/^    10$/    9/' refused "a proof of it fails" \
  "Checking the theorem of //tests/prover/axioms/digits:digits failed"
passes
edited targets/x86_64-linux/verdict.txt '/^system:/d' refused "has to say once: system" ""

# It takes no option, also none that the compiler has for a test of its own.
if ./verdict.sh "//$package" --misplace new:main > "$work/output"; then exit 1; fi
grep -qF "NO VERDICT: usage" "$work/output"

# What isn't in the commit is refused, whatever git's settings say.
uncommitted="some changes aren't in a commit"
git config status.showUntrackedFiles no
echo "// more" >> "$package/src/main.rt"
refused "$uncommitted" "$package/src/main.rt"
git checkout -q "$package"
touch "$package/src/more.rt"
refused "$uncommitted" "$package/src/more.rt"
rm "$package/src/more.rt"
# Bazel would load this package, which git ignores.
mkdir -p build/scratch/src
echo 'fn main() {}' > build/scratch/src/main.rt
printf '%s\n' 'load("//bazel:rules.bzl", "rattle_binary")' 'rattle_binary(name = "scratch")' > build/scratch/BUILD.bazel
package=build/scratch refused "Bazel finds no such target" "build/scratch"

# Git writes other line ends than the commit has.
git config core.autocrlf true
refused "a copy has other files than the commit" ""
git config --unset core.autocrlf

# Another run for the same target ends while this one runs.
other=$PWD/build/verdicts/$package/classical.verdict
refused "another run for it ended meanwhile" "" "mkdir -p '$other' && echo VERDICT > '$other/classical.verdict.statement'"

# As with a full disk.
refused "it can't be written to" "" "chmod a-w '$PWD/build/verdicts/$package'"
chmod u+w "build/verdicts/$package"

# An ELF file names its processor at byte 18, and ARM64 is 183.
refused "its executable isn't one for x86_64-linux" "" "printf '\\267\\0' | dd conv=notrunc bs=1 seek=18 of=classical"

# What a compiler says that was built in a way no theorem covers. Here it is added to what this one said.
# shellcheck disable=SC2016 # the stand-in for Bazel expands it
refused "the compiler says that this is no verdict" "" \
  'for said in "${2#*=}"/execroot/_main/bazel-out/_tmp/actions/stderr-*; do echo "note: this is no verdict: planted" >> "$said"; done'
# Without its words, nobody knows whether it said that.
# shellcheck disable=SC2016
refused "what the compiler said can't be read" "" 'rm "${2#*=}"/execroot/_main/bazel-out/_tmp/actions/stderr-*'
# shellcheck disable=SC2016
refused "Bazel doesn't say that the step for the verdict ran" "" \
  'sed -i "/\"type\":\"RattleVerdict\"/d" "$(dirname "${2#*=}")/events"'

unaccepted="the kernels don't accept"
refused "$unaccepted" "no definition \`Rattle-classical-crate-code.own\` is installed" 'rm -r classical.theorem.cache/*'
refused "a folder that the proof rests on can't be read" "digits.theorem.cache" 'rm -r ../digits/digits.theorem.cache'
refused "$unaccepted" "Program.oantt\" is damaged" 'printf x | dd conv=notrunc bs=1 seek=5000 of=classical.verdict.cache/Program.oantt'

# What AnTT accepts in another attempt lies in such a folder. None of 470 verdicts needed one, so this plants it.
refused "a step has files that the kernels don't read" "classical.verdict.cache/run-0" \
  'mkdir classical.verdict.cache/run-0 && cp classical.verdict.cache/Program.oantt classical.verdict.cache/run-0'

# The folder of checked files that an earlier statement of the axiom gave. Each file is whole, so only a kernel sees it.
stale() {
  "$work/bin/bazelisk" --ignore_all_rc_files --output_base="$work/other" build --lockfile_mode=error \
    --@rules_rust//rust/toolchain/channel=nightly --incompatible_strict_action_env --//bazel:rattle=//:bootstrapped \
    --experimental_convenience_symlinks=ignore //tests/prover/axioms:logic
  cp -rL "$work"/other/execroot/_main/bazel-out/*/bin/tests/prover/axioms/logic "$work/stale"
  "$work/bin/bazelisk" --ignore_all_rc_files --output_base="$work/other" shutdown
}
edited tests/prover/axioms/postulates/src/Lib.antt 's/< 10/< 12/' stale
refused "$unaccepted" "the kernel refuses this (TypeMismatch)" "rm -r ../logic && cp -r '$work/stale' ../logic"

list=classical.verdict.axioms
refused "$unaccepted" "does not name them: \"Postulates.digit\"" "sed -i '/^axiom Postulates.digit/,/^\$/d' $list"
refused "the proof rests on axioms that aren't listed: Prim.Axiom.lem" "" "sed -i '/^axiom Prim.Axiom.lem/,/^\$/d' $list"
refused "$unaccepted" "\"Listed.1\": 1:1: TypeMismatch" "sed -i '/\"Postulates.digit\"/s/10/11/' $list"
refused "its list of axioms can't be read" "" "sed -i 's/\"Postulates.digit\"/\"Postulates.other\"/' $list"

# The folder for this package's verdicts is on another disk. A copy to there could be cut, so the last step has to be a
# rename.
other=$(mktemp -d -p /dev/shm)
trap 'rm -rf "${other:?}"; chmod -R u+w "$work"; rm -rf "${work:?}"' EXIT
rm -r "build/verdicts/$package"
ln -s "$other" "build/verdicts/$package"
cat > "$work/bin/mv" << 'END'
#!/bin/bash
[ "$(stat -c %d -- "${@: -2:1}")" = "$(stat -L -c %d -- "$(dirname -- "${@: -1}")")" ] || { echo "it is copied"; exit 1; }
exec /bin/mv "$@"
END
chmod +x "$work/bin/mv"
# In the same run, another program that wrote a part of the source has a verdict's step of its own, with other words.
# shellcheck disable=SC2016 # the stand-in for Bazel expands it
FAULT='events=$(dirname "${2#*=}")/events
echo "note: this is no verdict: planted" > "$events.said"
echo "{\"id\":{\"actionCompleted\":{\"primaryOutput\":\"writer.verdict\"}},\"action\":{\"stderr\":{\"uri\":\"file://$events.said\"},\"type\":\"RattleVerdict\"}}" >> "$events"' passes
if grep planted "$work/output"; then exit 1; fi
rm "$work/bin/mv" "build/verdicts/$package"

gives //tests/prover/axioms/digits "executable: none"
grep -qF "Only rely on them from a program with its own verdict." "$work/output"
grep -qF "digits_verdict.verdict.left_out. It lists no constants." "$work/output"
# A piece of its largest module has the theorem.
gives //examples/exprc/cli "axioms: none"
gives //library/std/tests/system/commands "other programs: it may start some, unless"
gives //tests/programs/assuming "nothing is proved of the executable"
grep -qF "promised of each run of its intermediate code (MIR), if the foreign code does what its contracts say: no undefined" \
  "$work/output"
grep -qF ": no undefined behavior, no input or output, no panic, an end if each thread gets its turns, every write is eventually \
seen and the calls do what its contract assumes, and what \`main\`'s contract says" "$work/output"
grep -qF "axioms: numbers::quotient " "$work/output"
echo "passed"
