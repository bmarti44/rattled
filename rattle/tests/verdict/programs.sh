#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Runs ../../verdict.sh in a clone of this repository for a library and for programs of other kinds than command.sh has.
# It needs the network and half an hour.

set -euo pipefail
here=$(dirname "$(realpath "$0")")
# shellcheck source=parts.sh
source "$here/parts.sh" 3 ours
[ "$(uname -m)" != aarch64 ] || exec "$here/ordered.sh"
# shellcheck source=common.sh
source "$here/common.sh"

if [[ $part = all || $part = 0 ]]; then
gives //tests/prover/axioms/digits "executable: none"
grep -qF "Only rely on them from a program with its own verdict." "$work/output"
grep -qF "digits_verdict.verdict.left_out. It lists no constants." "$work/output"
# A piece of its largest module has the theorem.
gives //examples/exprc/cli "axioms: none"
fi
if [[ $part = all || $part = 1 ]]; then
gives //library/std/tests/system/commands "other programs: it may start some, unless"
fi
if [[ $part = all || $part = 2 ]]; then
gives //tests/programs/assuming "nothing is proved of the executable"
grep -qF "promised of each run of its intermediate code (MIR), if the foreign code does what its contracts say: no undefined" \
  "$work/output"
grep -qF ": no undefined behavior, no input or output, no panic, an end if each thread gets its turns, every write is eventually \
seen and the calls do what its contract assumes, and what \`main\`'s contract says" "$work/output"
grep -qF "axioms: numbers::quotient " "$work/output"
fi
echo "passed"
