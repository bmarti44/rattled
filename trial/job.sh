#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# One runner, the same compiler and fresh library outputs on each side.
set -euo pipefail
case $1 in
    full) flag=off; order=(options-on streams-off streams-on options-off); tools/ci/use-antt ;;
    base) flag=on; order=(options-off streams-on streams-off options-on) ;;
    *) exit 2 ;;
esac
root=$PWD
D=$root/times/$1
mkdir -p "$D"
cd rattle
lscpu | grep -E 'Model name|^CPU\(s\):' | tee "$D/host"
df -h .
sha256sum build/rattle >"$D/compiler"
fresh=$(mktemp -d "${RUNNER_TEMP:?}/variants.XXXXXXXX")
trap 'rm -rf -- "$fresh"' EXIT
build=(bazelisk --batch --output_base="$fresh")
common=(--noshow_progress --noshow_loading_progress --define=checked=off --define=variant_logic="$flag")
label=//tests/programs:variants_test
run() {
    local name=$1
    shift
    /usr/bin/time -f '%e %U %S %M %x' -o "$D/$name.time" \
        "${build[@]}" "$@" --profile="$D/$name.gz" "$label" >"$D/$name.log" 2>&1 ||
        { tail -80 "$D/$name.log"; exit 1; }
    tail -7 "$D/$name.log"
}
run build build "${common[@]}"
# Hash only the original build products. Test edits are made in private copies.
manifest() (
    cd bazel-bin/tests/made/standard
    for crate in core os access heap global alloc std; do
        sha256sum "$crate".{interface,codegen-interface,contracts,contracts.below,contracts.layouts,contracts.records,theorem,typing}
        for kind in contracts theorem; do
            folder=$crate.$kind.cache
            [[ -n $(find -L "$folder" -type f -name '*.oantt' -print -quit) ]]
            find -L "$folder" -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum
        done
    done
)
manifest >"$D/library"
if [[ $1 == base ]]; then
    for f in host compiler library; do cmp "$root/times/full/$f" "$D/$f"; done
fi
for name in "${order[@]}"; do
    program=${name%-*}
    timing=${name#*-}
    run "$name" test "${common[@]}" --cache_test_results=no --test_output=errors \
        --test_env=VARIANT_TIMES="$timing" --test_env=VARIANTS="$program"
    cp bazel-testlogs/tests/programs/variants_test/test.log "$D/$name.test"
    tail -8 "$D/$name.test"
done
manifest >"$D/after"
cmp "$D/library" "$D/after"
rm "$D/after"
python3 -B ../trial/report.py "$D"
df -h .
