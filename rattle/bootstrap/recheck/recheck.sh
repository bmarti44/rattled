#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: PROCESS_MEMORY lets it use swap, and it shows what the kernels say.

# recheck.sh PROGRAM OUTPUT CACHE...: makes an executable that meets claims/PROGRAM.antt, with only antt.
#
# Each CACHE is a folder of checked files, which some compiler left as it proved the program. List them
# after those that they use, and the verdict's last. Neither they nor that compiler are trusted.
#
# That compiler must not have been able to change this tree, or antt.
#
# With MIR and LISTING set, to the whole paths of a file of the program's MIR and of compiler/cli/listing's
# executable, it also checks that the proof is of that MIR. With OUTPUT set to -, it only checks.
#
# AnTT stops at nine tenths of the machine's memory, not counting swap. PROCESS_MEMORY sets another limit, such as 60GiB.

set -euo pipefail
shopt -s inherit_errexit

here=$(dirname "$(realpath "$0")") root=$(realpath "$here/../..")
tree=$root
program=$1 output=$(realpath -- "$2") caches=()
for cache in "${@:3}"; do caches+=("$(realpath "$cache")"); done
verdict=${caches[-1]}
[ "$2" = - ] || rm -f "$output"
source "$here/session.sh"
prepare
"$root/bootstrap/mounts/generate.sh"
session "${WORK:=$(mktemp -d)}"

echo "the claim, from source" >&2
claim_from_source "$program"

echo "the MIR, as modules" >&2
read_theorem
mounts "$root/bootstrap/proof" "$root/logic/generated" | project Build src > antt-project.json
printf 'pub mod %s\n' Terms Loaded Crates Indices Whole Statics Result All > src/Lib.antt
cp "$here"/Result.antt src
mir_as_modules
as_source
echo 'use Build.Result' > src/All.antt

echo "the backend's proof, and the MIR" >&2
check build.cache src/All.antt

echo "the program's proof" >&2
target='("RattleSpecs.ThisTarget.targeting" "RattleLanguage.Target.x86_64")'
prove_claim
[ "$2" != - ] || exit 0

echo "the executable" >&2
assemble
echo "$output meets $here/claims/$program.antt"
