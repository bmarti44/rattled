#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Only for the isolated comparison. The compiler stays the same throughout.
set -euo pipefail
root=$PWD
base=6528550c5361a4780b53f854d0d0c274720cdc03
[[ $(git rev-parse HEAD^^) == "$base" ]]
which=$1
case "$which" in
    direct-on|direct-off) source_commit=HEAD ;;
    original-on|original-off) source_commit=$base ;;
    *) exit 2 ;;
esac
on=${which#*-}
D=$root/times/$which
mkdir -p "$D"
mapfile -t proof_paths <trial/paths
for path in "${proof_paths[@]}"; do
    [[ $path == rattle/library/std/proofs/*.antt ]]
    git show "$source_commit:$path" >"$path"
done
git diff --exit-code "$source_commit" -- "${proof_paths[@]}"
sha256sum "${proof_paths[@]}" >"$D/source.sha256"
if [[ $which == direct-on ]]; then
    tools/ci/use-antt
fi
cd rattle
lscpu | grep -E 'Model name|^CPU\(s\):'
df -h .
sha256sum build/rattle >"$D/compiler"
fresh=$(mktemp -d "${RUNNER_TEMP:?}/compare-proofs.XXXXXXXX")
trap 'rm -rf -- "$fresh"' EXIT
build=(bazelisk --batch --output_base="$fresh")
common=(--noshow_progress --noshow_loading_progress --define=checked=off --define=proof_times="$on")
/usr/bin/time -f 'BUILD elapsed %e user %U system %S maxRSS %M' \
    "${build[@]}" build "${common[@]}" --output_groups=own_proofs --profile="$D/profile.gz" \
    //library/std >"$D/job.log" 2>&1 || { tail -75 "$D/job.log";exit 1; }
tail -7 "$D/job.log"
src=bazel-bin/library/std/std
sha256sum "$src".{contracts,contracts.layouts,contracts.below,contracts.records} >"$D/contracts"
test -s "$src.theorem"
sha256sum "$src".{theorem,tests.theorem} >"$D/proofs"
for manifest in compiler contracts; do
    cmp "$root/times/direct-on/$manifest" "$D/$manifest"
done
python3 -B ../trial/report.py "$D" "$on"
if [[ $which == direct-off ]]; then
    for edit in original direct; do
        for manifest in proofs source.sha256; do
            cmp "$root/times/$edit-on/$manifest" "$root/times/$edit-off/$manifest"
        done
    done
    "${build[@]}" build "${common[@]}" --output_groups=own_proofs \
        //library/std/tests/collections/elements //library/std/tests/system/memory_streams \
        //library/std/tests/no_panics 2>&1 | tee "$D/callers.log"
    "${build[@]}" test "${common[@]}" --test_output=errors --cache_test_results=no \
        //tests/library/slice_blocks:case_copies_test //tests/library/slice_blocks:case_copies.baseline_test \
        //tests/library/io:streams_test //tests/library/io:streams_interpreter_test \
        //tests/prover/axioms:refusals_test 2>&1 | tee "$D/tests.log"
fi
df -h .
