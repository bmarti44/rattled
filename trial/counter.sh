#!/usr/bin/env bash
# By the Rattled project. Ask both kernels about one file, separately from testing the compiler's choices.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
cd rattle
bazelisk clean
bazelisk shutdown
df -h .
test -x build/rattle.ordered
./verdict.sh //tests/programs/counter:counter | tee ../answers/counter.txt
page=../answers/counter.txt
file=build/verdicts/tests/programs/counter/counter.verdict/counter
grep -qF "target: $1, as the compiler says" "$page"
grep -qxF 'axioms: none' "$page"
sed -n 's/^page with ordered loads: //p' "targets/$1/verdict.txt" > ../answers/ordered.txt
test -s ../answers/ordered.txt
grep -xFf ../answers/ordered.txt "$page" | cmp ../answers/ordered.txt -
hash=$(sha256sum < "$file" |cut -d' ' -f1)
grep '^executable:' "$page" | grep -qF "SHA-256 $hash"
echo "Counter file matched the verdict for $1"
