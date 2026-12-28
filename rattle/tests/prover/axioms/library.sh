#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# What the rule antt_library refuses: a hole, an axiom that its project file or its rule doesn't name, and an extension
# that isn't antt's own.
set -euo pipefail

antt=$1
work=$(mktemp -d)
mkdir -p "$work/src"
sound=$'pub it : Type 1\nit = Type 0\n'
classical=$'from Prim.Axiom use Lem, lem\npub it : Lem {0}\nit = lem\n'

# check AXIOM,.. KEYS TEXT: runs the rule's script on a library of this text, with these keys in its project file.
check() {
  rm -rf "$work/out"
  mkdir "$work/out"
  echo "{\"name\": \"Small\"$2}" > "$work/antt-project.json"
  printf '%s' "$3" > "$work/src/Lib.antt"
  bash bazel/check_antt.sh "$antt" 1 Small "$work/out" "$1" "Small=$work/antt-project.json" -- 2> "$work/said"
}

passes() {
  check "$@" && [ -n "$(find "$work/out" -name '*.oantt')" ] || { echo "should pass: $*"; cat "$work/said"; exit 1; }
}

# refuses MESSAGE AXIOM,.. KEYS TEXT
refuses() {
  if check "${@:2}" || ! grep -qF -- "$1" "$work/said" || [ -n "$(ls "$work/out")" ]; then
    echo "should be refused, with: $1"
    cat "$work/said"
    exit 1
  fi
}

passes "" "" "$sound"
refuses "1 with holes" "" "" $'pub it : Type 1\nit = ?\n'
refuses AxiomNotAccepted "" "" $'axiom pub it : Type 0\n'
refuses AxiomNotAccepted "" "" "$classical"
refuses AxiomNotAccepted Prim.Axiom.lem "" "$classical"
refuses 'but Prim.Axiom.lem Prim.Axiom.ac' "" ', "axioms": ["Small.it"]' $'axiom pub it : Type 0\n'
refuses "no native extension of that name" "" ', "native-extensions": ["other"]' "$sound"

# The error has the line that the rule needs.
listed=', "axioms": ["Prim.Axiom.lem", "Small.own"]'
refuses 'axioms = ["Prim.Axiom.lem"],' "" ', "axioms": ["Prim.Axiom.lem"]' "$classical"
refuses 'axioms = ["Small.own", "Prim.Axiom.lem"],' Small.own "$listed" "$classical"$'axiom pub own : Type 0\n'
passes Small.own,Prim.Axiom.lem "$listed" "$classical"$'axiom pub own : Type 0\n'
