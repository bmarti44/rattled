#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# compiler.sh TREE COMMIT PATCH...: builds stage 3 from a commit and some patches in a new private copy of the whole repository,
# as tools/ci/get-compiler does for a trial, but for stage 2. It takes the published compiler, the image and the small AnTT
# that job.sh got.
set -euo pipefail
export LC_ALL=C
unset RUN_UNDER JOBS
from=$PWD
tree=$1 commit=$2
mkdir "$tree"
git archive "$commit" | tar -xf - -C "$tree"
cd "$tree"
for patch in "${@:3}"; do git apply --whitespace=error-all "$from/trial/$patch.patch"; done
[[ ! -e rattle/build && ! -e trial ]]
cd rattle
mkdir -p build/stage3
cp "$from/rattle/build/last" build/last
# shellcheck source=/dev/null # the copy has it
source bootstrap/steps.sh
: "${image:?steps.sh gives its place}"
install -D "$from/rattle/build/kept/image" "$image"
install -D "$from/rattle/build/kept/antt" build/cargo/release/antt
export ANTT_CACHE_DIR=$PWD/build/antt-cache
generate_sources
optimize build/last build/stage3
link build/last build/stage3 rattle --image "$image"

# The image fits only compilers that import what the ordinary one does.
step build/last build/stage3 rattle imports build/stage3/*.object
cmp build/stage3/rattle.imports "$from/rattle/build/kept/rattle.imports"
build/stage3/rattle --version
