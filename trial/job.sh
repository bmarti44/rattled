#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# A paired measurement only. Run the normal proofs afresh, with the same commit compiler.
set -euo pipefail
root=$PWD
old=6528550c5361a4780b53f854d0d0c274720cdc03
new=8e1605049837f87a47af3bd532b607f7cf37d32e
[[ $(git rev-parse HEAD^^) == "$new" ]]
git merge-base --is-ancestor "$old" "$new"
case "$1" in
    edited) source_commit=$new; tools/ci/use-antt ;;
    original) source_commit=$old ;;
    *) exit 2 ;;
esac
D=$root/times/$1
mkdir -p "$D"
mapfile -t paths <trial/proofs
[[ ${#paths[@]} == 71 ]]
for path in "${paths[@]}"; do
    [[ "$path" == rattle/*/proofs/*.antt && "$path" != *..* ]]
    git show "$source_commit:$path" >"$path"
done
git diff --exit-code "$source_commit" -- "${paths[@]}"
sha256sum "${paths[@]}" >"$D/sources"
printf '%s\n' "$source_commit" >"$D/proof-commit"
cd rattle
fresh=$(mktemp -d "${RUNNER_TEMP:?}/quiet.XXXXXXXX")
cleanup() {
    find -P "$fresh" -type d -exec chmod u+rwx {} + || :
    rm -rf -- "$fresh"
}
trap cleanup EXIT
labels=(
    //compiler/resolve:resolve
    //compiler/backend/codegen/optimizing/passes/simplify:simplify
    //library/std:std
)
lscpu | grep -E 'Model name|^CPU\(s\):' | tee "$D/cpu"
df -h .
sha256sum build/rattle >"$D/compiler"
if [[ -f build/antt ]];then sha256sum build/antt >>"$D/compiler";fi
printf '%s\n' "${labels[@]}" >"$D/targets"
bazel=(bazelisk --batch --output_base="$fresh")
common=(--noshow_loading_progress --noshow_progress --define=checked=off --define=proof_times=off)
python3 -IB ../tools/ci/measure.py "$D/build" /usr/bin/time -f 'BUILD elapsed %e user %U system %S maxRSS %M' \
    "${bazel[@]}" build "${common[@]}" --output_groups=own_proofs --profile="$D/profile.gz" \
    "${labels[@]}" >"$D/job.log" 2>&1 || { tail -65 "$D/job.log"; exit 1; }
tail -8 "$D/job.log"
for label in "${labels[@]}"; do
    path=${label#//}
    file=bazel-bin/${path/:/\/}
    test -s "$file.theorem"
    # No test functions produces an empty marker. verify.py checks that the prover ran.
    test -f "$file.tests.theorem"
    sha256sum "$file".{contracts,contracts.layouts,contracts.records,contracts.below} >>"$D/interfaces"
    sha256sum "$file".{theorem,tests.theorem,typing} >>"$D/theorems"
done
python3 -IB ../trial/verify.py "$D"
if [[ $1 == original ]]; then
    for name in cpu compiler targets interfaces;do cmp "$root/times/edited/$name" "$D/$name";done
    diff -u "$root/times/edited/theorems" "$D/theorems" >"$D/proof-changes" || [[ $? == 1 ]]
fi
df -h .
