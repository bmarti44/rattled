#!/usr/bin/env bash
# archives.sh FOLDER: gives the second machine's command its programs with a fault each. It has to refuse them, for the right reason, before
# it tests anything. FOLDER has 2-of-3.tar.zst of this run.
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
folder=$1 file=$1/2-of-3.tar.zst
sha256=$(sha256sum "$file" | cut -c1-64)
refused() { # WHY SHA256 [FOLDER]
  local said
  rm -rf ~/.cache/antt-devloop
  if said=$(HANDED_SHA256=$2 antt/devloop.sh --job=tests-2/3 --handed="${3:-$folder}" 2>&1); then echo "MISSED: $1"; exit 1; fi
  grep -F "handed.py: " <<< "$said"
  grep -qF "$1" <<< "$said" || { echo "MISSED: it says something else than '$1'"; tail -n 20 <<< "$said"; exit 1; }
  if grep -q "Running " <<< "$said"; then echo "It tested something"; exit 1; fi
}
refused "and the builder told ''" ""
refused "and the builder told '" "$(printf %064d 0)"
echo >> antt/README.md
refused "aren't as in the commit" "$sha256"
git checkout --quiet antt/README.md

# A program that the builder named and that isn't in the file. The file has its true SHA-256.
spoiled=$folder/spoiled
mkdir "$spoiled"
zstd -dq --long=27 "$file" -o "$spoiled/all.tar"
root=$(tar -xOf "$spoiled/all.tar" handed.json | jq -r .root)
lost=$(tar -xOf "$spoiled/all.tar" handed.json | jq -r '.programs[0]')
echo "Without $lost"
tar --delete -f "$spoiled/all.tar" "${lost#"$root"/}"
zstd -q -T0 -1 --long=27 --rm "$spoiled/all.tar" -o "$spoiled/2-of-3.tar.zst"
refused "$lost is no program in" "$(sha256sum "$spoiled/2-of-3.tar.zst" | cut -c1-64)" "$spoiled"

git checkout --quiet --detach HEAD^
refused "these programs are of" "$sha256"
mkdir "$folder/empty"
refused "no programs were handed over" "$sha256" "$folder/empty"
echo "Each was refused"
