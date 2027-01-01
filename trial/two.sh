#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# two.sh WORK LIBRARY FOLDER... THREADS: a crate with two functions that fail while their goals are stated, by a compiler with
# a planted fault. The first takes half a second longer, so with two threads or more the second one is done before it.
threads=${*: -1}
set -- "${@:1:$#-1}"
# shellcheck source=/dev/null # the checkout has it
source "$(dirname "$0")/../rattle/tests/prover/steps.sh"
: "${work:?steps.sh sets it}" "${logic:?and that}"
{
  echo 'fn before(x: u8) -> u8 { x }'
  echo 'fn fails_first_late(x: u8) -> u8 { x }'
  for ((i = 0; i < 20; i++)); do echo "fn call_$i(x: u8) -> u8 { x }"; done
  echo 'fn fails_second(x: u8) -> u8 { x }'
  echo 'fn main() -> u8 { 7 }'
} > "$work/app.rt"
exec "$RATTLE" theorem --crate-name app --proved --library-crates app --threads "$threads" --untracked "${logic[@]}" \
  --checked-logic "$CHECKED_LOGIC" --output "$work/theorem" "$work/app.rt"
