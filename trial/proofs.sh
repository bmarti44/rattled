#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# proofs.sh compiler|test|kernels, the steps of the job `proofs` in .github/workflows/diff.yml. It proves the changed crate `prover`
# with the change's own compiler, as the workflow Tests does for a named target, and runs all tests of the theorem step. Then
# antt-core has both kernels check every file that this theorem rests on, with the options of rattle/verdict.sh. The theorem
# takes the contracts of the crates below as they are stated. Their own theorems aren't in this.
set -euo pipefail
umask 077
export LC_ALL=C
[[ $# == 1 && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ $(uname -sm) == 'Linux x86_64' && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
bash trial/same.sh
crate=compiler/proving/prover
out=$PWD/proofs-results
mkdir -p "$out"
if [[ $1 == compiler ]]; then
    [[ -n ${GH_TOKEN:-} && ! -e rattle/build ]]
    git rev-parse HEAD HEAD^ HEAD:rattle HEAD^:rattle HEAD:antt > "$out/inputs"
    tools/ci/get-compiler . trial
    key=$(tools/ci/compiler-inputs)
    echo "name=rattle-$key" >> "$GITHUB_OUTPUT"
    { echo "$key"; sha256sum rattle/build/rattle; } | tee -a "$out/inputs"
    exit
fi
[[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
if [[ $1 == test ]]; then
    git clean -ffdxq -e /proofs-results -e /rattle/build/rattle -e /rattle/build/antt
    chmod +x rattle/build/*
    [[ ! -e rattle/build/checked && ! -e rattle/build/run-steps ]] # nothing that an earlier run proved
    status=0
    tools/ci/measure.py part-1 tools/ci/tests.py 1 1 "//$crate:prover_test" //tests/prover:all || status=$?
    cp results-1-of-1.json part-1.json profile-*.gz "$out" || status=1
    exit "$status"
fi
[[ $1 == kernels ]]
python3 -I - <<'P'
import json
found = json.load(open("results-1-of-1.json"))
print(found)
assert {"//compiler/proving/prover:prover_test", "//tests/prover:threads_test"} <= found.keys(), "a named test is missing"
assert found["//compiler/proving/prover:prover_test"]["status"] == "PASSED", "the named proof hasn't passed"
P
cd rattle
bin=$(realpath bazel-bin) inputs=() # before a build that may turn this link elsewhere
bazelisk build --noshow_progress @antt_src//:antt-core || bazelisk build --noshow_progress @antt_src//:antt-core
core=$(bazelisk info execution_root)/$(bazelisk cquery --noshow_progress --output=files @antt_src//:antt-core)
[[ -x $core ]]
# In the order of bootstrap/recheck/caches.sh: each after those that it uses.
# shellcheck source=/dev/null # the checkout has it
source bootstrap/steps.sh
shopt -s nullglob
for it in "$bin"/bazel/checked_logic "$bin"/bazel/checked_linux_logic "$bin"/compiler/*logic; do
    if [[ -d $it ]]; then inputs+=("$it"); fi
done
for it in $(crates $crate); do
    own=$bin/${it%:*}/$(name "$it")
    steps=(contracts)
    [[ $it != "$crate" ]] || steps=(contracts theorem typing)
    for step in "${steps[@]}"; do
        [[ -d $own.$step.cache ]] || { echo "error: no $step of $it" >&2; exit 1; }
        inputs+=("$own.$step.cache")
    done
done
bazelisk shutdown
printf '%s\n' "${inputs[@]#"$bin"/}" | tee "$out/caches"
(cd "$bin" && find "${inputs[@]#"$bin"/}" -type f -name '*.oantt' -print0 | sort -z | xargs -0 sha256sum) > "$out/modules.sha256"
wc -l "$out/modules.sha256"
# shellcheck disable=SC2054 # the commas are in lists that antt-core takes
options=(-j "$(nproc)" --step-limit 400000000000 --memory-limit 256GiB --arena-nodes 4000000000
    --allow-native-ext nat,char,string --allow-axioms Prim.Axiom.ac,Prim.Axiom.lem)
status=0
# shellcheck disable=SC2016 # the inner shell expands it
(cd .. && tools/ci/measure.py kernels bash -c '"$@" > proofs-results/both 2> proofs-results/both.said' _ \
    "$core" --kernel both "${options[@]}" "${inputs[@]}") || status=$?
cp ../kernels.json "$out" || true
cat "$out/both.said"
echo "status $status" | tee -a "$out/both.said"
grep -xE 'kernel: (new|proved)|passed|checked: .*' "$out/both" || true
[[ $status == 0 && $(grep -xE 'kernel: (new|proved)|passed' "$out/both" | paste -sd,) == 'kernel: new,kernel: proved,passed' ]]
# What the theorem states and rests on. This only prints, so it decides nothing.
theorem=$(grep -rahoE "Rattle-prover-crate-link(\.piece'[0-9]+)?\.theorem" "$bin/$crate/prover.theorem.cache" | sort -u || true)
"$core" --kernel new "${options[@]}" --hashes --show "${theorem:-Rattle-prover-crate-link.theorem}" "${inputs[@]}" > "$out/shown" 2> "$out/shown.said" ||
    echo "the theorem isn't printed: status $?"
grep -E '^-- it rests on|axioms' "$out/shown" || true
