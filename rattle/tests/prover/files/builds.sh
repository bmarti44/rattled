#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: each theorem is made once, for all verdicts over it. The logic comes as the build
# checked it.

# A verdict refuses theorems that aren't from one build, and an author can't name what only a theorem shows.
source "$(dirname "$0")/../steps.sh"
library=lib

proving_step() {
  step "$@" "${logic[@]}" --checked-logic "$CHECKED_LOGIC" --untracked
}

# prove CRATE SOURCE DEPENDENCY..., whose theorem goes to both folders, and only the one in sliced/ with --sliced
prove() {
  local source=("$work/$1.rt") below=() name
  echo "$2" > "$work/$1.rt"
  for name in "${@:3}"; do
    source+=(--interface "$work/$name.interface")
    below+=(--contracts "$work/$name.contracts")
  done
  step interface "$1" "${source[@]}"
  proving_step contracts "$1" "${source[@]}" "${below[@]}"
  below+=(--contracts "$work/$1.contracts" --antt "Lib.antt=$work/Lib.antt")
  proving_step theorem "$1" "${source[@]}" "${below[@]}"
  mv "$work/$1.theorem" "$work/whole/"
  proving_step theorem "$1" "${source[@]}" "${below[@]}" --sliced
  mv "$work/$1.theorem" "$work/sliced/"
}

prove_app() {
  proving_step theorem app "$work/app.rt" --antt "Lib.antt=$work/Lib.antt" "$@" \
    --interface "$work/lib.interface" --contracts "$work/lib.contracts" \
    --interface "$work/high.interface" --contracts "$work/high.contracts"
}

# refused MESSAGE COMMAND...
refused() {
  if ! fails "${@:2}" || ! grep -qF -- "$1" "$work/errors" || [[ -e $work/app.verdict ]]; then
    echo "expected an error with: $1"
    cat "$work/errors"
    exit 1
  fi
}

echo 'pub from native.List use lengths as default_tactic' > "$work/Lib.antt"
echo 'fn main() -> u8 ensures { result ≡ 7 } { high::status() }' > "$work/app.rt"

mkdir "$work/whole" "$work/sliced"
prove lib '#[lang = "prelude"] pub mod prelude {}'
prove low 'pub fn status() -> u8 ensures { result ≡ 8 } { 8 }' lib
for folder in whole sliced; do mv "$work/$folder/low.theorem" "$work/$folder/other.theorem"; done
prove low 'pub fn status() -> u8 ensures { result ≡ 7 } { 7 }' lib
prove high 'pub fn status() -> u8 ensures { result ≡ 7 } { low::status() }' lib low
prove_app

app=$work/app.theorem
for folder in whole sliced; do
  proving_step verdict app "$work/$folder"/{lib,low,high}.theorem "$app"
  refused 'one build' proving_step verdict app "$work/$folder"/{lib,other,high}.theorem "$app"
  refused 'one build' proving_step verdict app "$work/$folder"/{lib,high}.theorem "$app"
  refused 'one build' proving_step verdict app "$work/$folder"/{low,high}.theorem "$app"
  refused 'Rattle-low-crate' proving_step verdict app "$work/$folder"/{lib,other,low,high}.theorem "$app"
  refused 'Rattle-low-crate' proving_step verdict app "$work/$folder"/{lib,low,other,high}.theorem "$app"
done

for library in code gathered items link private proofs src; do
  echo "use Rattle.high.crate.$library as hidden" > "$work/specs.antt"
  refused 'not found' prove_app --spec "Lib.antt=$work/specs.antt"
done

# A theorem that leaves out `main` gives no verdict, and the error says why.
echo 'fn other() {} fn main() -> u8 ensures { result ≡ 8 } { high::status() }' > "$work/app.rt"
prove_app --only other
refused 'in `Program`' proving_step verdict app "$work/sliced"/{lib,low,high}.theorem "$app"
