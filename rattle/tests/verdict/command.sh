#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Runs ../../verdict.sh in a clone of this repository, once as it is, and then with one fault each time that it has to
# refuse. It needs the network and an hour.

set -euo pipefail
tree=$(realpath "$(dirname "$(realpath "$0")")/../../..")
work=$(realpath "$(mktemp -d "${TEST_TMPDIR:-${TMPDIR:-/tmp}}/verdict.XXXXXX")")
trap 'chmod -R u+w "$work"; rm -rf "$work"' EXIT
export HOME=${HOME:-$work} TMPDIR=$work

package=tests/prover/axioms/classical # a small program whose proof uses three axioms

mkdir "$work/bin"
git clone -q "$tree" "$work/copy"
mkdir "$work/copy/rattle/build"
cp -L "$tree/rattle/build/rattle" "$work/copy/rattle/build"
cd "$work/copy/rattle"
git config user.name "The verdict's test"
git config user.email test@example.invalid

# This stands in front of Bazel. It adds a cache, so that only the first run takes long, and after the build it does
# what FAULT says, in the folder of the program's outputs.
cat > "$work/bin/bazelisk" << END
#!/bin/bash
set -euo pipefail
[[ " \$* " != *" build "* ]] || set -- "\$@" --disk_cache="$work/cache"
"$(command -v bazelisk)" "\$@"
if [ -n "\${FAULT:-}" ] && [[ " \$* " == *" build "* ]]; then
  cd "\${2#*=}"/execroot/_main/bazel-out/*/bin/$package
  chmod -R u+w ..
  eval "\$FAULT"
fi
END
chmod +x "$work/bin/bazelisk"
export PATH=$work/bin:$PATH

# gives TARGET WORDS: there is a verdict, whose statement has these words.
gives() {
  echo "== a verdict for $1"
  ./verdict.sh "$1" > "$work/output" 2> "$work/errors" || { cat "$work/errors" "$work/output"; exit 1; }
  cat "$work/output"
  head -n 1 "$work/output" | grep -qF "VERDICT for $1" && grep -qF -- "$2" "$work/output"
}

# The program's own verdict, after which the executable is there and runs.
passes() {
  gives "//$package" "axioms: Postulates.digit Prim.Axiom.ac Prim.Axiom.lem"
  status=0
  "build/verdicts/$package/classical.verdict/classical" || status=$?
  [ $status = 10 ]
}

# refused WHY WORDS [FAULT]: there is no verdict, for this reason, after an error with these words. Nothing is left of
# the last one.
refused() {
  local name=${package##*/}
  echo "== no verdict: $1 ($2)"
  if FAULT=${3:-} ./verdict.sh "//$package" > "$work/output" 2> "$work/errors"; then
    echo "expected a refusal"
    cat "$work/output"
    exit 1
  fi
  tail -n 5 "$work/errors" | cut -c 1-1000
  cat "$work/output"
  tail -n 1 "$work/output" | grep "^NO VERDICT for //$package:$name: " | grep -qF -- "$1"
  if grep '^VERDICT' "$work/output"; then exit 1; fi
  [ -z "$2" ] || grep -qF -- "$2" "$work/errors"
  [ ! -e "build/verdicts/$package/$name.verdict" ]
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
refused "git archive gives other files" ""
git config --unset core.autocrlf

# Another run for the same target ends while this one runs.
other=$PWD/build/verdicts/$package/classical.verdict
refused "another run for it ended meanwhile" "" "mkdir -p '$other' && echo VERDICT > '$other/classical.verdict.statement'"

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
passes

gives //tests/prover/axioms/digits "executable: none"
grep -qF "Only rely on them from a program with its own verdict." "$work/output"
# A piece of its largest module has the theorem.
gives //examples/exprc/cli "axioms: none"
gives //tests/programs/assuming "nothing is proved of the executable"
grep -qF "axioms: numbers::quotient " "$work/output"
echo "passed"
