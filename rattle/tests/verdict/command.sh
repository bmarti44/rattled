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
