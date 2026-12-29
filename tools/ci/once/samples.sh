#!/usr/bin/env bash
# Order 10, against order 7: every test that uses the samples.
source "$(dirname "$0")/common.sh"
X=compiler/backend/build/tests/executables S=compiler/backend/passes/quick-specialize/tests
programs=($X/sizes:optimized_sizes $X/floor:optimized_floor $X/runs:optimized_runs $X/larger:larger_runs $X/fixed:fixed_runs
  $X/copies:optimized_copies $X/beside:optimized_beside $X/retries:backend_retries $X/reached:reached_runs $X/library:library_runs
  $S/declared:specialized_declared $S/apart:specialized_apart $S/locals:specialized_locals $S/stack:specialized_stack
  $S/cold:specialized_cold $S/corpus:specialized_floor compiler/backend/codegen/quick/tests/fetches:flat_fetches)
tests=()
for path in "${programs[@]}"; do [ $path = $X/library:library_runs ] || tests+=("//${path}_test"); done
W=compiler/driver/tests/programs/src/written.rt
BASE=5eb747bb80df386d54f20964a95cbe248162a40a HEAD_=4b358b2519d69efd4217e3840a2d4542c3c29f63
side head
timed "tests" bazelisk test "${options[@]}" --keep_going "${tests[@]}" //$X/library:library_runs
grep -a "PASSED\|FAILED" $out/last.log | sort

standin() { sed -i 's/samples(&LARGER, Host::Real, pool)/samples(\&LARGER, Host::StandIn, pool)/' $W; git diff --stat $W; }
side base; standin
fails "before order 10: a stand-in for std" "of 5 crates" //$X/larger:larger_runs_test
side head; standin
fails "a stand-in for std" "of 5 crates" //$X/larger:larger_runs_test
side head
sed -i 's/samples(&FIXED, Host::StandIn, pool)/samples(\&FIXED, Host::Real, pool)/' $W; git diff --stat $W
fails "the real std for the fixed programs" "false|built" //$X/floor:optimized_floor_test
side head
sed -i '/^fn copy_of/,/^}/s/bodies.functions().to_vec()/bodies.functions()[1..].to_vec()/' $W; git diff --stat $W
fails "a copy of the library that lacks a function" "false|panicked|it compiles|built" //$X/sizes:optimized_sizes_test
side head
sed -i 's/direct(below, uses_std, &crates)/direct(below, false, \&crates)/' $W; git diff --stat $W
fails "an app that doesn't get std" "panicked|false|built|it compiles" //$X/runs:optimized_runs_test
side head
echo END
