#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Throwaway. same-bytes.sh SOURCE OLD NEW: has two compilers build the same source, SOURCE/rattle, and compares.
set -euo pipefail
old=$(realpath "$2") new=$(realpath "$3")
cd "$1/rattle"
mkdir -p build/kept build/old build/new build/old-dev build/new-dev
last=$(gh release view toolchain --repo "$GITHUB_REPOSITORY" --json assets \
  --jq '.assets | sort_by(.createdAt)[].name | select(endswith(".kept.tar.zst"))' | tail -n 1)
gh release download toolchain --repo "$GITHUB_REPOSITORY" --dir build/published --pattern "$last"
tar -C build/kept --zstd -xf "build/published/$last"
source bootstrap/steps.sh
export ANTT_CACHE_DIR=$PWD/build/antt-cache
install -D build/kept/antt build/cargo/release/antt
install -D build/kept/image "$image"
generate_sources
bootstrap/mounts/generate.sh
for which in old new; do
  compiler=${!which}
  echo "== $which"
  compile "$compiler" "build/$which" compiler/cli/bootstrap
  link "$compiler" "build/$which" bootstrap
  optimize "$compiler" "build/$which-dev"
  link "$compiler" "build/$which-dev" rattle --image "$image"
done
sha256sum "$old" "$new" build/{old,new}/bootstrap build/{old,new}-dev/rattle
cmp build/{old,new}/bootstrap
cmp build/{old,new}-dev/rattle
echo "Both compilers build the same two programs."
