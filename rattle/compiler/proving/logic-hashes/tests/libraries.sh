#!/bin/sh
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# libraries.sh SOURCE LIBRARIES TARGET: fails unless the crate SOURCE, which a compiler for that target is built with, lists
# just the libraries that the file LIBRARIES has for it, in that order.
#
# A compiler takes more libraries after its own. So if its list lost the last ones, it would still take every list of a
# build, and with them any text under the lost names that the build declares.
set -eu

expected=$(awk -v target="$3" '
  /^#/ || !NF { next }
  NF == 1 { print; next }
  { for (i = 2; i <= NF; i++) if ($i == target) print $1 }' "$2")
found=$(sed '1d; 2s/^pub const HASHES: &str = "//; $d' "$1" |
  awk '{ print (NF > 2 && length($2) == 64 && $2 !~ /[^0-9a-f]/) ? $1 : "no library, a hash and its files: " $0 }')

if [ "$found" != "$expected" ]; then
  echo "error: a compiler for $3 is built with these libraries:"
  echo "$found"
  echo "and it has to be with these, by $2:"
  echo "$expected"
  exit 1
fi
