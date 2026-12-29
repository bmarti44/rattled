#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
P=(//tests/programs/assuming:all //tests/dialect/macro_externs/... //tests/dialect/plain_extern:all //tests/ffi/...)
tests() { bazelisk query "tests(set(${P[*]})) except attr(tags, 'needs_loopback|needs_processor', set(${P[*]}))" 2>/dev/null | sort; }

foreign() { # SIDE ROUND
  side "$1"
  tests > $out/tests-"$1".txt
  bazelisk clean > /dev/null 2>&1
  timed "$2 build and test" bazelisk test "${options[@]}" --disk_cache= --keep_going --profile=$out/foreign-"$2".gz $(cat $out/tests-"$1".txt)
  grep -a "PASSED\|FAILED\|NO STATUS" $out/last.log | sed 's/ in [0-9.]*s//' | sort > $out/results-"$2".txt
  bazelisk cquery "${options[@]}" --output=files "kind('_hosted_binary|_conditional_binary', set(${P[*]}))" 2>/dev/null | sort -u | while read -r file; do
    [ ! -f "$file" ] || sha256sum "$file"
  done > $out/sums-"$2".txt
  bazelisk aquery "${options[@]}" --output=summary "deps(set($(tr '\n' ' ' < $out/tests-"$1".txt)))" > $out/actions-"$2".txt 2>/dev/null
  echo "ACTIONS $2: $(grep -aE '^[0-9]+ total|Rattle|Rustc|CppCompile' $out/actions-"$2".txt | tr -s ' ' | tr '\n' ',')"
}
foreign base base-1
foreign head head-1
foreign head head-2
foreign base base-2
cmp $out/tests-base.txt $out/tests-head.txt && echo "SAME tests: $(wc -l < $out/tests-head.txt)"
cmp $out/results-base-1.txt $out/results-head-1.txt && echo "SAME results: $(grep -c PASSED $out/results-head-1.txt) passed"
cmp -s $out/sums-base-1.txt $out/sums-base-2.txt && echo "the old rules give the same bytes twice"
if cmp $out/sums-base-1.txt $out/sums-head-1.txt; then echo "SAME files: $(wc -l < $out/sums-head-1.txt)"; else
  echo "OTHER files:"; diff $out/sums-base-1.txt $out/sums-head-1.txt | head -60
fi

side head
# Another type for a foreign function, which each twin has to refuse.
sed -i 's/safe fn total(numbers: &\[u32\]) -> u32;/safe fn total(numbers: \&[u32]) -> u64;/' tests/ffi/values/src/main.rt
git diff --stat
for twin in values values.baseline values.o3 values.o3_crates; do fails "a foreign function of another type, $twin" "main.rt|error" //tests/ffi/values:${twin}_test; done
side head
# Another foreign library, which each twin has to run.
sed -i 's/a\.x + b\.x, a\.y + b\.y/a.x - b.x, a.y - b.y/' tests/ffi/values/values.c
git diff | head -30
for twin in values values.baseline values.o3 values.o3_crates; do fails "another foreign library, $twin" "panicked|assert|error|FAILED" //tests/ffi/values:${twin}_test; done
side head
# With this contract the program isn't proved, and no twin may keep the old proof.
sed -i 's/ensures { result ≡ x % 256 \* 256 + x \/ 256 }/ensures { result ≡ x }/' tests/programs/assuming/src/main.rt
git diff --stat
for twin in assuming assuming.baseline assuming.o3; do fails "a contract with which the program isn't proved, $twin" "goal|not proved|isn't proved|antt" //tests/programs/assuming:${twin}_test; done
side head
# A twin of another crate.
sed -i 's/deps = \["\/\/tests\/programs\/assuming\/numbers"\]/deps = ["\/\/tests\/programs\/assuming\/numbers"] + (["\/\/library\/os"] if o3 else [])/' tests/programs/assuming/BUILD.bazel
fails "a twin with another dependency" "aren't the same crate" //tests/programs/assuming:assuming.o3_test
side head
echo END
