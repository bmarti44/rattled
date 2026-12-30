#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Inspect individual tactic attempts. These are measurements, never verdicts.
set -euo pipefail
name=$1
D=$PWD/times/$name
mkdir -p "$D"
on=on
case $name in
    focus)
        tools/ci/use-antt
        targets=(//compiler/resolve //compiler/backend/codegen/optimizing/passes/simplify)
        crates=(resolve simplify)
        ;;
    library)
        targets=(//library/core //library/std)
        crates=(core std)
        ;;
    prover)
        targets=(//compiler/proving/prover)
        crates=(prover)
        ;;
    quiet)
        on=off
        targets=(//library/core)
        crates=(core)
        ;;
    *) exit 2;;
esac
cd rattle
lscpu | grep -E 'Model name|^CPU\(s\):'
df -h .
sha256sum build/rattle
base=(--noshow_progress --noshow_loading_progress --define=checked=off --define=proof_times="$on")
/usr/bin/time -f 'BUILD elapsed %e user %U system %S maxRSS %M' bazelisk build "${base[@]}" \
    --output_groups=own_proofs --profile="$D/profile.gz" "${targets[@]}" >"$D/job.log" 2>&1 || { tail -65 "$D/job.log";exit 1; }
tail -6 "$D/job.log"
(
    cd bazel-bin
    find -L . \( -name '*.runfiles' -o -name '*.cache' \) -prune -o -type f \
      \( -name '*.theorem' -o -name '*.records' -o -name '*.contracts' -o -name '*.below' \
      -o -name '*.axioms' -o -name '*.bodies' -o -name '*.rti' -o -name '*.rtc' -o -name '*.layouts' \) \
      -print0 | LC_ALL=C sort -z | xargs -r0 sha256sum
) >"$D/hashes"
for crate in "${crates[@]}"; do
    grep "/$crate.theorem$" "$D/hashes"
done
if [[ $on == on ]]; then
    python3 -B ../tools/ci/proof_times.py <"$D/job.log" >"$D/proofs"
    head -10 "$D/proofs"
    python3 -B ../trial/attempt_summary.py "$D/job.log" >"$D/summary"
    head -26 "$D/summary"
    grep -q 'theorem.prove ' "$D/proofs"
    grep -q '^attempt-v1 ' "$D/job.log"
else
    if grep -E '^(attempt|antt-time|rattle-time)-v1 ' "$D/job.log";then exit 1;fi
    diff -u <(grep '/core/core.theorem$' "$D/../library/hashes") <(grep '/core/core.theorem$' "$D/hashes")
fi
df -h .
