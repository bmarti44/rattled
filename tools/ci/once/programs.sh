#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
Q=//compiler/backend/passes/quick-specialize/tests/declared:specialized_declared
R=//compiler/backend/build/tests/executables/retries:backend_retries
L=//compiler/backend/build/tests/executables/library:library_runs
P=(//tests/dialect/messages:all //tests/programs/reports:all //compiler/backend/tests/exposed:all)

# Order 7. What each program writes is kept, to compare.
seven() {
  local round=$1 target
  side "${round%-*}"
  timed "build-$round" bazelisk build "${options[@]}" ${Q}_test ${R}_test $L || exit 1
  for target in $Q $R; do
    timed "$round ${target##*:}_test" run_test ${target}_test
  done
  for target in $Q $R $L; do
    local folder=$out/$round/${target##*:} path=${target#//}
    local program=$PWD/bazel-bin/${path/:/\/}
    mkdir -p "$folder"
    cd "${path%:*}" && timed "$round alone ${target##*:}" "$program" "$folder"
    cd "$repo/rattle"
    cp $out/last.log "$folder.said"
    (cd "$folder" && find . -type f -exec sha256sum {} + | sort -k2 > "$folder.sums")
    rm -rf "$folder"
  done
}
for round in base-1 head-1 head-2 base-2; do seven $round; done
for name in specialized_declared backend_retries library_runs; do
  for kind in sums said; do
    cmp $out/base-1/$name.$kind $out/head-1/$name.$kind && echo "SAME $name.$kind: $(wc -l < $out/head-1/$name.$kind) lines"
  done
done
side head
W=compiler/driver/tests/programs/src/written.rt
sed -i 's/^const PROGRAMS: \[(&str, &str, &\[&str\]); 10\]/const PROGRAMS: [(\&str, \&str, \&[\&str]); 9]/; /("queue", "queue\/app"/d' $W
fails "no queue" "it compiles|panicked" ${Q}_test
side head
sed -i 's/^const PROGRAMS: \[(&str, &str, &\[&str\]); 10\]/const PROGRAMS: [(\&str, \&str, \&[\&str]); 9]/; /("counter", "counter"/d' $W
fails "no counter" "it compiles|panicked" ${R}_test

# Order 9
nine() {
  side "$1"
  timed "nine-$1" bazelisk test "${options[@]}" --profile=$out/nine-$1.gz --build_event_json_file=$out/nine-$1.json "${P[@]}"
  bazelisk build "${options[@]}" --output_groups=+verdict,+listed,+mir "${P[@]}" > $out/groups-$1.log 2>&1 || tail -30 $out/groups-$1.log
  for name in tests/dialect/messages/messages tests/programs/reports/reports compiler/backend/tests/exposed/exposed; do
    for file in bazel-bin/$name{,.o3,.baseline}; do [ ! -f $file ] || sha256sum $file; done
  done > $out/nine-$1.sums
  bazelisk aquery "${options[@]}" --output=text "mnemonic('Rattle.*', $(IFS=+; echo "${P[*]}"))" 2>/dev/null | grep -E '^action|Mnemonic' > $out/nine-$1.actions
  echo "ACTIONS $1:" $(grep Mnemonic $out/nine-$1.actions | sort | uniq -c | tr -s ' ' | tr '\n' ',')
  grep -a "PASSED\|FAILED" $out/last.log | sort
}
nine base
nine head
cmp $out/nine-base.sums $out/nine-head.sums && echo "SAME executables:" && cat $out/nine-head.sums
sed -i '0,/deps = \["\/\/library\/std"\]/s//deps = ["\/\/library\/std", "\/\/library\/os"]/' tests/dialect/messages/BUILD.bazel
fails "another dependency" "aren't the same crate" //tests/dialect/messages:messages_test
side head
printf 'fn main() -> u8 { 1 }\n' > tests/programs/reports/src/main.rt
fails "another program" "reports" //tests/programs/reports:reports_test
side head
sleep 1
