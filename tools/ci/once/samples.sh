#!/usr/bin/env bash
# Order 10, against order 7: every test that uses the samples.
BASE=00ff42794bd5eb3f3b86833a2cebda2beab94481
source "$(dirname "$0")/common.sh"
X=compiler/backend/build/tests/executables S=compiler/backend/passes/quick-specialize/tests
programs=($X/sizes:optimized_sizes $X/floor:optimized_floor $X/runs:optimized_runs $X/larger:larger_runs $X/fixed:fixed_runs
  $X/copies:optimized_copies $X/beside:optimized_beside $X/retries:backend_retries $X/reached:reached_runs $X/library:library_runs
  $S/declared:specialized_declared $S/apart:specialized_apart $S/locals:specialized_locals $S/stack:specialized_stack
  $S/cold:specialized_cold $S/corpus:specialized_floor compiler/backend/codegen/quick/tests/fetches:flat_fetches)
once() {
  local round=$1 path program folder tests=()
  side "${round%-*}"
  for path in "${programs[@]}"; do [ $path = $X/library:library_runs ] || tests+=("//${path}_test"); done
  timed "build-$round" bazelisk build "${options[@]}" "${tests[@]}" //$X/library:library_runs || exit 1
  for path in "${programs[@]}"; do
    program=$PWD/bazel-bin/${path/:/\/} folder=/tmp/written/${path##*:}
    rm -rf "$folder" && mkdir -p "$folder" $out/$round
    cd "${path%:*}"
    timed "$round ${path##*:}" /usr/bin/time -f "MEMORY %M KiB" -o /tmp/memory "$program" "$folder"
    sed "s/^/$round ${path##*:} /" /tmp/memory
    cp $out/last.log $out/$round/${path##*:}.said
    cd "$repo/rattle"
    (cd "$folder" && find . -type f -exec sha256sum {} + | sort -k2) > $out/$round/${path##*:}.sums
    rm -rf "$folder"
  done
}
for round in base-1 head-1 head-2 base-2; do once $round; done
for path in "${programs[@]}"; do
  name=${path##*:}
  for kind in sums said; do
    if cmp -s $out/base-1/$name.$kind $out/head-1/$name.$kind; then echo "SAME $name.$kind: $(wc -l < $out/head-1/$name.$kind) lines"; else echo "OTHER $name.$kind"; diff $out/base-1/$name.$kind $out/head-1/$name.$kind | head -10 | cut -c1-300; fi
  done
done
side head
timed "tests" bazelisk test "${options[@]}" $(for path in "${programs[@]}"; do [ $path = $X/library:library_runs ] || echo "//${path}_test"; done)
grep -a "PASSED\|FAILED" $out/last.log | sort
# A stand-in for `std` in the place of the real one
sed -i 's/samples(&LARGER, Host::Real, pool)/samples(\&LARGER, Host::StandIn, pool)/' compiler/driver/tests/programs/src/written.rt
git diff --stat
fails "a stand-in for std" "larger_runs|Exit|ended" //$X/larger:larger_runs_test
side head
