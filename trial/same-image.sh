#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Throwaway. same-image.sh SOURCE OUTPUT: builds x86-64's image from SOURCE, for the two files of the newest published one.
set -euo pipefail
out=$(realpath -m "$2")
cd "$1/rattle"
mkdir -p build/{kept,published,stage2}
last=$(gh release view toolchain --repo "$GITHUB_REPOSITORY" --json assets \
  --jq '.assets | sort_by(.createdAt)[].name | select(endswith(".kept.tar.zst"))' | tail -n 1)
gh release download toolchain --repo "$GITHUB_REPOSITORY" --dir build/published --pattern "$last"
tar -C build/kept --zstd -xf "build/published/$last"
cp build/kept/{antt.shims,rattle.imports} build/stage2
source bootstrap/steps.sh
(cd ../antt && rustup toolchain install && rustup target add "$musl")
lay_out_image
(cd ../antt && cargo fetch --manifest-path "$OLDPWD/$workspace/Cargo.toml" --target "$musl")
build_image 2>&1 | tail -3
cp "$image" "$out"
sha256sum "$out" build/kept/image
