#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# compiler.sh TREE COMMIT BASE [PATCH...]: builds stage 3 from a commit in a new private copy of the whole repository, as
# tools/ci/get-compiler does for a trial, but for stage 2. It takes the published compiler, the image and the small AnTT that
# job.sh got. Unless BASE is `-`, it takes that copy's three generated crates. One of them has the hash of the compiler's sources,
# which each compiler puts in every file it writes. So all compilers here have the same one, and equal work gives equal
# bytes. Only a comparison may do that.
set -euo pipefail
export LC_ALL=C
unset RUN_UNDER JOBS
from=$PWD
tree=$1 commit=$2 base=$3
shift 3
mkdir "$tree"
git archive "$commit" | tar -xf - -C "$tree"
cd "$tree"
for patch in "$@"; do git apply --whitespace=error-all "$from/trial/$patch"; done
[[ ! -e rattle/build && ! -e trial ]]
cd rattle
mkdir -p build/stage3
cp "$from/rattle/build/last" build/last
# shellcheck source=/dev/null # the copy has it
source bootstrap/steps.sh
: "${image:?steps.sh gives its place}"
install -D "$from/rattle/build/kept/image" "$image"
if [[ $base != - ]]; then
  cp -R "$base/rattle/build/compiler" build/compiler
else
  install -D "$from/rattle/build/kept/antt" build/cargo/release/antt
  export ANTT_CACHE_DIR=$PWD/build/antt-cache
  generate_sources
fi
optimize build/last build/stage3
link build/last build/stage3 rattle --image "$image"

# The image fits only compilers that import what the ordinary one does.
step build/last build/stage3 rattle imports build/stage3/*.object
cmp build/stage3/rattle.imports "$from/rattle/build/kept/rattle.imports"
for crate in $(crates compiler/cli/rattle); do
  echo "$(name "$crate")" "$(for below in $(dependencies "$crate"); do name "$below"; done | xargs)"
done > build/crates
build/stage3/rattle --version > build/version
readelf --notes build/stage3/rattle | awk '/Build ID:/ { print $3 }' > build/id
