#!/bin/bash
# speed.sh OLD NEW: whether AnTT is as fast in one compiler's image as in the other's. Each checks the whole logic that
# contracts are stated with, twice in turn.
set -euo pipefail
top=$PWD
cd whole/rattle
source bootstrap/steps.sh
hash_logic > "$top/hashes"
libraries=()
while read -r folder library; do libraries+=(--logic "$library=$folder/src"); done < <(
  sed -En '/name = "(compiler|stated)_logic"/,/^\)/ s|.*"//(.*)": "(.*)",|\1 \2|p' bazel/BUILD.bazel | grep . |
    sed 's|^antt:std|antt/lib|; s|^antt:native|antt/lib/native|; s|^antt:reals|antt/lib/reals|; s|^antt:|antt/port/|' |
    sed 's|^logic/linux/table|build/call-table|'
)
echo "${#libraries[@]} words for the libraries, $(wc -l < "$top/hashes") lines"
TIMEFORMAT='%R s on the clock, %U s of user, %S s of system'
for it in "$1" "$2" "$2" "$1"; do
  rm -rf "$top/checked"
  mkdir "$top/checked"
  echo -n "$it ($(sha256sum < "$top/compilers/$it" | cut -c1-12)): "
  time "$top/compilers/$it" logic --output "$top/checked" --threads 4 --logic-hashes "$top/hashes" "${libraries[@]}" > "$top/said" 2>&1 || { tail -5 "$top/said"; exit 1; }
done
du -sh "$top/checked"
