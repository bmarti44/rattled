#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Isolate the generating compiler on a single standard runner. The final x64 series varies three answers on B.
set -euo pipefail
root=$PWD
A=afb2e1e40fac66827585d398d6d8a6ca4bd8d2c8
B=6a36081c96e56ea9381b63dfff9e490b7a2c8fc6
C=7239fbfd579ec51419fdb270205915e117827332
E=f63e6366addc5daa401240f8f009bf3c8cda33b9
area=${RUNNER_TEMP:?}/return-order
[[ $(git rev-parse HEAD^^) == "$E" && $(git rev-parse "$E^") == "$C" && $(git rev-parse "$C^") == "$B" && $(git rev-parse "$B^^") == "$A" ]]
paths=(rattle/compiler/backend/codegen/baseline/proofs/Answers/{Frame,Long,Scopes/Table}.antt)
diff -u <(printf '%s\n' "${paths[@]}" | LC_ALL=C sort) <(git diff --name-only "$B" "$C")
checks=(rattle/tests/config/checked.sh tools/dev/test_target_proofs.py)
diff -u <(printf '%s\n' "${checks[@]}" | LC_ALL=C sort) <(git diff --name-only "$C" "$E")
git restore --source="$B" -- "${paths[@]}" "${checks[@]}"
git diff --exit-code "$B" -- rattle antt tools x86-model
case "$1" in
    compilers)
        mkdir -m 700 "$area"
        mkdir -p times/compilers
        for arm in A B; do
            base=$area/source-$arm
            info=$root/times/compilers/$arm
            mkdir "$info"
            git worktree add -q --detach "$base" "${!arm}"
            (
                cd "$base"
                [[ $(git rev-parse HEAD) == "${!arm}" ]]
                tools/ci/compiler-inputs >"$info/inputs"
                tools/ci/get-compiler . trial rattle-dcb64ea5484a4558
                [[ $(<rattle/build/built-with) == rattle-dcb64ea5484a4558 ]]
                echo "164baff05148da225a38407a2ef39812867ad330f815450d315ae84e9ec4a6a2  rattle/build/last" | sha256sum -c -
                tools/ci/compiler-inputs image > "$info/image-inputs"
                tools/ci/compiler-inputs antt > "$info/antt-inputs"
                sha256sum rattle/build/rattle >"$info/compiler"
                install -m 700 rattle/build/rattle "$area/compiler-$arm"
                if [[ -f rattle/build/built-with ]];then cp rattle/build/built-with "$info/";fi
                if [[ -f rattle/build/antt ]];then
                    sha256sum rattle/build/antt >"$info/antt"
                    if [[ $arm == B ]];then install -m 700 rattle/build/antt "$area/antt";fi
                fi
            )
            git worktree remove --force "$base"
        done
        if cmp -s "$area/compiler-A" "$area/compiler-B";then echo "unchanged compiler";exit 1;fi
        for f in built-with image-inputs antt-inputs;do cmp "times/compilers/A/$f" "times/compilers/B/$f";done
        mkdir -p rattle/build
        if [[ -f "$area/antt" ]];then install -m700 "$area/antt" rattle/build/antt;fi
        tools/ci/use-antt
        git rev-parse "$B:rattle" >times/compilers/test-tree
        df -h .
        exit
        ;;
    treatment|diagnostics|x64) arm=B ;;
    control) arm=A ;;
    *) exit 2 ;;
esac
[[ -z ${GH_TOKEN:-} ]]
D=$root/times/$1
mkdir "$D"
install -m700 "$area/compiler-$arm" rattle/build/rattle
sha256sum -c "$root/times/compilers/$arm/compiler"
cd rattle
lscpu | grep -E 'Model name|^CPU\(s\):' | tee "$D/cpu"
df -h .
sha256sum build/rattle >"$D/compiler"
fresh=$(mktemp -d "$area/run.XXXXXXXX")
cleanup() {
    find -P "$fresh" -type d -exec chmod u+rwx {} + || :
    rm -rf -- "$fresh"
}
trap cleanup EXIT
bazel=(bazelisk --batch --output_base="$fresh")
common=(--noshow_loading_progress --noshow_progress --define=checked=off --define=proof_times=off)
if [[ $1 == x64 ]];then
    # Only this experiment shares dependencies. Recheck every x64 theorem after each edit.
    x64=compiler/backend/codegen/baseline
    files=("$x64"/proofs/Answers/{Frame,Long,Scopes/Table}.antt)
    base=bazel-bin/$x64/x64_backend
    proof_digests() {
        local result=$D/$1
        sha256sum "${files[@]}" >"$result/sources"
        sha256sum "$base".{contracts,contracts.below,contracts.layouts,contracts.records} >"$result/interfaces"
        sha256sum "$base".{theorem,typing} >"$result/proofs"
    }
    for pass in start written restored written2 restored2;do
        case $pass in
            written*) git -C "$root" restore --source="$C" -- "${paths[@]}" ;;
            restored*) git -C "$root" restore --source="$B" -- "${paths[@]}" ;;
        esac
        folder=$D/$pass
        mkdir "$folder"
        python3 -IB ../tools/ci/measure.py "$folder/build" /usr/bin/time -f 'PROOF elapsed %e user %U system %S maxRSS %M' \
            "${bazel[@]}" build "${common[@]}" --output_groups=crate_theorem \
            --profile="$folder/profile.gz" "//$x64:x64_backend" >"$folder/job.log" 2>&1 || { tail -52 "$folder/job.log";exit 1; }
        proof_digests "$pass"
        cmp "$folder/interfaces" "$D/start/interfaces"
        cmp build/rattle "$area/compiler-B"
        python3 -IB ../trial/repeat.py "$folder"
        tail -1 "$folder/job.log"
    done
    for part in sources proofs;do
        cmp "$D/start/$part" "$D/restored/$part"
        cmp "$D/start/$part" "$D/restored2/$part"
        cmp "$D/written/$part" "$D/written2/$part"
    done
    if cmp -s "$D/written/sources" "$D/start/sources";then exit 1;fi
    git -C "$root" diff --exit-code "$B" -- rattle antt tools x86-model
    exit
fi

if [[ $1 == diagnostics ]];then
    git -C "$root" restore --source="$E" -- "${checks[@]}"
    tests=(//tests/config:checked_test //tests/prover:advice_test //tests/prover:refusals_test //tests/prover:refused_records_test
           //tests/prover/axioms:refusals_test //tests/prover:clauses_test //tests/prover:collisions_test)
    "${bazel[@]}" test "${common[@]}" --test_output=errors --cache_test_results=no \
        --profile="$D/profile.gz" "${tests[@]}" >"$D/job.log" 2>&1 || { tail -80 "$D/job.log";exit 1; }
    tail -16 "$D/job.log"
    exit
fi
labels=(
    //compiler/proving/proof-terms:proof_terms
    //compiler/proving/prover:prover
    //compiler/backend/codegen/baseline:x64_backend
    //compiler/elaborate:elaborate
    //compiler/types:types
    //compiler/typeck:typeck
    //compiler/resolve:resolve
    //compiler/backend/codegen/optimizing/passes/simplify:simplify
    //library/core:core
    //library/std:std
)
printf '%s\n' "${labels[@]}" >"$D/targets"
python3 -IB ../tools/ci/measure.py "$D/build" /usr/bin/time -f 'BUILD elapsed %e user %U system %S maxRSS %M' \
    "${bazel[@]}" build "${common[@]}" --output_groups=own_proofs --profile="$D/profile.gz" \
    "${labels[@]}" >"$D/job.log" 2>&1 || { tail -85 "$D/job.log"; exit 1; }
tail -8 "$D/job.log"
python3 -IB ../trial/verify.py "$D"
for label in "${labels[@]}"; do
    path=${label#//}
    file=bazel-bin/${path/:/\/}
    test -s "$file.theorem" || { echo "no theorem of $file";exit 1; }
    # No test functions produces an empty marker. verify.py checks that the prover ran.
    test -f "$file.tests.theorem" || { echo "missing test check on $file";exit 1; }
    sha256sum "$file".{contracts,contracts.layouts,contracts.records,contracts.below} >>"$D/interfaces"
    sha256sum "$file".{theorem,tests.theorem,typing} >>"$D/theorems"
    wc -c "$file".{contracts,contracts.layouts,contracts.records,contracts.below,theorem,tests.theorem,typing} >>"$D/sizes"
done
cmp build/rattle "$area/compiler-$arm"
if [[ $arm == A ]];then
    for name in cpu targets;do cmp "$root/times/treatment/$name" "$D/$name";done
    for name in interfaces theorems sizes; do
        diff -u "$root/times/treatment/$name" "$D/$name" >"$D/delta-$name" || [[ $? == 1 ]]
    done
fi
df -h .
