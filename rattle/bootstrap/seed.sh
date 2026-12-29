#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# seed.sh FILE: gets the compiler that the file `seed` beside this pins, from the prerelease `toolchain` or $SEED_URL. What
# counts is its SHA-256, wherever it comes from. If it can't be had, this fails, and nothing else takes its place.

set -euo pipefail

refuse() {
  rm -f "$1".new*
  echo "error: $2. Without --seed, ./bootstrap.sh starts from nothing and needs no seed." >&2
  exit 1
}

pinned=$(grep -v '^#' "$(dirname "$0")/seed" || true)
read -r sum commit run <<< "$pinned"
[[ $sum =~ ^[0-9a-f]{64}$ ]] || refuse "$1" "bootstrap/seed pins no seed"
from=${SEED_URL:-https://github.com/bmarti44/rattled/releases/download/toolchain/seed-${sum:0:16}.zst}

mkdir -p "$(dirname "$1")"
curl --fail --silent --show-error --location --retry 3 --output "$1.new.zst" "$from" || refuse "$1" "can't download $from"
zstd -qdf "$1.new.zst" -o "$1.new" || refuse "$1" "$from isn't a file that zstd can unpack"
[ "$(sha256sum < "$1.new")" = "$sum  -" ] || refuse "$1" "the seed from $from hasn't the SHA-256 that bootstrap/seed pins"
rm "$1.new.zst"
chmod +x "$1.new"
mv "$1.new" "$1"
echo "The seed was made from commit $commit, by https://github.com/bmarti44/rattled/actions/runs/$run."
