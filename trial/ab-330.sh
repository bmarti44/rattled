#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -eu -o pipefail
mode="$1"; timing=on
D=$PWD/times/$mode
mkdir -p "$D"
if [ "$mode" = original ]; then
    tools/ci/use-antt
fi
cd rattle
lscpu | grep -E 'Model name|^CPU\(s\):'
df -h .
sha256sum build/rattle
base=(--noshow_progress --define=checked=off --noshow_loading_progress --norun_validations)
targets=(//library/core //compiler/resolve //compiler/cli/rattle:rattle.crate)
if [ "$mode" = original ]; then
    bazelisk test "${base[@]}" --test_output=errors //compiler/antt-facade:stacks_test
elif [ "$mode" = quiet ]; then
    timing=off
    targets=(//library/core)
fi
/usr/bin/time -f 'BUILD elapsed %e user %U system %S maxRSS %M' bazelisk build "${base[@]}" \
    --define=proof_times="$timing" --define=trial_prep="$mode" --output_groups=bench --profile="$D/job.gz" \
    "${targets[@]}" 2>&1 | tee "$D/job.log"
df -h .
(
    cd bazel-bin
    find -L . \( -name '*.runfiles' -o -name '*.cache' \) -prune -o -type f \
      \( -name '*.theorem' -o -name '*.records' -o -name '*.contracts' -o -name '*.below' \
      -o -name '*.axioms' -o -name '*.bodies' -o -name '*.rti' -o -name '*.rtc' -o -name '*.layouts' \
      -o -name '*.passed' -o -name '*.typing' \) \
      -print0 | LC_ALL=C sort -z | xargs -r0 sha256sum
) > "$D/hashes"
wc -l "$D/hashes"
test -s bazel-bin/library/core/core.theorem
sha256sum bazel-bin/library/core/core.theorem
if [ "$mode" = quiet ]; then
    if grep -E '(antt|rattle)-time-v1 ' "$D/job.log"; then exit 1; fi
    diff -u <(grep '/core/core.theorem$' "$D/../indexed/hashes") <(grep '/core/core.theorem$' "$D/hashes")
else
    for k in compiler/cli/rattle/rattle.crate compiler/resolve/resolve library/core/core; do
        test -s bazel-bin/$k.theorem
        grep "/$k.theorem$" "$D/hashes"
    done
    if [ "$mode" = indexed ]; then
        diff -u "$D/../original/hashes" "$D/hashes"
    fi
    grep -q 'antt-time-v1 .* declaration ' "$D/job.log"
    grep -q 'rattle-time-v1 .* theorem.merge ' "$D/job.log"
    grep -q 'rattle-time-v1 .* contracts.assemble ' "$D/job.log"
    python3 ../tools/ci/proof_times.py < "$D/job.log" | tee "$D/summary"
fi

