#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Diagnostic on four specific crates. Compare only the named outputs.
set -euo pipefail
phase=$1
base=$PWD/times
D=$base/$phase
mkdir -p "$D"
python3 -B trial/test_checker_times.py
fresh=$(mktemp -d "${RUNNER_TEMP:?}/parts.XXXXXXXX")
cleanup() {
    # Bazel seals output trees. Change only directories inside this fresh output
    # base. Workspace and tool symlinks can point outside it.
    find -P "$fresh" -type d -exec chmod u+rwx {} + || :
    rm -rf -- "$fresh"
}
trap cleanup EXIT
build=(bazelisk --batch --output_base="$fresh")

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
    "${build[@]}" build --experimental_ui_max_stdouterr_bytes=33554432 --noshow_progress --noshow_loading_progress --define=checked=off \
    --define=proof_times="$on" --output_groups=own_proofs --profile="$D/profile.gz" \
    "${args[@]}" >"$D/job.log" 2>&1 || { tail -60 "$D/job.log";exit 1; }
tail -6 "$D/job.log"
sha256sum "${outputs[@]}" >"$D/hashes"
if [[ $phase == timed ]]; then
    python3 -B ../tools/ci/proof_times.py <"$D/job.log" >"$D/proofs"
    head -10 "$D/proofs"
    python3 -B ../trial/checker_times.py "$D/job.log" >"$D/all.csv"
    python3 -B ../trial/checker_times.py "$D/job.log" --by-kind >"$D/by-kind.csv"
    for path in "${targets[@]}"; do
        name="${path##*/}"
        python3 -B ../trial/checker_times.py "$D/job.log" --fresh --phase theorem \
            --target "//$path:$name" >"$D/$name.csv"
        [[ $(wc -l <"$D/$name.csv") -eq 2 ]]
        cat "$D/$name.csv"
    done
else
    diff -u "$base/timed/compiler" "$D/compiler"
    diff -u "$base/timed/hashes" "$D/hashes"
    if grep -E '(^|[[:space:]])(antt-parts-v1|antt-time-v1|rattle-time-v1)([[:space:]]|$)' "$D/job.log"; then exit 1;fi
    echo "Compiler and all ${#outputs[@]} hashes agree. No timing rows."
    "${build[@]}" test --noshow_progress --noshow_loading_progress --define=checked=off \
        --define=proof_times=off --test_output=errors --cache_test_results=no \
        //tests/prover/axioms:refusals_test //tests/prover:refused_records_test 2>&1 | tee "$D/tests.log"
fi
df -h .
