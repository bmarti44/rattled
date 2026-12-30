#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
mode=$1
D=$PWD/times/$mode
mkdir -p "$D"
if [ "$mode" = core ]; then tools/ci/use-antt; fi
cd rattle
lscpu | grep -E 'Model name|^CPU\(s\):'
df -h .
sha256sum build/rattle
base=(--noshow_progress --noshow_loading_progress --define=checked=off --norun_validations --define=proof_times=on)
case $mode in
 core|std) label=//library/$mode; out=library/$mode/$mode.theorem;;
 cli) label=//compiler/cli/rattle:rattle.crate; out=compiler/cli/rattle/rattle.crate.theorem;;
 facade)
    bazelisk test "${base[@]}" --test_output=errors --test_env=RATTLED_PROOF_TIMES=1 \
      //compiler/antt-facade:stacks_test //compiler/antt-facade:axioms_test //compiler/antt-facade:pieces_test //compiler/antt-facade:held_test 2>&1 | tee "$D/tests"
    exit 0;;
 *) exit 2;;
esac
/usr/bin/time -f 'elapsed %e user %U system %S' bazelisk build "${base[@]}" \
    --output_groups=own_proofs --profile="$D/profile.gz" "$label" > "$D/build.log" 2>&1 || { tail -100 "$D/build.log"; exit 1; }
tail -5 "$D/build.log"
test -s "bazel-bin/$out"
sha256sum "bazel-bin/$out" | tee "$D/hash"
python3 ../tools/ci/proof_times.py < "$D/build.log" |tee "$D/summary"
grep -m2 'coordinator-v1 ' "$D/build.log" || true
grep -c 'coordinator-v1 ' "$D/build.log" || true
grep -q 'theorem.assemble ' "$D/summary"
grep -q 'theorem.prove ' "$D/summary"
grep -q 'antt-time-v1 .* declaration ' "$D/build.log"
df -h .

