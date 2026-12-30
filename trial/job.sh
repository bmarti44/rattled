#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Diagnostic only. Use a separate output base per run and the same compiler.
set -euo pipefail
D=$PWD/times/$1
mkdir -p "$D"
case $1 in
    timed) tools/ci/use-antt; timing=on ;;
    quiet) timing=off ;;
    *) exit 2 ;;
esac
cd rattle
lscpu | grep -E 'Model name|^CPU\(s\):'
fresh=$(mktemp -d "${RUNNER_TEMP:?}/trace.XXXXXXXX")
cleanup() {
    # Bazel seals output trees. Change only directories inside this fresh output
    # base. Workspace and tool symlinks can point outside it.
    find -P "$fresh" -type d -exec chmod u+rwx {} + || :
    rm -rf -- "$fresh"
}
trap cleanup EXIT
sha256sum build/rattle >"$D/compiler"
build() {
    local kind=$1
    shift
    /usr/bin/time -f 'BUILD elapsed %e user %U system %S maxRSS %M' \
        bazelisk --batch --output_base="$fresh" build --noshow_loading_progress --noshow_progress \
        --experimental_ui_max_stdouterr_bytes=33554432 --define=checked=off --define=proof_times="$timing" \
        --profile="$D/$kind.gz" "$@" >"$D/$kind.log" 2>&1 || { tail -60 "$D/$kind.log"; exit 1; }
    tail -6 "$D/$kind.log"
}
build logic //compiler:backend_logic
dir=bazel-bin/compiler/backend_logic
[[ -n $(find -L "$dir" -type f -name '*.oantt' -print -quit) ]]
find -L "$dir" -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum >"$D/logic.sha256"
simplify=compiler/backend/codegen/optimizing/passes/simplify
build answers --output_groups=own_proofs //compiler/resolve "//$simplify"
for path in compiler/resolve "$simplify"; do
    sha256sum "bazel-bin/$path/${path##*/}".{contracts,contracts.layouts,contracts.records,contracts.below,theorem,tests.theorem}
done >"$D/answers.sha256"
if [[ $1 == timed ]]; then
    python3 -B ../trial/report.py "$D/logic.log" "$D/answers.log" | tee "$D/coverage.txt"
else
    for key in compiler logic.sha256 answers.sha256; do cmp "$D/../timed/$key" "$D/$key"; done
    if grep -Eq '(^|[[:space:]])(attempt-v2|antt-time-v1|rattle-time-v1)([[:space:]]|$)' "$D/"*.log; then exit 1;fi
fi
df -h .
