#!/usr/bin/env bash
# Order 15, its measurement: the tests of foreign programs before and after. faulty.sh has the planted faults.
BASE=61f1f51ee5dd845f891119f7f80e9bdd0f6c5d43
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

free -m; df -h / /mnt; echo END
