#!/usr/bin/env bash
# By the Rattled project. Keep the proof and compare the exact bytes against a separate verdict.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
export LC_ALL=C
case $1 in aarch64-linux|aarch64-macos) ;; *) exit 2 ;; esac
tools/ci/use-antt
# The compiler in this step still writes programs for x86-64 Linux.
mkdir "$RUNNER_TEMP/packed"
(
  cd rattle
  for spec in @antt_src//:antt @antt_src//:antt-core //compiler/cli/listing:listing; do
    bazelisk build --noshow_progress --norun_validations "$spec"
    files=$(bazelisk cquery --noshow_progress --output=files "$spec")
    tool=${spec##*:}
    for f in $files; do
      if [ "${f##*/}" = "$tool" ]; then
        cp -L "$(bazelisk info --noshow_progress execution_root)/$f" "$RUNNER_TEMP/packed/$tool"
      fi
    done
    test -s "$RUNNER_TEMP/packed/$tool"
  done
)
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

system=${1#*-}
# This is a second proof on exactly those sources. Have Bazel keep every module for the recheck.
install build/rattle.ordered build/rattle
build/rattle --version
bazelisk build --noshow_progress --define=target="$1" --define=library="$system" --define=loads=ordered --define=checked=off \
  --output_groups=+verdict //tests/programs/counter:counter
bin=$(realpath bazel-bin)
p=tests/programs/counter
cmp "$bin/$p/counter" "$RUNNER_TEMP/answers/counter"
(
  cd "$bin"
  find . -name '*.runfiles' -prune -o -type d \( -name '*.cache' -o -name '*logic' \) -prune -print
  echo "./$p/counter"
) > "$RUNNER_TEMP"/packed/list
cat "$RUNNER_TEMP"/packed/list
grep -Fxq "./$p/counter.verdict.cache" "$RUNNER_TEMP"/packed/list
grep -Fxq "./$p/counter.theorem.cache" "$RUNNER_TEMP"/packed/list
tar -C "$bin" --files-from="$RUNNER_TEMP"/packed/list -c | zstd -qT0 -1 > "$RUNNER_TEMP"/packed/proofs.tar.zst
cp "$RUNNER_TEMP/answers/"*.txt "$RUNNER_TEMP"/packed/
(
  cd "$RUNNER_TEMP/packed"
  sha256sum -- proofs.tar.zst antt antt-core listing *.txt > sums
  cat sums
)
