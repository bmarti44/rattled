#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Runs ../../verdict.sh for programs that can start threads, with a compiler for a target where they have another one,
# build/rattle.ordered. whole.sh makes that too. programs.sh does this on ARM64. It needs the network and half an hour.

set -euo pipefail
# shellcheck source=common.sh
source "$(dirname "$(realpath "$0")")/common.sh"

in_order=" with ordered loads"
[ "$(of_target "options$in_order")" ] || { echo "$about has no options$in_order"; exit 1; }
of_target page > "$work/page"
if grep "FEAT_LRCPC2" "$work/page"; then exit 1; fi
of_target "page$in_order" > "$work/page"
[ -s "$work/page" ]
gives_in_order() {
  gives "//$1" "settings: $(of_target "processor$in_order"), no crate's tests"
  grep -xFf "$work/page" "$work/output" | cmp "$work/page" -
  ran=0
  [ "$(uname -m)" != aarch64 ] || "build/verdicts/$1/${1##*/}.verdict/${1##*/}" > /dev/null || ran=$?
}
threaded=tests/programs/counter
gives_in_order $threaded
[ "$(uname -m)" != aarch64 ] || [ $ran = 200 ]

# The answer before the proofs only picks a compiler. With a wrong one, the last step refuses the program, or the verdict
# is by the theorem for threads, which holds of one thread too.
sed -i 's/if grep -q " starts a thread, /if ! grep -q " starts a thread, /' verdict.sh
git commit -q -m "The answer turned round" verdict.sh
package=$threaded refused "a proof of it fails" "starts a thread, which a verdict by this compiler doesn't allow"
gives_in_order tests/programs/hello
[ $ran = 0 ]
git reset -q --hard HEAD~

mv build/rattle.ordered "$work"
package=$threaded refused "it can start a thread, which takes the compiler build/rattle.ordered, and there is none" ""
echo "passed"
