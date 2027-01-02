#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Checks which folders `logic` goes on with: an empty one, or one that it has marked. The mark is a whole file of its own,
# and a link in its place never leads it to another file.
source "$(dirname "$0")/steps.sh"

begins=("$RATTLE" logic --crate-name app "${logic[@]}" --output)

# It marks the folder before it checks anything, which takes minutes. Nobody needs the rest.
# marks FOLDER LINK: waits until the mark is a file that isn't LINK's.
marks() {
  local process waits=0
  # This has to be the compiler itself, or that would go on.
  "${begins[@]}" "$1" 2> "$work/errors" &
  process=$!
  until [ -s "$1/begun" ] && [ ! -L "$1/begun" ] && [ ! "$1/begun" -ef "${2:-$work/none}" ]; do
    if ! kill -0 "$process" || [ $((waits += 1)) = 3000 ]; then
      echo "$1 got no mark of its own"
      cat "$work/errors"
      kill "$process" || true
      wait "$process" || true
      exit 1
    fi
    sleep 0.1
  done
  kill "$process" || true
  wait "$process" || true
}
marks "$work/new"
mark=$work/new/begun

# refused WHAT: it goes by the whole mark, and leaves what it refuses.
refused() {
  cp "$work/other/begun" "$work/before"
  fails "${begins[@]}" "$work/other" || { echo "$1: it goes on"; exit 1; }
  grep -qF "$work/other was made from other files, or isn't a checked logic; give another folder" "$work/errors" || { cat "$work/errors"; exit 1; }
  cmp "$work/other/begun" "$work/before"
  [ "$(ls "$work/other")" = begun ]
}
mkdir "$work/other"
printf '\0my notes\n' > "$work/other/begun"
refused 'notes after a zero byte'
printf '\0' > "$work/other/begun"
refused 'a zero byte'
head -c 20 "$mark" > "$work/other/begun"
refused 'a mark that was cut off'
{ head -c 20 "$mark" && printf '\0'; } > "$work/other/begun"
refused 'a part of a line'
{ cat "$mark" && echo 'my notes'; } > "$work/other/begun"
refused 'notes after a mark'

# A folder that can't be listed isn't empty.
echo 'my notes' > "$work/notes"
for files in 'begun libraries' libraries; do
  mkdir "$work/closed"
  for it in $files; do cp "$work/notes" "$work/closed/$it"; done
  chmod 300 "$work/closed"
  fails timeout 60 "${begins[@]}" "$work/closed" || { echo "it goes on in a folder that it can't list"; exit 1; }
  grep -qF "can't read $work/closed: " "$work/errors" || { cat "$work/errors"; exit 1; }
  chmod 700 "$work/closed"
  for it in $files; do
    cmp "$work/notes" "$work/closed/$it" || { echo "my notes in $it are gone from a folder that it can't list"; exit 1; }
  done
  [ "$(ls "$work/closed" | wc -l)" -eq "$(wc -w <<< "$files")" ] || { echo "it left a file in a folder that it can't list"; exit 1; }
  rm -r "$work/closed"
done

# What a link leads to stays, whether it is a symbolic one or another name of the same file.
for kind in symbolic hard; do
  cp "$mark" "$work/copy"
  rm "$work/other/begun"
  if [ $kind = symbolic ]; then ln -s "$work/copy" "$work/other/begun"; else ln "$work/copy" "$work/other/begun"; fi
  touch -d '2020-01-01' "$work/copy"
  # A folder isn't a list, so it stays too. Then the step can't end well.
  mkdir -p "$work/other/libraries"
  marks "$work/other" "$work/copy"
  cmp "$work/copy" "$mark"
  [ "$(stat -c %Y "$work/copy")" = "$(date -d '2020-01-01' +%s)" ]
  [ -d "$work/other/libraries" ]
  rmdir "$work/other/libraries"
  find "$work/other" -mindepth 1 ! -name begun -delete
done
echo passed
