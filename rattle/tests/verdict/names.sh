#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# antt-core refuses two modules of one name with different items, among all the files that a verdict rests on. So this
# checks that no two crates have different files of one name. ../../verdict.sh would find that too, but much more slowly.

set -euo pipefail

# sums FOLDER...: each checked file's SHA-256 and its path in its folder. antt-core compares only items, so this leaves
# out each file that says it has none. Such a module passes on what one crate cites, so it differs between crates.
sums() {
  local folder file
  for folder in "$@"; do
    (cd "$folder" && find -L . -name '*.oantt' | while read -r file; do
      [ "$(grep -am 1 '^--@ items ' "$file")" = "--@ items 0" ] || sha256sum "$file"
    done)
  done
}

# different: of these sums, the paths that have more than one.
different() {
  sort -u | cut -c 67- | sort | uniq -d
}

# It has to find the one pair here that antt-core would refuse.
planted=$(mktemp -d "${TEST_TMPDIR:-/tmp}/names.XXXXXX")
mkdir "$planted"/{one,two}
for crate in one two; do
  printf -- '--@ items 1\n%s\n' $crate > "$planted/$crate/Different.oantt"
  printf -- '--@ items 1\n' > "$planted/$crate/Same.oantt"
  printf -- '--@ items 0\n%s\n--@ items 1\n' $crate > "$planted/$crate/Empty.oantt"
done
[ "$(sums "$planted"/{one,two} | different)" = ./Different.oantt ] || { echo "this test finds nothing"; exit 1; }

mapfile -t folders < <(find -L . -type d -name '*.theorem.cache' -prune | sort)

# The bytes of each crate's machine code have a module. It once had the same name in every crate.
assembled=0
for folder in "${folders[@]}"; do
  [ ! -e "$folder/no-module-files" ] || { echo "the step that made $folder was told to leave no module files"; exit 1; }
  [ -n "$(find -L "$folder" -type f -name '*.oantt' -print -quit)" ] || {
    echo "no checked modules in $folder"
    exit 1
  }
  found=$(find -L "$folder" -name Bytes.oantt -o -name '*-crate-assembly-bytes.oantt')
  [ -z "$found" ] || { echo "$found"; assembled=$((assembled + 1)); }
done
echo "${#folders[@]} crates, of which $assembled have a module of bytes"
[ $assembled -ge 2 ] || { echo "this needs two crates with machine code"; exit 1; }

compared=$(sums "${folders[@]}")
[ -n "$compared" ] || { echo "no file has items"; exit 1; }
echo "$(wc -l <<< "$compared") files with items"
found=$(different <<< "$compared")
[ -n "$found" ] || exit 0
echo "crates have different files of one name:"
while read -r file; do
  for folder in "${folders[@]}"; do
    [ ! -e "$folder/$file" ] || echo "$folder/$file"
  done
done <<< "$found"
exit 1
