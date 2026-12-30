#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -eu -o pipefail
tools/ci/use-antt
mkdir times
D=$PWD/times
cd rattle
lscpu | grep -E 'Model name|^CPU\(s\):'
df -h .
sha256sum build/rattle
base=(--noshow_progress --define=checked=off --noshow_loading_progress)
bazelisk test "${base[@]}" --test_output=errors //compiler/antt-facade:stacks_test
# The same targets, fresh theorem and contracts steps. Bazel may share the front end.
targets=(//library/core //library/std //compiler/resolve //compiler/backend/codegen/optimizing/passes/simplify)
for mode in on off; do
    log="$D/$mode.log"
    /usr/bin/time -f 'BUILD elapsed %e user %U system %S' bazelisk build "${base[@]}" \
        --define=proof_times="$mode" --output_groups=own_proofs --profile="$D/$mode.gz" \
        "${targets[@]}" 2>&1 | tee "$log"
    df -h .
    printf 'TIMES %s: ' "$mode"
    grep -cE '(antt|rattle)-time-v1 ' "$log" || true
    (
        cd bazel-bin
        find -L . \( -name '*.runfiles' -o -name '*.cache' \) -prune -o -type f \
          \( -name '*.theorem' -o -name '*.records' -o -name '*.contracts' -o -name '*.below' \
          -o -name '*.axioms' -o -name '*.bodies' -o -name '*.rti' -o -name '*.rtc' -o -name '*.layouts' \) \
          -print0 | LC_ALL=C sort -z | xargs -r0 sha256sum
    ) > "$D/$mode.sha256"
    wc -l "$D/$mode.sha256"
    for k in core std resolve simplify; do
        grep "/$k.theorem$" "$D/$mode.sha256"
    done
done
diff -u "$D/on.sha256" "$D/off.sha256"
if grep -E '(antt|rattle)-time-v1 ' "$D/off.log"; then exit 1; fi
grep -q 'antt-time-v1 .* declaration ' "$D/on.log"
for k in core std resolve simplify; do
  grep "rattle-time-v1 .* $k theorem.typed " "$D/on.log"
  grep "rattle-time-v1 .* $k theorem.prove " "$D/on.log"
done
bazelisk test "${base[@]}" --test_output=errors --define=proof_times=on \
    //compiler/resolve:resolve_test //compiler/backend/codegen/optimizing/passes/simplify:simplify_test
