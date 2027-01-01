#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Only for a trial. It says what each step does with a library RattleTarget that the build has declared, but that isn't the
# one that the compiler should have been built with: first with one comment more, then with another size of a page.
source "$(dirname "$0")/steps.sh"
hash_library=$(dirname "$0")/../../bazel/hash_library.sh

one() {
  local status=0
  "$RATTLE" "$1" --crate-name app --library-crates app --threads 4 --output "$own/$1" "${logic[@]}" --logic-hashes "$own/hashes" \
    --untracked "${@:2}" 2> "$own/errors" || status=$?
  echo "$text: $1 exits with $status: $(head -c 300 "$own/errors" | tr '\n' ' ')"
}

for text in comment page; do
  own=$work/$text
  for folder in contracts.cache theorem.cache typing.cache verdict.cache; do
    mkdir -p "$own/$folder"
    cp -RL "$CHECKED_LOGIC/." "$own/$folder"
    chmod -R u+w "$own/$folder"
  done
  echo 'fn main() -> u8 ensures { result ≡ 7 } { 7 }' > "$own/main.rt"
  logic=("${libraries[@]}")
  for i in "${!logic[@]}"; do
    [[ ${logic[i]} == RattleTarget=* ]] || continue
    cp -rL "${logic[i]#*=}" "$own/target"
    chmod -R u+w "$own/target"
    logic[i]=RattleTarget=$own/target
  done
  file=$own/target/Target.antt
  cp "$file" "$own/before"
  case $text in
    comment) echo '-- edited' >> "$file" ;;
    page) sed -i -E 's/^aarch64_linux = x86_64$/aarch64_linux = record x86_64 { page_size = 16384 }/
      s/^(aarch64_macos = record x86_64 \{ page_size = )16384 /\14096 /' "$file" ;;
  esac
  diff "$own/before" "$file" || true
  while read -r name hash paths; do
    if [ "$name" = RattleTarget ]; then bash "$hash_library" "$name" "$own/target" $paths; else echo "$name $hash $paths"; fi
  done < "$LOGIC_HASHES" > "$own/hashes"
  diff <(cut -c 1-40 "$LOGIC_HASHES") <(cut -c 1-40 "$own/hashes") || true
  one contracts "$own/main.rt"
  one theorem --contracts "$own/contracts" "$own/main.rt"
  one typing "$own/theorem"
  one verdict "$own/typing"
done
