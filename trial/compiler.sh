#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# compiler.sh TREE PATCH...: builds stage 3 from the parent with these patches, in a new private copy of the whole
# repository. It takes the seed, the image and the generated sources of the ordinary stage 3. Those hold the hash of the
# sources that a compiler puts in each file it writes. So here all compilers have the same one, and equal work gives equal
# bytes. Only a comparison may do that.
set -euo pipefail
export LC_ALL=C
unset RUN_UNDER JOBS
from=$PWD
tree=$1
mkdir "$tree"
git archive HEAD^ | tar -xf - -C "$tree"
cd "$tree"
for patch in "${@:2}"; do git apply --whitespace=error-all "$from/trial/$patch"; done
[[ ! -e rattle/build && ! -e trial ]]
cd rattle
mkdir -p build/stage3
cp "$from/rattle/build/last" build/last
cp -R "$from/rattle/build/compiler" build/compiler
# shellcheck source=/dev/null # the copy has it
source bootstrap/steps.sh
: "${image:?steps.sh gives its place}"
install -D "$from/rattle/$image" "$image"
optimize build/last build/stage3 --only 'base heap proof_terms statements types' -O3 --profile compiler/cli/rattle/profile.txt
link build/last build/stage3 rattle --image "$image"

# The image fits only compilers that import what the ordinary one does.
step build/last build/stage3 rattle imports build/stage3/*.object
cmp build/stage3/rattle.imports "$from/rattle/build/stage2/rattle.imports"
for crate in $(crates compiler/cli/rattle); do
  echo "$(name "$crate")" "$(for below in $(dependencies "$crate"); do name "$below"; done | xargs)"
done > build/crates
build/stage3/rattle --version > build/version
readelf --notes build/stage3/rattle | awk '/Build ID:/ { print $3 }' > build/id
