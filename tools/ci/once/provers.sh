#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
F=//tests/prover/files C=//tests/config
tests_of() { if [ "$1" = head ]; then echo $F:stale_test $F:builds_test $C:limits_test; else echo $F:stale_test $F:builds_test $C:limits_test $C:limits_run_test; fi; }
for round in base-1 head-1 head-2 base-2; do
  side ${round%-*}
  timed "build-$round" bazelisk build "${options[@]}" $(tests_of ${round%-*}) || exit 1
  for test in $(tests_of ${round%-*}); do timed "$round ${test##*:}" run_test $test; done
done
# The same tests with a compiler that notes what each step reads and makes
for round in base head; do
  side $round
  bazelisk build "${options[@]}" $(tests_of $round) > /dev/null 2>&1
  for test in $(tests_of $round); do
    path=${test#//} path=${path/://}
    script=$PWD/bazel-bin/$path.sh
    (
      cd "$script.runfiles/_main" || exit
      name=${path##*/}
      rm -rf /tmp/scratch && mkdir /tmp/scratch
      real=$(grep -o 'RATTLE=[^ ]*' "$script" | head -1 | cut -d= -f2)
      sed "s#RATTLE=[^ ]*#RATTLE=/tmp/once/record.sh#" "$script" > /tmp/noted.sh
      words=
      [ $name != limits_run_test ] || words=run
      REAL=$PWD/$real RECORD=$out/$round-$name.steps TEST_TMPDIR=/tmp/scratch sh /tmp/noted.sh $words > $out/$round-$name.said 2>&1
      echo "NOTED $round $name: status $?, $(wc -l < $out/$round-$name.steps) steps, $(sort -u $out/$round-$name.steps | wc -l) different ones: $(cut -d' ' -f3 $out/$round-$name.steps | sort | uniq -c | tr -s ' ' | tr '\n' ',')"
    )
  done
done
for name in stale_test builds_test limits_test; do
  if diff <(sort -u $out/base-$name.steps) <(sort -u $out/head-$name.steps) > $out/$name.diff; then echo "SAME set of steps, inputs, results: $name"; else echo "OTHER steps: $name"; head -20 $out/$name.diff | cut -c1-600; fi
  if diff <(grep -E '^[0-9]+ \S+ verdict ' $out/base-$name.steps | sort) <(grep -E '^[0-9]+ \S+ verdict ' $out/head-$name.steps | sort) > /dev/null; then echo "SAME verdicts, as often: $name"; else echo "OTHER number of verdicts: $name"; fi
done
diff <(sort -u $out/base-limits_run_test.steps) <(sort -u $out/head-limits_test.steps) > /dev/null && echo "SAME as limits_run_test"
side head
sed -i 's/own "$1" 99/own "$1" 9/' tests/prover/files/stale.sh
fails "stale: both theorems over one spec" "expected: one build" $F:stale_test
side head
sed -i "s/prove low 'pub fn status() -> u8 ensures { result ≡ 8 } { 8 }' lib/prove low 'pub fn status() -> u8 ensures { result ≡ 7 } { 7 }' lib/" tests/prover/files/builds.sh
fails "builds: both theorems of one build" "expected an error with: one build" $F:builds_test
side head
sed -i "s/'299 aborted/'299 returned 0/" tests/config/limits.sh
fails "limits: depth 299 accepted" "FAIL" $C:limits_test
side head
sed -i 's/^  exit_with 7 /  cp \/usr\/bin\/false dev.exe; exit_with 7 /' tests/config/limits.sh
fails "limits: a program with another status" "exited with 1 at depth" $C:limits_test
