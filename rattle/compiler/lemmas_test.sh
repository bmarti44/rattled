#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: shared parts may not name the target.

# Fails if a clause or a spec names a module of some crate's lemmas/, which a reader of specs may skip.
# A path also names each module on the way, since those decide what it means.
#
# Bazel runs it on the crates' files, and the workflow Check on a checkout. That has AnTT's libraries too, which are no crates.
set -euo pipefail
export LC_ALL=C

[[ $(find --version 2>&1) = *'GNU findutils'* && $(grep --version 2>&1) = *'GNU grep'* && $(sed --version 2>&1) = *'GNU sed'* ]] ||
  { echo "This needs GNU's find, grep and sed, which macOS doesn't have."; exit 1; }

# In targets/, a folder may have files for a crate that lies elsewhere (bazel/instead.bzl).
lemmas=$(find -L compiler targets tools -name BUILD.bazel | while read -r build; do
  folder=${build%/*}
  [ -d "$folder/lemmas" ] && [ ! -e "$folder/lemmas/BUILD.bazel" ] || continue
  crate=$(sed -En '/^rattle_(library|binary)\(/,/^\)/ s/^    name = "(\w+)",/\1/p
    /^files_instead\(/,/\)$/ s/.*\bcrate = "(.*[:\/])?(\w+)".*/\2/p' "$build" | sed -n 1p)
  [ -n "$crate" ] || { echo "$build has no crate for its lemmas/." >&2; exit 1; }
  find -L "$folder/lemmas" -name '*.antt' -printf "Rattle.$crate.specs.Lemmas.%P\n"
done | sed 's/\.antt$//; s,[./]Lib$,,; s|/|.|g' | sort -u)
[ -n "$lemmas" ]

# Only one proof may say that antt accepted a project. A lemma here could pass that on to any other.
[ -d compiler/antt/accepted/specs ]
passing=$(find -L compiler/antt/lemmas compiler/antt/accepted/lemmas 2>/dev/null || true
  grep -RlE '\baccept\b' compiler/antt/specs || true
  grep -RlE '\bmod ' compiler/antt/accepted/specs || true)
[ -z "$passing" ] || { echo "These could pass on \`accept\`:"$'\n'"$passing"; exit 1; }

# No proof may learn that `AnttMayPanic` holds. Only its own module could tell, or another of that name.
marker=$(grep -vE '^(--.*|)$' compiler/antt/specs/Panics.antt)
others=$(grep -RlE '\bAnttMayPanic( :| =|[,}].* as )|as AnttMayPanic' compiler targets tools --include='*.antt' --include='*.rt' | grep -vx compiler/antt/specs/Panics.antt || true)
[ "$marker" = $'pub AnttMayPanic : Type 0\nAnttMayPanic = Unit {0}\nis_true : AnttMayPanic\nunfolding AnttMayPanic\nis_true = tt' ] && [ -z "$others" ] ||
  { echo "Keep \`AnttMayPanic\` true and opaque."; exit 1; }

trusted() {
  find -L compiler targets tools ! -path '*/examples/*' "$@" \( -name '*.rt' -o -path '*/specs/*.antt' \) -print0 | xargs -0 cat
}

whole='Rattle\.\w+\.specs\.Lemmas(\.[A-Z]\w*)+'
short=$(trusted | sed -E "s/$whole//g" | { grep -E '\bLemmas(\.[A-Z{]| as )|\b(use|from) \S*\bLemmas([ )]|$)|specs\.\{[^}]*\bLemmas\b' || true; })
[ -z "$short" ] || { echo "Write each module's whole path:"$'\n'"$short"; exit 1; }

# A file can name its children by their last word, unless it only lists them.
parents=$(find -L compiler targets tools -path '*/specs/Lemmas*.antt' | while read -r file; do
  children=${file/specs\/Lemmas/lemmas}
  [ -d "${children%.antt}" ] && grep -qvE '^((pub )?mod \w+|mod \w+ \{[^{}]*\} where|--.*|)$' "$file" && echo "$file" || true
done)
[ -z "$parents" ] || { echo "Move the children of these to specs/Lemmas/:"$'\n'"$parents"; exit 1; }

paths=$(trusted | grep -oE "$whole" | sort -u)

# Whoever imports such a list can reach its children by a short path.
lists=$(awk -F. '{ path = $1; for (i = 2; i < NF; i++) print path = path "." $i }' <<< "$lemmas" | sort -u)
found=$(printf '%s\n' "$lists" "$paths" | sort | uniq -d)
[ -z "$found" ] || { echo "Import a child of these by its whole path:"$'\n'"$found"; exit 1; }

in_lemmas() {
  { grep -oE "$whole" || true; } | awk -F. '{ path = $1; for (i = 2; i <= NF; i++) print path = path "." $i }' |
    sort -u | comm -12 - <(echo "$lemmas")
}

# The one exception: `AllImplement` there names the proof by which the tables are linked, and with it most of its crate. So
# that can't move, and docs/THREAT_MODEL_DETAILS.md says what to read for it. It names just these modules.
excused=targets/cpu/arm64/loading/specs/Runs.antt
modules='Rattle.arm64_linking.specs.Lemmas.Tables
Rattle.arm64_linking.specs.Lemmas.Theorem
Rattle.arm64_loading.specs.Lemmas.Mapping'
found=$(in_lemmas < "$excused")
[ "$found" = "$modules" ] || { echo "$excused names these of lemmas/ now, so change its exception:"$'\n'"$found"; exit 1; }

found=$(trusted ! -path "$excused" | in_lemmas)
[ -z "$found" ] || { echo "Move these to specs/Lemmas/, with what they import:"$'\n'"$found"; exit 1; }

# The shared parts take the target from its own file. Only what is about x86-64 or Linux alone may name it.
named=$(find -L compiler/backend -type d -exec test -e '{}/antt-project.json' \; -prune \
  -o \( -name '*.antt' -o -name '*.rt' \) -print0 | xargs -0 grep -lE '^[^"-]*\bx86_64\b' |
  grep -vE '^compiler/backend/(x86|refinement/(x86|linux)|runtime/theory)/' || true)
[ -z "$named" ] || { echo "Write \`the_target\` of RattleTarget.Target for \`x86_64\` in these:"$'\n'"$named"; exit 1; }
