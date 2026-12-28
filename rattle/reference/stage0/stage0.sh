#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: a step loads only the newest crate's indexes, and does more at once. The MIR of a crate
# begins as soon as it has its names. Without a list it skips nothing.

# stage0.sh --unproved CRATES OUTPUT: compiles crates to an executable, with nothing but antt.
#
# Each line of the file CRATES has a crate's name, its root file and the earlier crates that it uses.
# The first is core, and the last has main. antt reads no files, and frees no memory while it
# evaluates. So each step is a process, which prints a module for later ones.
# A run goes on from where the last one with the same WORK stopped.

set -euo pipefail
shopt -s inherit_errexit

if [ "${1:-}" != --unproved ]; then
  echo "error: no contract is proved of the MIR, so the first argument has to be --unproved" >&2
  exit 2
fi
shift

here=$(dirname "$(realpath "$0")") manifest=$(realpath "$1") output=$(realpath "$2")
rm -f "$output"
SKIPPED=$(realpath -m "${SKIPPED:-/dev/null}") UNCOMPILED=$(realpath -m "${UNCOMPILED:-/dev/null}")
for list in "$SKIPPED" "$UNCOMPILED"; do
  [ -f "$list" ] || [ "$list" = /dev/null ] || { echo "error: there is no file $list" >&2; exit 2; }
done
"$here/../mounts/generate.sh" --check
"$here/../../bootstrap/mounts/generate.sh"
mkdir -p "${WORK:=$(mktemp -d)}/src" && cd "$WORK"

sed "s|: \"\\([.m]\\)|: \"$here/../\\1|; s|\"RattleReference\"|\"Build\"|
  s|\"mounts\": {|& \"RattleReference\": \"$here/..\", \"RattleStage0\": \"$here\",\
 \"RattleMini\": \"$here/../../bootstrap/backend\", \"RattleMiniProof\": \"$here/../../bootstrap/proof\",\
 $(for it in link linux object; do printf '"Rattle.%s": "%s",' $it "$here/../../build/mounts/$it"; done)|" "$here/../antt-project.json" > antt-project.json
touch src/Lib.antt
export imports=$here/imports
source "$here/../../bootstrap/modules.sh"

# The backend's proof comes first, so that a broken one doesn't wait for the front end.
"$ANTT" check --step-limit 400000000000 --memory-limit 256GiB "$here/../../bootstrap/proof/src/Theorem.antt" > proof.log 2>&1 ||
  { cat proof.log >&2; exit 1; }

# Writes "104 ∷ 105 ∷" as 'text "hi" ++', which antt checks and loads several times faster.
with_strings() {
  awk 'function flush() { if (run != "") printf "text \"%s\" ++ ", run; run = "" }
    BEGIN {
      RS = " "
      for (code = 32; code < 127; code++) spelled[code] = sprintf("%c", code)
      spelled[10] = "\\n"; spelled[34] = "\\\""; spelled[92] = "\\\\"
    }
    held != "" && $0 == "∷" { run = run spelled[held]; held = ""; last = $0; next }
    held != "" { flush(); printf "%s ", held; held = "" }
    {
      word = $0
      starts = sub(/^\(+/, "", word)
      if (word in spelled && (starts || last == "∷" || last == "=")) {
        if (starts) { flush(); printf "%s", substr($0, 1, length($0) - length(word)) }
        held = word
      } else { flush(); printf "%s ", $0 }
      last = $0
    }'
}

# step NAME TYPE [MODULE...]: evaluates a term once, for later steps to use.
step() {
  evaluate "$@"
  [ -e "src/$1.antt" ] || sed 's/ {s = [^{}]*}//g' "$1" |
    if [[ $2 =~ ^(Parsed|Part|Named)$ ]]; then with_strings; else cat; fi | define "$1" "$2"
}

bytes() { echo "joined [ $(od -An -v -tu1 -w64 | sed -E 's/ +/, /g; s/^,(.*)/[\1 ],/') ]"; }

texts() { for word; do printf 'text "%s" ∷ ' "$word"; done; echo '[]'; }

# pieces NAME ROOT: lists a crate's files, each with its module's path. A huge line is cut between constants.
pieces() {
  local root file count=0
  root=$(cd "$(dirname "$manifest")" && realpath -e --no-symlinks "$2")
  find "${root%/*}" -name '*.rt' -printf '%P\n' | sort | while read -r file; do
    [ "$file" = "${root##*/}" ] && module= || module=${file%.rt}
    awk -v stem="pieces/$1.$((count += 1))." -v module="${module//\// }" '
      function start() { close(out); out = stem (++n); printf "" > out; print out, module }
      BEGIN { start() }
      {
        while (length($0) > 40000 && (at = index($0, "; pub const "))) {
          print substr($0, 1, at) > out
          start()
          $0 = substr($0, at + 2)
        }
        print > out
      }' "${root%/*}/$file"
  done
}

# Syntax, in batches of a crate's files.
mkdir -p pieces
while read -r name root _ || [ "$name" ]; do
  batch=100 size=0
  : > "Syntax${batch}_$name.list"
  pieces "$name" "$root" | while read -r piece module; do
    ((size < 120000)) || { batch=$((batch + 1)) size=0; : > "Syntax${batch}_$name.list"; }
    size=$((size + $(wc -c < "$piece")))
    echo "$piece $module" >> "Syntax${batch}_$name.list"
  done
done < "$manifest"

parse() {
  local sources
  sources=$(while read -r piece module; do echo "($(texts $module), $(bytes < "$piece")),"; done < "$1.list")
  echo "parse_pieces [ $sources ]" | step "$1" Parsed
  "$ANTT" check --step-limit 400000000000 "src/$1.antt" > "$1.log" 2>&1 || { cat "$1.log" >&2; exit 255; }
}
export -f with_strings step bytes texts parse
echo "syntax: $(ls Syntax*.list | wc -l) batches" >&2
ls Syntax*.list | sed 's/\.list$//' | each parse

# named NAME [MODULE...]: like `step`, for a crate's `Named`. Its indexes cover all crates before it too, so only the
# newest are of use, and they get a module of their own.
named() {
  evaluate "Named_$1" Named "${@:2}"
  tr -d '\n' < "Named_$1" | sed 's/ {s = [^{}]*}//g; s/; own = /\n/; s/; indexes = /\n/; s/}$//' > "Fields_$1"
  sed -n 2p "Fields_$1" | with_strings | define "Crate_$1" Own
  sed -n 3p "Fields_$1" | define "Indexes_$1" 'Delayed Items'
}

translate() {
  echo "translate_batch Seen_$3 $1 $2" | step "Mir$1" Translated "Seen_$3"
}
export -f step translate

# Names, a crate at a time, each in one process. Meanwhile, the crates before it go to MIR in batches of items.
limits="(record { max_type_depth = ${MAX_TYPE_DEPTH:-DEFAULT_TYPE_DEPTH} })"
effort="(record { search_depth = ${SEARCH_DEPTH:-DEFAULT_SEARCH_DEPTH};
  max_macro_depth = ${MAX_MACRO_DEPTH:-DEFAULT_MACRO_DEPTH} })"
every='(λ _. no_item)' items="(no_items $limits $effort)" crates=() indexes=
declare -A below
while read -r name root dependencies || [ "$name" ]; do
  echo "names: $name" >&2
  syntax=$(ls Syntax???_"$name".list | sed 's/\.list$//') parts=
  crate="$items (record { name = text \"$name\"; dependencies = $(texts $dependencies); files = [] })
    (files_of ($(list $syntax)))"

  # Expanding all of a crate's own macros in one process may take too much memory.
  if grep -qs macro_rules! "pieces/$name".*; then
    for ((part = 1; ; part++)); do
      echo "read_part 2400 $crate ($(list $parts))" | step "Part${part}_$name" Part $syntax $parts "${crates[@]}" $indexes
      parts+=" Part${part}_$name"
      ! grep -q '^record {failures = \[\]; unread = none' "Part${part}_$name" || break
    done
  fi
  if (($(cat "pieces/$name".* | wc -c) < 400000)); then
    echo "name_crate $crate ($(list $parts))" | named "$name" $syntax $parts "${crates[@]}" $indexes
  else
    echo "import_crate $crate ($(list $parts))" | step "Imported_$name" Named $syntax $parts "${crates[@]}" $indexes
    echo "finish_crate $items Imported_$name" | named "$name" "Imported_$name" "${crates[@]}" $indexes
  fi

  crates+=("Crate_$name") indexes=Indexes_$name
  every="(then_named $every Crate_$name)" items="(items_of $every $indexes)"
  echo "$items" | define Every Items "${crates[@]}" $indexes

  # A process pays for each module that it imports, so a batch gets only the crates below its own.
  wanted=" ${crates[0]} Crate_$name $(for it in $dependencies; do echo -n "${below[$it]} "; done)"
  near='(λ _. no_item)' below[$name]=
  for crate in "${crates[@]}"; do
    if [[ $wanted = *" $crate "* ]]; then near="(then_named $near $crate)" below[$name]+=" $crate"; fi
  done
  echo "items_of $near $indexes" | define "Seen_$name" Items ${below[$name]} $indexes
  cuts=($(head -n 1 "Fields_$name" | grep -oE '[0-9]+'))
  for ((i = 1; i < ${#cuts[@]}; i++)); do echo "${cuts[i - 1]} ${cuts[i]} $name"; done
done < "$manifest" | tee batches | each translate
cuts=($(cut -d' ' -f1 batches))

# require_listed VARIABLE LIST FILE: stops if FILE has a line that LIST lacks, or has less often.
require_listed() {
  local unlisted
  unlisted=$(comm -13 <(sort "$2") <(sort "$3"))
  [ "$unlisted" ] || return 0
  sed "s|^|error: $1 doesn't list |" <<< "$unlisted" >&2
  echo "$here/README.md says what can go wrong with these. To allow them, name a file in $1 that has what follows \"list \" on each" \
    "of these lines. $(realpath "$here/../../bootstrap")/${1,,} has the library's own." >&2
  exit 1
}

# Each line has a skipped item's id, its path and the reason.
{ grep -ho 'skipped = [^[][^;]*' src/Mir*.antt || [ $? = 1 ]; } | sed -E 's/\(([0-9]+),/\n\1/g' | awk '
  $1 ~ /^[0-9]+$/ {
    path = ""
    for (i = 2; $i != "[]," && i < NF; i += 2) path = path sprintf("%c", $i + 0)
    print "skipped", $1, path ":", (split($0, quoted, "\"") > 1 ? quoted[2] : "out of fuel")
  }' | tee skipped >&2

# A function whose body is refused changes no look-up, and one that is needed is missing or uncompiled.
cut -d' ' -f3- skipped | awk '/: its header is refused$/ || !/::_*[a-z][A-Za-z0-9_]*: /' > skipped.paths
require_listed SKIPPED "$SKIPPED" skipped.paths

# search LOW HIGH: a binary search for the batch that has the item `id`.
search() {
  local middle=$((($1 + $2) / 2))
  if (($1 == middle)); then echo "Mir${cuts[middle]}"; return; fi
  echo "(elim (id < ${cuts[middle]}) [ true ↦ $(search "$1" $middle) | false ↦ $(search $middle "$2") ])"
}
echo "built_in_traits Every" | step BuiltIn 'List (List ℕ × ℕ)' Every
echo "definers Every" | step Definers 'List (ℕ × ℕ)' Every
echo "main_id Every" | evaluate Main ℕ Every
echo "program_of $limits BuiltIn Definers $(cat Main) (λ id. $(search 0 ${#cuts[@]}))" |
  define Whole Source BuiltIn Definers $(printf 'Mir%s ' "${cuts[@]}")

# The program has every static, even one that only uncompiled code names. The backend wants their ids out of order.
{ grep -oh 'of_static record {id = [0-9]*' src/Mir*.antt || [ $? = 1 ]; } |
  awk '{ print NR * 7919 % 10007, $NF }' | sort -n | cut -d' ' -f2 > statics

"$here/../../bootstrap/assemble.sh" made

# The functions that weren't compiled. One whose MIR faults would leave the theorem with nothing to say.
rm -f Uncompiled
echo "paths_of Every ($(list $(sed -En 's/^function_item \(callee ([0-9]+) .*/\1/p' stubs)))" | evaluate Uncompiled 'List (List ℕ)' Every
tr -d '\n' < Uncompiled | awk -v RS='[]]' '{ path = ""; for (i = 1; i <= NF; i++) if (sub(/^\(*/, "", $i) && $i ~ /^[0-9]+$/) path = path sprintf("%c", $i + 0) }
  path != "" { print path }' | sort -u > uncompiled
sed 's/^/not compiled: /' uncompiled >&2
require_listed UNCOMPILED "$UNCOMPILED" uncompiled
mv made "$output"
