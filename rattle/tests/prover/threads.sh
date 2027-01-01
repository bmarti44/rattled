#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Threads share out the functions whose goals are stated. However many there are, the theorem and each module beside it
# are the same, byte for byte, with the goals in the order of the source.
source "$(dirname "$0")/steps.sh"

# The first function calls the rest, so its goals take the longest to state, and others end before it.
functions=60
{
  echo 'fn first(x: u8) -> u8 {'
  echo '    let mut it = x;'
  for ((i = 0; i < functions; i++)); do echo "    it = call_$i(it);"; done
  echo '    it'
  echo '}'
  for ((i = 0; i < functions; i++)); do echo "fn call_$i(x: u8) -> u8 { x }"; done
  echo 'fn main() -> u8 { first(7) }'
} > "$work/app.rt"

# A machine with fewer processors than 8 takes as many as it has.
for threads in 1 2 8; do
  mkdir "$work/$threads"
  "$RATTLE" theorem --crate-name app --proved --library-crates app --threads "$threads" --untracked "${logic[@]}" \
    --checked-logic "$CHECKED_LOGIC" --output "$work/$threads/theorem" "$work/app.rt"
done
diff -r "$work/1" "$work/2"
diff -r "$work/1" "$work/8"

goals=$work/8/theorem.cache/Rattle-app-crate-goals.oantt
wanted=$(echo first; for ((i = 0; i < functions; i++)); do echo "call_$i"; done; echo main)
stated=$(grep -aoE '"name":"(first|call_[0-9]+|main)-uses"' "$goals" | sed 's/"name":"//; s/-uses"//')
[ "$stated" = "$wanted" ] || { echo "the goals are in another order:"; echo "$stated"; exit 1; }
