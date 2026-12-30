#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# compiler.sh [--ordered] TARGET FOLDER CACHE...: makes the compiler that writes for this target, with only antt, from the caches of its
# proof.
#
# The compiler runs on x86-64 Linux. FOLDER gets `verified`, its SHA-256, and what its claim says of an output, by hashes, for
# recheck.sh here to compare. MIR, LISTING, RUN_UNDER, KERNEL and the limits are as for ../recheck.sh. MIR has to be set.
# WORK, if set, has to name a new folder or an empty one.
#
# Its claim is about TARGET, and the small backend's proof about x86-64, so each has a session, with the library
# `RattleTarget` of its own. ../Joint.antt is what one shows and the other takes. It has to mean the same in both.

set -euo pipefail
shopt -s inherit_errexit

here=$(realpath "$(dirname "$(realpath "$0")")/..") root=$(realpath "$here/../..")
loads=plain
if [ "$1" = --ordered ]; then
  loads=ordered
  shift
fi
target_name=$1 program=verified caches=()
mkdir -p "$2"
made=$(realpath "$2")
output=$made/verified
for cache in "${@:3}"; do caches+=("$(realpath "$cache")"); done
verdict=${caches[-1]}
rm -f "$made"/verified{,.sha256,.compiles}
: "${MIR:?}"
source "$here/session.sh"
prepare
work=${WORK:-$(mktemp -d)}

"$here/for-target.sh" "$target_name" linux "$work/laid" "$loads"
tree=$work/laid/rattle

echo "the compiler's claim, from source" >&2
session "$work/proof"
claim_from_source verified

echo "the compiler's MIR, as modules" >&2
read_theorem
mounts "$tree/logic/generated" "$tree/logic/linux/calls" | project Build src > antt-project.json
printf 'pub mod %s\n' Terms Loaded Crates Main Joint Result All > src/Lib.antt
cp "$here/Joint.antt" src
cp "$here/by-compiler/Proved.antt" src/Result.antt
mir_as_modules
main_module
echo 'use Build.Result' > src/All.antt
check build.cache src/All.antt

echo "the compiler's proof" >&2
target='("RattleSpecs.ThisTarget.targeting" "RattleLanguage.Target.x86_64")'
prove_claim
joint=('("RattleLinuxInputs.Inputs.Inputs" → "RattleGuarantees.Guarantee.Claim" {0, 0}) → Type 0' '"Build.Joint.IsProved"')
hashes_of joint "${joint[@]}" joint.hashes build.cache

echo "the small backend's proof, for every claim" >&2
tree=$root
"$root/bootstrap/mounts/generate.sh"
session "$work/backend"
cp ../proof/{crates,statics} .
cp ../proof/src/{Terms,Loaded,Crates,Indices,Main,Joint,Mir*}.antt src
mounts "$root/bootstrap/proof" "$root/logic/generated" | project Build src > antt-project.json
{
  printf 'pub mod %s\n' Terms Loaded Crates Indices Main Joint Whole Statics ForEachClaim All
  grep '^pub mod Mir' ../proof/src/Lib.antt
} > src/Lib.antt
cp "$here/ForEachClaim.antt" src
as_source
echo 'use Build.ForEachClaim' > src/All.antt
check build.cache src/All.antt
{
  echo '"Final.is_proved" : "Prim.Unit" {0}'
  echo '"Final.is_proved" = let it : "Build.ForEachClaim.Wanted" = "Build.ForEachClaim.result" in record {}'
} > final.core.antt
core --show Final.is_proved build.cache final.core.antt > final.listing
rests_on_nothing 1
hashes_of joint "${joint[@]}" joint.hashes build.cache
cmp ../proof/joint.hashes joint.hashes >&2 || { echo "error: the two sessions mean different things by IsProved" >&2; exit 1; }

echo "the compiler" >&2
assemble

echo "what its claim says of an output" >&2
cd "$work/proof"
compiles_of "$made/verified.compiles" claim.cache
(cd "$made" && sha256sum verified > verified.sha256)
cat "$made/verified.sha256"
echo "$output meets $here/claims/verified.antt, as a compiler for $target_name with $loads loads"
