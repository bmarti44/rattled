#!/usr/bin/env bash
# By the Rattled project. Compare both target compilers on every program refused for starting threads.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
export LC_ALL=C
case $1 in aarch64-linux|aarch64-macos) ;; *) exit 2 ;; esac
tools/ci/use-antt
sha256sum rattle/build/rattle
# Stop when both compilers that run on x86-64 have been made. There is no native compiler in this trial.
file=rattle/targets/aarch64-linux/tests/whole.sh
grep -qx 'compiler build/rattle' "$file"
bash -c "$(sed '/^compiler build\/rattle$/q' "$file")" "$file" "$1"
sha256sum rattle/build/rattle{,.ordered}
rattle/build/rattle --version
rattle/build/rattle.ordered --version
test -z "$(git status --porcelain)"
mkdir -p "$RUNNER_TEMP/answers"
cd rattle
bazelisk clean
bazelisk shutdown
df -h .
test -x build/rattle.ordered
./verdict.sh //tests/programs/counter:counter | tee "$RUNNER_TEMP"/answers/counter.txt
page="$RUNNER_TEMP"/answers/counter.txt
file=build/verdicts/tests/programs/counter/counter.verdict/counter
grep -qF "target: $1, as the compiler says" "$page"
grep -qxF 'axioms: none' "$page"
sed -n 's/^page with ordered loads: //p' "targets/$1/verdict.txt" > "$RUNNER_TEMP"/answers/ordered.txt
test -s "$RUNNER_TEMP"/answers/ordered.txt
grep -xFf "$RUNNER_TEMP"/answers/ordered.txt "$page" | cmp "$RUNNER_TEMP"/answers/ordered.txt -
hash=$(sha256sum < "$file" |cut -d' ' -f1)
grep '^executable:' "$page" | grep -qF "SHA-256 $hash"
echo "Counter file matched the verdict for $1"
grep -qxF "VERDICT for //tests/programs/counter:counter" "$page"
cp "$file" "$RUNNER_TEMP/answers/counter"
