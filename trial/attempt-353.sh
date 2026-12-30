#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Diagnostic on four specific crates. Compare only the named outputs.
set -euo pipefail
phase=$1
base=$PWD/times
D=$base/$phase
mkdir -p "$D"
case "$phase" in
    timed) tools/ci/use-antt; on=on ;;
    quiet) on=off ;;
    *) exit 2 ;;
esac
cd rattle
lscpu | grep -E 'Model name|^CPU\(s\):'
sha256sum build/rattle >"$D/compiler"
targets=(compiler/resolve compiler/backend/codegen/optimizing/passes/simplify library/core library/std)
args=()
outputs=()
for path in "${targets[@]}"; do
    args+=("//$path")
    name="${path##*/}"
    for suffix in theorem tests.theorem contracts contracts.below contracts.layouts contracts.records; do
        outputs+=("bazel-bin/$path/$name.$suffix")
    done
done
/usr/bin/time -f 'BUILD elapsed %e user %U system %S maxRSS %M' \
    bazelisk build --experimental_ui_max_stdouterr_bytes=33554432 --noshow_progress --noshow_loading_progress --define=checked=off \
    --define=proof_times="$on" --output_groups=own_proofs --profile="$D/profile.gz" \
    "${args[@]}" >"$D/job.log" 2>&1 || { tail -60 "$D/job.log";exit 1; }
tail -6 "$D/job.log"
sha256sum "${outputs[@]}" >"$D/hashes"
if [[ $phase == timed ]]; then
    python3 -B ../tools/ci/proof_times.py <"$D/job.log" >"$D/proofs"
    head -10 "$D/proofs"
else
    diff -u "$base/timed/compiler" "$D/compiler"
    diff -u "$base/timed/hashes" "$D/hashes"
    if grep -E '(^|[[:space:]])(attempt-v2|antt-time-v1|rattle-time-v1)([[:space:]]|$)' "$D/job.log"; then exit 1;fi
    echo "Compiler and all ${#outputs[@]} hashes agree. No timing rows."
    python3 -B ../trial/timeline353.py "$base/timed/job.log" >"$D/timeline"
    head -35 "$D/timeline"
fi
df -h .
