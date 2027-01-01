#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# job.sh STEP [TARGET]: what .github/workflows/diff.yml does in this trial.
#
# If the line of RattleTarget were lost from the list that a compiler for ARM64 is built with, would a test notice? Each
# step does the same with the fault and without it. Every fault stays on the machine, and no compiler is kept.
#
#   scripts          what the workflow Check runs, on main
#   lists            the new test that names the libraries, with six faults, for all three targets
#   acquire          main's compiler for x86-64, from an earlier run
#   build TARGET     a compiler for that target that runs here, and one with the fault
#   run TARGET       the tests with both
#   accepted         all of refusals_test with main's compiler, as the branch has it
set -euo pipefail
[[ ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch && $(uname -sm) == 'Linux x86_64' ]]
root=$PWD out=$PWD/said work=${RUNNER_TEMP:?}/target-hash target=${2-}
main=998520a97e679bbea132ca67b7b2b6b7c84efe84
mkdir -p "$out" "$work"
bazel=(bazelisk test --noshow_progress --norun_validations --keep_going --cache_test_results=no --test_output=all)
names=//compiler/proving/logic-hashes/tests:libraries_test

mend() { git -C "$root" checkout -q -- rattle/bazel rattle/targets rattle/compiler; }

case $target in
  aarch64-macos) options=(--define=target=aarch64-macos --define=library=macos) ;;
  *) options=("--define=target=${target:-x86_64-linux}") ;;
esac

case $1 in
  scripts)
    cd main
    [[ $(git rev-parse HEAD) == "$main" ]]
    ./dev setup > /dev/null
    all() {
      local status n=0
      while read -r command; do
        status=0 n=$((n + 1))
        bash -c "$command" > "$out/scripts-$1-$n.log" 2>&1 < /dev/null || status=$?
        echo "$command: $status"
      done <<'END'
python3 -B tools/dev/check.py . --rules
rattle/bootstrap/check-steps.sh
python3 -B tools/dev/test_without_verdicts.py
python3 -B tools/dev/test_parts_on_arm64.py
python3 -B tools/dev/test_mac_compiler.py
python3 -B tools/dev/check_kept.py
cd rattle && bash compiler/lemmas_test.sh
tools/dev/run_tests.py
END
    }
    all control | tee "$out/scripts-control"
    python3 -B "$root/trial/plant.py" lost .
    all lost | tee "$out/scripts-lost"
    git diff --stat
    diff "$out/scripts-control" "$out/scripts-lost" && echo "None of them notices the fault" ;;

  lists)
    cd rattle
    wrong=
    for fault in none lost stated foreign swapping order merge; do
      [ $fault = none ] || python3 -B "$root/trial/plant.py" $fault "$root"
      for target in x86_64-linux aarch64-linux aarch64-macos; do
        status=0
        "${bazel[@]}" "--define=target=$target" "$names" > "$out/lists-$fault-$target.log" 2>&1 || status=$?
        case $fault-$target in
          none-* | lost-x86_64-linux | stated-x86_64-linux | merge-*-linux) expected=0 ;; # the fault changes nothing there
          *) expected=3 ;; # a test that fails, and no failed build
        esac
        echo "$fault $target: $status, expected $expected" | tee -a "$out/lists"
        [ $status = $expected ] || wrong=yes
      done
      mend
    done
    [ -z "$wrong" ] ;;

  acquire)
    cd main
    [[ $(git rev-parse HEAD) == "$main" ]]
    tools/ci/get-compiler . finished
    antt=$(tools/ci/compiler-inputs antt)
    tools/ci/earlier.py "antt-$antt" rattle/build antt || true
    mkdir -p "$root/rattle/build"
    install rattle/build/rattle "$root/rattle/build/rattle"
    if [ -f rattle/build/antt ]; then install rattle/build/antt "$root/rattle/build/antt"; fi
    cd "$root"
    sha256sum rattle/build/*
    tools/ci/use-antt ;;

  build)
    cd rattle
    build=(bazelisk build --noshow_progress --norun_validations "--define=target=$target")
    "${build[@]}" //compiler/cli/rattle:rattle_image
    install bazel-bin/compiler/cli/rattle/rattle_image build/image
    whole=//targets/aarch64-linux/tests:rattle.whole
    for which in control lost; do
      [ $which = control ] || python3 -B "$root/trial/plant.py" lost "$root"
      time "${build[@]}" "$whole"
      install bazel-bin/targets/aarch64-linux/tests/rattle.whole "$work/$which"
    done
    mend
    sha256sum "$work"/* | tee "$out/built-$target"
    python3 -IB "$root/trial/lists.py" "$work/control" "$work/lost" | tee -a "$out/built-$target" ;;

  run)
    cd rattle
    for which in lost control; do
      [ $which = control ] || python3 -B "$root/trial/plant.py" lost "$root"
      install "$work/$which" build/rattle
      status=0
      time "${bazel[@]}" "${options[@]}" "$names" //tests/prover:refusals_test //tests/prover:accepts_test \
        > "$out/run-$target-$which.log" 2>&1 || status=$?
      mend
      echo "== $target, $which: bazel exits with $status" | tee -a "$out/run-$target"
      grep -E '^//|^expected .* to fail with|^(comment|page): |^error: a compiler for' "$out/run-$target-$which.log" |
        tee -a "$out/run-$target" || true
    done ;;

  accepted)
    cd rattle
    time "${bazel[@]}" "$names" //tests/prover:refusals_test 2>&1 | tee "$out/accepted.log" ;;

  *) exit 2 ;;
esac
