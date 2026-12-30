#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# One disposable Linux runner. The trial is one commit on the unmodified parent.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES
[[ $# == 1 && $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 ]]
here=$(dirname "$(realpath "$0")")
root=$PWD
rev=cccbba4b3e6e88d145f5d011c28282d1bad9674b
[[ $(git rev-parse HEAD^) == "$rev" && "$here" == "$root/trial" ]]
git diff --exit-code "$rev" -- rattle antt x86-model tools .cargo
git diff --exit-code "$rev" HEAD -- . ':(exclude)trial' ':(exclude).github/workflows/diff.yml'
git diff --exit-code HEAD -- trial .github/workflows/diff.yml
out=$root/times
case "$1" in
    acquire)
        [[ -n ${GH_TOKEN:-} && ! -e rattle/build ]]
        mkdir "$out" "$out/acquire"
        ;;
    measure)
        [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} && -s "$out/acquire/stage.sha256" ]]
        ;;
    *) exit 2 ;;
esac
check_inputs() {
    git rev-parse HEAD:rattle HEAD:antt HEAD:x86-model HEAD:tools/ci
    tools/ci/compiler-inputs
    tools/ci/compiler-inputs image
    tools/ci/compiler-inputs antt
}
check_inputs > "$out/$1.inputs"
diff -u - "$out/$1.inputs" <<'EXPECTED'
c60c9cf6a4c1d8ed081e7e691808b896169a31b8
aa8774a53ac16104758f873c30b958bdfce69b50
7f0de1c3c69fe0df2f627e39384811dbbd543d0b
510ae27eb9bb2ac4c15f62fb7f9da6eb187e2fbf
7ae58460ef6e10a2
c61b48b4441d8989
1542f34a94de25cc
EXPECTED
if [[ $1 == acquire ]]; then
    # LAST is mandatory. This forces a local stage 3 even if a finished compiler is available.
    dir=$out/acquire
    git rev-parse HEAD HEAD^ > "$dir/commits"
    sha256sum trial/* tools/ci/{get-compiler,compiler-inputs,measure.py} > "$dir/scripts.sha256"
    /usr/bin/time -o "$dir/acquire.time" -f %e,%U,%S,%M,%x \
        tools/ci/get-compiler . trial rattle-dcb64ea5484a4558 | tee "$dir/acquire.log"
    unset GH_TOKEN
    for stage in 2 3; do [[ $(grep -cx "Stage $stage" "$dir/acquire.log") == 1 ]]; done
    if [[ -d rattle/build/cargo/antt ]]; then echo rebuilt; else echo retained; fi > "$dir/image-mode"
    (
        cd rattle
        [[ $(<build/built-with) == rattle-dcb64ea5484a4558 ]]
        echo '164baff05148da225a38407a2ef39812867ad330f815450d315ae84e9ec4a6a2  build/last' | sha256sum -c -
        cmp build/stage3/rattle build/rattle
        sha256sum build/{last,rattle,built-with,inputs} build/stage3/{rattle,*.object,*.bodies} \
            build/stage2/{antt.shims,rattle.imports} build/kept/{inputs,image,antt,antt.shims,rattle.imports} \
            > "$dir/stage.sha256"
        if [[ -f build/antt ]]; then sha256sum build/antt >> "$dir/stage.sha256"; fi
    )
    exit
fi

sha256sum --check --quiet "$out/acquire/scripts.sha256"
(cd rattle && sha256sum --check --quiet "$out/acquire/stage.sha256")
cmp "$out/acquire.inputs" "$out/measure.inputs"
cp trial/reference.json "$out/"
lscpu > "$out/lscpu"
grep -E '^(MemTotal|SwapTotal)' /proc/meminfo > "$out/memory"
df -h . > "$out/disk-start"
work=$(mktemp -d "${RUNNER_TEMP:?}/mixed.XXXXXXXX")
[[ "$work/" != "$root/"* && "$work" =~ ^[A-Za-z0-9_./-]+$ ]]
cleanup() {
    find -P "$work" -type d -exec chmod u+rwx {} + || :
    rm -rf -- "$work"
}
trap cleanup EXIT
tools/ci/compiler-inputs image | cmp - rattle/build/inputs
git archive "$rev" -- rattle antt x86-model | tar -xf - -C "$work"
source_manifest() (
    cd "$work"
    find rattle antt x86-model \
        \( -path rattle/build -o -path 'rattle/bazel-*' \) -prune -o \
        -type f -print0 | sort -z | xargs -0 sha256sum
    find rattle antt x86-model \
        \( -path rattle/build -o -path 'rattle/bazel-*' \) -prune -o \
        -type l -printf 'link %p -> %l\n' | sort
)
source_manifest > "$work/source-manifest"
sha256sum < "$work/source-manifest" > "$out/source-manifest.sha256"
cd "$root/rattle"
[[ $(<build/built-with) == rattle-dcb64ea5484a4558 ]]
echo '164baff05148da225a38407a2ef39812867ad330f815450d315ae84e9ec4a6a2  build/last' | sha256sum -c -
image=build/cargo/x86_64-unknown-linux-musl/release/image
cmp build/stage3/rattle build/rattle
cmp build/inputs build/kept/inputs
cmp build/stage2/antt.shims build/kept/antt.shims
cmp build/stage2/rattle.imports build/kept/rattle.imports
cmp "$image" build/kept/image
sha256sum build/stage3/*.{object,bodies} build/stage3/rattle build/last build/stage2/{antt.shims,rattle.imports} \
    "$image" compiler/cli/rattle/profile.txt bootstrap/steps.sh > "$out/frozen.sha256"
mkdir "$work/rattle/build"
cp --parents --reflink=auto build/stage3/*.{object,bodies} build/stage3/rattle build/last build/stage2/{antt.shims,rattle.imports} \
    "$image" "$work/rattle/"
cd "$work/rattle"
sha256sum --check --quiet "$out/frozen.sha256"
for part in A B repeat; do
    bash "$here/stage.sh" "$out/$part" "$part"
    cmp "$out/A/bodies.sha256" "$out/$part/bodies.sha256"
    "build/$part/rattle" --version > "$out/$part/version"
    cmp "$out/A/version" "$out/$part/version"
    case "$part" in
        A)
            cmp build/stage3/rattle build/A/rattle
            (cd build/stage3 && sha256sum --check --quiet "$out/A/objects.sha256" "$out/A/bodies.sha256")
            ;;
        B)
            if cmp -s build/A/rattle build/B/rattle; then echo 'identical hosts' >&2; exit 1; fi
            for unit in heap base proof_terms statements types; do
                if cmp -s "build/A/$unit.object" "build/B/$unit.object"; then echo "unchanged $unit" >&2; exit 1; fi
            done
            ;;
        repeat)
            cmp build/B/rattle build/repeat/rattle
            cmp "$out/B/objects.sha256" "$out/repeat/objects.sha256"
            ;;
    esac
done
sha256sum --check --quiet "$out/frozen.sha256"
for binary in "$image" build/{A,B}/rattle; do
    readelf --notes "$binary" | awk '/Build ID:/ {print $3}' >"$work/id"
    [[ $(wc -l < "$work/id") == 1 && $(<"$work/id") =~ ^[a-f0-9]{40}$ ]]
    cat "$work/id" >> "$out/build-ids"
done
[[ $(sort -u "$out/build-ids" | wc -l) == 1 ]]
# The stock login may have a repository cache. Action outputs always start empty.
common=(--keep_going --lockfile_mode=error --repo_contents_cache= --disk_cache= --remote_cache= --incompatible_strict_action_env
    --sandbox_default_allow_network=false --jobs=4 --@rules_rust//rust/toolchain/channel=nightly
    --//bazel:rattle=//:bootstrapped --define=checked=off --define=proof_times=on
    --noshow_loading_progress --noshow_progress --experimental_ui_max_stdouterr_bytes=33554432)
if [[ -f "$root/rattle/build/antt" ]]; then
    install -m700 "$root/rattle/build/antt" build/antt
    common+=(--//bazel:antt=//:build/antt)
fi
python3 -IB "$here/audit.py" stages "$out"
targets=(
    //compiler/backend/codegen/optimizing/passes/simplify:simplify
    //compiler/proving/proof-terms:proof_terms
    //compiler/resolve:resolve
    //compiler/types:types
)
printf '%s\n' "${targets[@]}" > "$out/targets"
for arm in A B; do
    dir=$out/$arm
    base=$work/base-$arm
    [[ ! -e "$base" ]]
    source_manifest | cmp - "$work/source-manifest"
    install -m 700 "build/$arm/rattle" build/rattle
    if [[ -f build/antt ]]; then cmp build/antt "$root/rattle/build/antt"; fi
    bazel=(bazelisk --ignore_all_rc_files --batch --output_base="$base")
    grep -E '^(pswpin|pswpout|oom_kill) ' /proc/vmstat > "$dir/pressure"
    python3 -IB "$root/tools/ci/measure.py" "$dir/host" \
        python3 -IB "$here/observe.py" "$dir/cpu.json" /usr/bin/time -o "$dir/build.time" -f %e,%U,%S,%M,%x \
        "${bazel[@]}" build "${common[@]}" --output_groups=own_proofs \
        --profile="$dir/profile.gz" "${targets[@]}" \
        > "$dir/build.log" 2>&1 || { tail -60 "$dir/build.log"; exit 1; }
    grep -E '^(pswpin|pswpout|oom_kill) ' /proc/vmstat >> "$dir/pressure"
    [[ $(realpath bazel-bin) == "$base/execroot/"* ]]
    cmp bazel-bin/rattle "build/$arm/rattle"
    python3 -IB "$root/trial/theorem_times.py" "$dir/profile.gz" --proofs "$dir/proofs-sampled.json.gz" | tee "$dir/ranked.txt"
    python3 -IB "$here/audit.py" files "$dir" bazel-bin "$work/retained"
    python3 -IB "$root/tools/ci/measure.py" "$dir/control" /usr/bin/time \
        -o "$dir/tests.time" -f %e,%U,%S,%M,%x "${bazel[@]}" test "${common[@]}" \
        --test_timeout=600,1800,10800,14400 --test_output=errors --nocache_test_results --runs_per_test=1 --flaky_test_attempts=1 \
        --build_event_json_file="$dir/events" //tests/prover:cutoff_test //tests/prover/axioms:refusals_test \
        > "$dir/tests.log" 2>&1 || { tail -60 "$dir/tests.log"; exit 1; }
    cmp bazel-bin/rattle "build/$arm/rattle"
    cmp build/rattle "build/$arm/rattle"
    if [[ -f build/antt ]]; then cmp build/antt "$root/rattle/build/antt"; fi
    source_manifest | cmp - "$work/source-manifest"
    python3 -IB "$here/audit.py" arm "$dir" | tee "$dir/metrics.json"
    df -h . > "$dir/disk"
    find -P "$base" -type d -exec chmod u+rwx {} +
    rm -rf -- "$base"
done
sha256sum --check --quiet "$out/frozen.sha256"
(cd "$root/rattle" && sha256sum --check --quiet "$out/acquire/stage.sha256")
(cd "$root" && sha256sum --check --quiet "$out/acquire/scripts.sha256")
python3 -IB "$here/audit.py" compare "$out" | tee "$out/comparison.json"
