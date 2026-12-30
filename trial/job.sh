#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# A diagnostic on nine named crates. A fresh output base each time.
set -euo pipefail
D=$PWD/times/$1
mkdir -p "$D"
case "$1" in
    timed) tools/ci/use-antt; timing=on ;;
    quiet) timing=off ;;
    *) exit 2 ;;
esac
cd rattle
fresh=$(mktemp -d "${RUNNER_TEMP:?}/family.XXXXXXXX")
cleanup() {
    # Bazel seals output trees. Change only directories inside this fresh output
    # base. Workspace and tool symlinks can point outside it.
    find -P "$fresh" -type d -exec chmod u+rwx {} + || :
    rm -rf -- "$fresh"
}
trap cleanup EXIT
targets=(
    //compiler/proving/proof-terms:proof_terms
    //compiler/backend/codegen/baseline:x64_backend
    //compiler/elaborate:elaborate
    //compiler/types:types
    //compiler/typeck:typeck
    //compiler/resolve:resolve
    //compiler/backend/codegen/optimizing/passes/simplify:simplify
    //library/core:core
    //library/std:std
)
lscpu | grep -E 'Model name|^CPU\(s\):' | tee "$D/cpu"
df -h .
sha256sum build/rattle >"$D/compiler"
printf '%s\n' "${targets[@]}" >"$D/targets"
/usr/bin/time -f 'BUILD elapsed %e user %U system %S maxRSS %M' \
    bazelisk --batch --output_base="$fresh" build --noshow_loading_progress --noshow_progress \
    --experimental_ui_max_stdouterr_bytes=33554432 --define=checked=off --define=proof_times="$timing" \
    --output_groups=crate_theorem --profile="$D/profile.gz" "${targets[@]}" \
    >"$D/job.log" 2>&1 || { tail -50 "$D/job.log"; exit 1; }
tail -6 "$D/job.log"
for label in "${targets[@]}"; do
    path=${label#//}
    file=bazel-bin/${path/:/\/}
    test -s "$file.theorem"
    sha256sum "$file".{contracts,contracts.layouts,contracts.records,contracts.below,typing,theorem}
done >"$D/outputs.sha256"
if [[ $1 == quiet ]];then
    for f in cpu compiler targets outputs.sha256;do cmp "$D/../timed/$f" "$D/$f";done
fi
python3 -B ../trial/validate.py "$D" "$timing" >"$D/checks.txt"
cat "$D/checks.txt"
df -h .
