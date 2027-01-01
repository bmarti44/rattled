#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# `verified mir` checks crates side by side if none of them needs another. Whatever ends first, it has to print the error of the
# first crate that has one, in the order of the command line, and to write the same file with any number of threads.
set -euo pipefail
shopt -s inherit_errexit
CRATES=$PWD/{crates} PATHS={paths} PROGRAM=$PWD/{program} out=$TEST_TMPDIR
mkdir "$out/tree"
grep '^library/core/' "$PATHS" | tar c --dereference --hard-dereference -T - | tar x -C "$out/tree"
core=$(grep '^core=' "$CRATES")
cd "$out/tree"

crate() {
  mkdir "$1"
  echo "$2" > "$1/lib.rt"
}
crate one 'pub fn one() -> u8 { 1 }'
crate next 'pub fn next() -> u8 { one::one() }'
crate two 'pub fn two() -> u8 { 2 }'
crate both 'pub fn both() -> (u8, u8) { (one::one(), two::two()) }'
crate app 'fn main() -> u8 { let (one, _) = both::both(); one }'
crate red 'pub fn red() -> u8 { true }'
crate blue 'pub fn blue() -> u8 { false }'
crate late 'pub fn late() -> u8 { one::one(); true }'
tar c --format=ustar -- * > ../sources

# mir THREADS CRATE[,DEPENDENCY]...
mir() {
  local threads=$1 words=() word
  shift
  for word; do
    case $word in
      *=* | nonsense) words+=("$word") ;;
      *) words+=("${word%%,*}=${word%%,*}/lib.rt,core${word#"${word%%,*}"}") ;;
    esac
  done
  "$PROGRAM" mir --threads "$threads" --library-crates core "$core" "${words[@]}" < ../sources
}

# fails MESSAGE CRATE[,DEPENDENCY]... It has to print MESSAGE and nothing else.
fails() {
  local expected=$1 threads said status
  shift
  for threads in 1 2 8; do
    status=0
    said=$(mir $threads "$@" 2>&1 > ../written) || status=$?
    if [ $status != 1 ] || [ -s ../written ] || [ "$said" != "$expected" ]; then
      printf 'error: with %s threads, %s\nended with status %s and printed:\n%s\ninstead of:\n%s\n' $threads "$*" $status "$said" "$expected"
      exit 1
    fi
  done
}

# What it prints if the last of these crates is the only one with an error.
alone() {
  if mir 1 "$@" 2>&1 > /dev/null; then
    echo "error: it took $* and named no error" >&2
    return 1
  fi
}
red=$(alone red) blue=$(alone blue) late=$(alone one late,one) gone=$(alone gone=gone/lib.rt)
[[ $red == *red/lib.rt* && $blue == *blue/lib.rt* && $late == *late/lib.rt* && $gone == *gone/lib.rt* ]] || {
  printf '%s\n' 'error: these have to be about red, blue, late and gone:' "$red" "$blue" "$late" "$gone"
  exit 1
}

# One in the middle of those that are checked at once, and two of them in either order.
fails "$red" one red two
fails "$red" one red blue two
fails "$blue" one blue red two
# The error of a crate that is checked later, but comes first. Then one that comes after it.
fails "$late" one late,one red
fails "$red" one red late,one
fails "$red" one red late,one blue
# A crate has to come before those that need it, even if it is checked before them.
fails 'error: `two` has to come before `both`' one both,one,two two
fails 'error: `both` has to come before `both`' one two both,both
fails 'error: `none` has to come before `both`' one both,none red
fails "$red" one red both,one,two two
# Words that name no crate, and a file that isn't there.
fails 'error: expected NAME=ROOT, not `nonsense`' one nonsense red
fails "$red" one red nonsense
fails "$gone" one gone=gone/lib.rt red

# The same file, also if each crate names all before it and so is checked alone, one after another.
mir 1 one next,one two both,one,two app,both > ../one
[ -s ../one ]
for threads in 2 3 8; do
  mir $threads one next,one two both,one,two app,both | cmp - ../one
  mir $threads one next,one two,one,next both,one,two,next app,both,one,two,next | cmp - ../one
done
