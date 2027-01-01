#!/bin/sh
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# libraries.sh SOURCE LIBRARIES HASH TARGET: fails unless the crate SOURCE, which a compiler for that target is built with, lists
# just the libraries that the file LIBRARIES has for it, in that order, and RattleTarget with the hash of that target's files.
# HASH is the script that makes such a line.
#
# A compiler takes more libraries after its own. So if its list lost the last ones, it would still take every list of a
# build, and with them any text under the lost names that the build declares. And the records of two targets have the same name and
# the same files, so only the hash says whose record it is.
set -eu

expected=$(awk -v target="$4" '
  /^#/ || !NF { next }
  NF == 1 { print; next }
  { for (i = 2; i <= NF; i++) if ($i == target) print $1 }' "$2")
lines=$(sed '1d; 2s/^pub const HASHES: &str = "//; $d' "$1")
found=$(echo "$lines" |
  awk '{ print (NF > 2 && length($2) == 64 && $2 !~ /[^0-9a-f]/) ? $1 : "no library, a hash and its files: " $0 }')

if [ "$found" != "$expected" ]; then
  echo "error: a compiler for $4 is built with these libraries:"
  echo "$found"
  echo "and it has to be with these, by $2:"
  echo "$expected"
  exit 1
fi

if record=$(echo "$lines" | grep '^RattleTarget '); then
  folder=targets/$4/src
  # shellcheck disable=SC2046 # a module's name has no spaces
  own=$(bash "$3" RattleTarget "$folder" $(cd "$folder" && echo *))
  if [ "$record" != "$own" ]; then
    echo "error: a compiler for $4 is built with another target's record, or with one of other files:"
    echo "$record"
    echo "and $folder has:"
    echo "$own"
    exit 1
  fi
fi
