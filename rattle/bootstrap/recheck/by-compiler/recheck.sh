#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# recheck.sh [--ordered] TARGET PROGRAM OUTPUT CACHE...: makes an executable for this target that meets ../claims/PROGRAM.antt.
#
# COMPILER is the folder that compiler.sh left for the same target. The other variables are as for ../recheck.sh, and MIR
# has to be set, since the compiler reads that file. SAME_AS names the executable that `rattle` made with the verdict. If that
# differs in one byte from the one made here, there is no OUTPUT. With OUTPUT set to -, it only checks the proof.
# WORK, if set, has to name a new folder or an empty one.
#
# This trusts more than ../recheck.sh: the compiler is proved, but here it runs, on this machine, where the kernels have only
# computed the small backend. So its one run is trusted to go as the models of x86-64 and Linux say. The comparison is a
# second witness for that run, and no proof.

set -euo pipefail
shopt -s inherit_errexit

here=$(realpath "$(dirname "$(realpath "$0")")/..") root=$(realpath "$here/../..")
loads=plain
if [ "$1" = --ordered ]; then
  loads=ordered
  shift
fi
target_name=$1 system=${1#*-} program=$2 output=$(realpath -- "$3") caches=()
for cache in "${@:4}"; do caches+=("$(realpath "$cache")"); done
verdict=${caches[-1]}
[ "$3" = - ] || rm -f "$output"
: "${MIR:?}"
[ "$3" = - ] || same_as=$(realpath -- "${SAME_AS:?names the executable that rattle made with the verdict}")
compiler=$(realpath "${COMPILER:?names the folder that compiler.sh left}")
source "$here/session.sh"
prepare
work=${WORK:-$(mktemp -d)}

"$here/for-target.sh" "$target_name" "$system" "$work/laid" "$loads"
tree=$work/laid/rattle

session "$work/program"
echo "the claim, from source" >&2
claim_from_source "$program"

echo "the MIR, as modules" >&2
read_theorem
mkdir compiler
"$tree/bootstrap/recheck/claim.sh" verified compiler
{
  mounts "$tree/logic/generated" "$tree/targets/os/$system/process" "$tree/targets/os/$system/threads"
  # The compiler's crates, as its claim has them.
  grep -oE '"Rattle\.[^"]*": "/[^"]*"' compiler/Claim/antt-project.json | sed 's/$/,/'
} | project Build src > antt-project.json
printf 'pub mod %s\n' Terms Loaded Crates Main Execution Result All > src/Lib.antt
# Use the theorem for this order directly. A different order in Compiles will fail to type check.
cp "$here/by-compiler/$target_name.$loads.antt" src/Execution.antt
cp "$here/by-compiler/$target_name.antt" src/Result.antt
mir_as_modules
main_module
echo 'use Build.Result' > src/All.antt
check build.cache src/All.antt
# The program's caches have some of the crates that the compiler's claim cites, with more in their types than ../types has. The
# kernels take one file for each module, so Result.antt is checked with those of the caches.
mkdir compiler.cache
mv build.cache/{Rattle-*,Build.Result}.oantt compiler.cache
for file in compiler.cache/Rattle-*.oantt; do
  for cache in "${caches[@]}"; do [ ! -e "$cache/${file##*/}" ] || { rm "$file"; break; }; done
done
caches+=("$PWD/compiler.cache")

echo "the program's proof" >&2
target='("RattleSpecs.ThisTarget.targeting" "RattleTarget.Target.the_target")'
prove_claim
compiles_of compiles build.cache "${caches[@]}"
diff "$compiler/verified.compiles" compiles >&2 ||
  { echo "error: the compiler was proved for another meaning of its claim, so it has to be rechecked first" >&2; exit 1; }
[ "$3" != - ] || exit 0

# The claim is about status 0 of the step `compile`, whose words are fixed here.
echo "the executable" >&2
(cd "$compiler" && sha256sum --check --strict --quiet verified.sha256)
rm -f made
words=(compile --unproved)
# The file's signature has a name. Bazel has `rattle` write NAME.verdict, and that name stays in it.
[ "$system" != macos ] || words+=(--name "$program.verdict")
env -i "$compiler/verified" "${words[@]}" < cut.mir > made ||
  { echo "error: the compiler refused the program" >&2; exit 1; }
[ -s made ] || { echo "error: the compiler wrote nothing" >&2; exit 1; }
cmp made "$same_as" >&2 || { echo "error: rattle made another executable of this program" >&2; exit 1; }
chmod +x made
mv made "$output"
sha256sum "$output"
echo "what $here/by-compiler/$target_name.antt with $loads loads says of $here/claims/$program.antt holds of $output"
