#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# One disposable runner. No compiler, caches, checked modules or kernel answers leave it.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR ANTT_RECORD RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES ANTT TIME LLVM_PROFILE_FILE
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS MODULE_FILES ENGINE_REPLAY ENGINE_WRITE
[[ ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ ${GITHUB_REF:?} == refs/heads/trial/engine-profile && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 ]]
root=$PWD work=${RUNNER_TEMP:?}/engine-profile out=$PWD/times
[[ $work =~ ^/[A-Za-z0-9_./-]+$ && "$work/" != "$root/"* ]]
before=51d203163d8ddfee8e1acf7bab4550d4b9fff04a
code=858577939b4e39d69cf86a07486a773333bdd9dd
musl=x86_64-unknown-linux-musl
host=x86_64-unknown-linux-gnu
pages=$(git rev-parse HEAD^)
[[ $(git rev-parse "$pages^") == "$code" ]]
diff -u <(printf '%s\n' rattle/bootstrap/image/allocator{.rs,/tests.rs}) <(git diff --name-only "$code" "$pages")
git diff --exit-code --quiet HEAD --
prof() { "$(cd "$root/antt" && rustc --print target-libdir)/../bin/llvm-profdata" "$@"; }
cost() { /usr/bin/time -o "$out/$1.time" -f %e,%U,%S,%M,%R,%F,%w,%c,%I,%O,%x "${@:2}"; }

# Keep build-script flags and the existing LLVM, overflow and appendvec checks.
# Every image has its own genuine linker build ID. Nothing in this job edits it.
flags() {
    case $1 in
        A) ;;
        train*) printf '%s\n' "-Cprofile-generate=$work/unmeasured" ;;
        B|Bcopy) printf '%s\n' "-Cprofile-use=$work/fresh.profdata" -Cllvm-args=-pgso=false ;;
        C) printf '%s\n' "-Cprofile-use=$work/old.profdata" -Cllvm-args=-pgso=false ;;
        D) flags B; printf '%s\n' -Ctarget-cpu=x86-64-v3 ;;
        E) flags D ;;
        *) exit 2 ;;
    esac
}

# Private archive with a client-side recording switch shared by every image.
# The generated stage 2 inputs and all compiler objects outside the image are fixed.
make_image() (
    local arm=$1 rev=$2
    local dir=$work/$arm src=$work/$arm/src
    mkdir -p "$src/rattle/build/stage2"
    git archive "$rev" antt rattle/bootstrap/image rattle/bootstrap/image.sh rattle/bootstrap/for-musl.sh \
        rattle/bazel/rust.bzl rattle/compiler/antt-facade/src rattle/third_party/llvm-libc/bootstrap/image |
        tar xf - -C "$src"
    python3 -IB trial/install.py "$src"
    cp rattle/build/stage2/{antt.shims,rattle.imports} "$src/rattle/build/stage2/"
    flags "$arm" > "$dir/options"
    cp "$dir/options" "$out/$arm.options"
    # Limit additional flags to target crates. In particular, never instrument a build script.
    cat > "$dir/wrapper" <<'END'
#!/bin/bash
set -euo pipefail
here=$(dirname "$0")
if [[ " $* " == *" --target x86_64-unknown-linux-musl "* ]]; then
    mapfile -t opts < "$here/options"
    set -- "$@" "${opts[@]}"
fi
exec "$here/src/rattle/bootstrap/for-musl.sh" "$@"
END
    chmod +x "$dir/wrapper"
    cd "$src/rattle"
    # shellcheck disable=SC2016
    cost "image-$arm" bash -euo pipefail -c 'source bootstrap/image.sh
        export RUSTC_WRAPPER=$1 CARGO_TARGET_DIR=$2 JOBS=4
        build_image' - "$dir/wrapper" "$dir/target" > "$dir/build.log" 2>&1 ||
        { tail -50 "$dir/build.log"; exit 1; }
    mv "$dir/target/$musl/release/image" "$dir/image"
    grep -Eic 'mismatch|out of date|hash conflict' "$dir/build.log" > "$out/$arm.mismatches" || true
    cd "$root/rattle"
    # shellcheck source=/dev/null
    source bootstrap/steps.sh
    mkdir "build/$arm"
    ln build/stage3/*.object "build/$arm/"
    link build/last "build/$arm" rattle --image "$dir/image"
    mv "build/$arm/rattle" "$dir/rattle"
    "$dir/rattle" --version > "$out/$arm.version"
    cmp "$out/stock.version" "$out/$arm.version"
    sha256sum "$dir/image" "$dir/rattle" > "$out/$arm.sha256"
    stat -c '%s %n' "$dir/image" "$dir/rattle" > "$out/$arm.sizes"
    readelf -n "$dir/image" > "$dir/notes"
    grep 'Build ID:' "$dir/notes" > "$out/$arm.build-id"
    readelf -n "$dir/rattle" > "$dir/linked-notes"
    grep 'Build ID:' "$dir/linked-notes" > "$out/$arm.linked-id"
    rm -rf -- "$dir/target" "$src"
)

# The second kernel runs in the checker, separately from the musl compiler image.
# Only the three elaborator changes distinguish the old revision. The checker has
# no dependency on those crates. Use the same training corpus with both revisions.
make_core() (
    local arm=$1
    local dir=$work/$arm
    cd "$root/antt"
    local extra
    extra=$(flags "$arm" | paste -sd' ')
    export RUSTFLAGS
    RUSTFLAGS="$(grep -o -- '-C[^"]*' ../rattle/bazel/rust.bzl | xargs) $extra"
    cost "core-$arm" cargo build --locked --offline --release --jobs 4 --target-dir "$dir/core-build" \
        --target "$host" --bin antt-core -p antt-core > "$dir/core.log" 2>&1 ||
        { tail -40 "$dir/core.log"; exit 1; }
    mv "$dir/core-build/$host/release/antt-core" "$dir/core"
    sha256sum "$dir/core" >> "$out/$arm.sha256"
    rm -rf -- "$dir/core-build"
)

bazel() {
    local command=$1
    shift
    bazelisk --ignore_all_rc_files --batch "--output_base=$work/bazel" "$command" \
        --lockfile_mode=error --repo_contents_cache= --disk_cache= --remote_cache= --incompatible_strict_action_env \
        --sandbox_default_allow_network=false --jobs=4 --@rules_rust//rust/toolchain/channel=nightly \
        --//bazel:rattle=//:bootstrapped --define=checked=off --noshow_loading_progress --noshow_progress \
        --experimental_ui_max_stdouterr_bytes=33554432 "$@"
}

install_arm() {
    install -m 700 "$work/$1/rattle" rattle/build/next
    mv -T rattle/build/next rattle/build/rattle
}

drop_base() {
    [[ -d $work/bazel && ! -L $work/bazel && $(realpath "$work/bazel") == "$work/bazel" ]]
    find -P "$work/bazel" -type d -exec chmod u+rwx {} +
    rm -rf -- "$work/bazel"
}

prepare() (
    local arm=$1 extra='' targets=(//tests/programs/reports:reports //library/core:core)
    [[ ! -e $work/bazel ]]
    install_arm "$arm"
    cd rattle
    if [[ $arm == train* ]]; then
        targets+=(//library/std:std)
        extra=' //library/std:std'
    fi
    bazel build --output_groups=verdict,crate_theorem "${targets[@]}"
    cmp bazel-bin/rattle "$work/$arm/rattle"
    bazel aquery --output=jsonproto \
        "mnemonic(\"Rattle(Logic|Contracts|Theorem|Verdict)\", set(//bazel:checked_logic //library/core:core //tests/programs/reports:reports$extra))" \
        > "$work/actions.json"
)

# Read every folder named by the actual verdict. Use the same limits as verdict.sh.
# This fixture requires no additional axioms.
recheck() (
    local arm=$1 turn=$2 report=$3 checker=$4 jobs=4
    cd "$work/bazel/execroot/_main"
    local made=$root/rattle/bazel-bin/tests/programs/reports/reports
    [[ ! -s $made.verdict.axioms ]]
    mapfile -t rests < "$made.verdict.rests_on"
    [[ ${#rests[@]} -gt 1 ]]
    unread=$(find -L "${rests[@]:1}" -mindepth 1 -maxdepth 1 \
        \( -name no-module-files -o \( -type d ! -name long ! -name records ! -name carried \) \))
    [[ -z $unread ]]
    theorem=$(grep -rahoE "Program\.piece'[0-9]+\.theorem" "${rests[-1]}" | sort -u || true)
    if [[ $arm == train* ]]; then
        jobs=1
        export LLVM_PROFILE_FILE="$work/profiles/$arm/both-%p.profraw"
    fi
    cost "recheck-$turn-$report" "$work/$checker/core" --kernel both -j "$jobs" --step-limit 400000000000 \
        --memory-limit 256GiB --arena-nodes 4000000000 --allow-native-ext nat,char,string \
        --allow-axioms Prim.Axiom.ac,Prim.Axiom.lem --show "${theorem:-Program.theorem}" "${rests[@]:1}" \
        > "$work/$turn-$report.checked"
    grep -xE 'kernel: (new|proved)|passed' "$work/$turn-$report.checked" > "$out/$turn-$report.rechecked"
    [[ $(paste -sd, "$out/$turn-$report.rechecked") == 'kernel: new,kernel: proved,passed' ]]
    if [[ $arm != train* ]]; then
        cmp "$work/A1-stock.checked" "$work/$turn-$report.checked"
    fi
)

train() {
    local arm=$1 name=$2 rev=$3
    mkdir -p "$work/profiles/$arm"
    make_image "$arm" "$rev"
    if [[ $name == fresh ]]; then make_core "$arm"; fi
    prepare "$arm"
    python3 -IB trial/run.py "$work" "$out" "$arm" learn
    recheck "$arm" "$arm" both trainNew
    drop_base
    prof merge -sparse -o "$work/$name.profdata" "$work/profiles/$arm/"*.profraw
    prof show --all-functions --counts "$work/$name.profdata" > "$work/$name.functions"
    for crate in antt_judge antt_proved antt_elab antt_refiner antt_values antt_facade; do
        count=$(grep -c "$crate" "$work/$name.functions" || :)
        echo "$name $crate $count" | tee -a "$out/coverage"
        ((count > 0))
    done
    sha256sum "$work/$name.profdata" > "$out/$name.sha256"
    rm -rf -- "$work/unmeasured"
}

turn() {
    local arm=$1 turn=$2
    echo "== $turn"
    prepare "$arm"
    python3 -IB trial/run.py "$work" "$out" "$arm" "$turn"
    recheck "$arm" "$turn" stock A
    # D and E change the compiler image alone. The standalone verifier is B's.
    if [[ $arm == D || $arm == E ]]; then recheck "$arm" "$turn" guided B
    elif [[ $arm != A ]]; then recheck "$arm" "$turn" guided "$arm"
    fi
    drop_base
    df -h "$work" | tail -1
}

case "$1" in
check)
    mkdir "$out" "$work"
    git diff --exit-code "$before" "$code" -- antt/kernels antt/crates/antt-core rattle
    git rev-list "$before"..HEAD > "$out/commits"
    echo "$before" >> "$out/commits"
    lscpu > "$out/cpu"
    cat /sys/kernel/mm/transparent_hugepage/{enabled,defrag} > "$out/hugepages" || true
    getconf PAGESIZE > "$out/pagesize"
    grep -qx 4096 "$out/pagesize"
    grep -E '^(MemTotal|SwapTotal)' /proc/meminfo > "$out/memory"
    sha256sum trial/* .github/workflows/diff.yml > "$out/inputs"
    (cd antt && rustup toolchain install && rustup target add "$musl" && rustup component add llvm-tools)
    { (cd antt && rustc -vV); prof --version; } | tee "$out/toolchain"
    mkdir "$work/probe"
    tiny() { (cd antt && "$root/rattle/bootstrap/for-musl.sh" rustc --edition=2024 --target "$musl" \
        -Copt-level=3 -Clto=fat -Ccodegen-units=1 -Coverflow-checks=on "$root/trial/probe.rs" "$@"); }
    tiny "-Cprofile-generate=$work/probe" -o "$work/probe/count"
    LLVM_PROFILE_FILE="$work/probe/counters.profraw" "$work/probe/count"
    prof merge -sparse -o "$work/probe/data" "$work/probe/counters.profraw"
    tiny "-Cprofile-use=$work/probe/data" -Cllvm-args=-pgso=false -o "$work/probe/use"
    "$work/probe/use"
    # The existing compiler already requires x86-64-v3. Exercise both image
    # components directly on that target, including comparisons and churn.
    (cd antt
        for test in allocator memory; do
            "$root/rattle/bootstrap/for-musl.sh" rustc --edition=2024 --target "$musl" --test \
                -Ctarget-cpu=x86-64-v3 -Coverflow-checks=on -Copt-level=3 \
                "../rattle/bootstrap/image/$test.rs" -o "$work/probe/$test"
            "$work/probe/$test" | tee "$out/$test.v3"
            grep -qE '^test result: ok\. [1-9]' "$out/$test.v3"
        done
    )
    python3 -IB trial/test_run.py
    ;;
acquire)
    sha256sum --check --quiet "$out/inputs"
    [[ -n ${GH_TOKEN:-} && ! -e rattle/build ]]
    seed=$(gh release view toolchain --repo "$GITHUB_REPOSITORY" --json assets \
       --jq '.assets | sort_by(.createdAt)[].name | select(endswith(".sha256")) | rtrimstr(".sha256")' | tail -1)
    [[ $seed =~ ^rattle-[0-9a-f]+$ ]]
    cost acquire tools/ci/get-compiler . '' "$seed"
    unset GH_TOKEN
    cd rattle
    cmp build/stage3/rattle build/rattle
    build/rattle --version > "$out/stock.version"
    sha256sum build/{last,built-with,inputs} build/stage3/{rattle,*.object} build/stage2/{antt.shims,rattle.imports} \
        build/kept/image > "$out/frozen"
    ;;
build)
    (cd rattle && sha256sum --check --quiet "$out/frozen")
    (cd antt && cargo fetch --locked --target "$musl" && cargo fetch --locked --target "$host")
    train trainNew fresh "$code"
    train trainOld old "$before"
    for arm in A B Bcopy C; do
        make_image "$arm" "$code"
        make_core "$arm"
    done
    make_image D "$code"
    make_image E "$pages"
    for item in image rattle core; do
        cmp "$work/B/$item" "$work/Bcopy/$item"
        if cmp -s "$work/A/$item" "$work/B/$item"; then echo "profile changed no bytes in $item"; exit 1; fi
    done
    [[ $(cat "$out/"{A,B,C,D,E}.build-id | sort -u | wc -l) == 5 ]]
    echo identical > "$out/independent-builds"
    ;;
measure)
    turn A A1
    turn B B1
    turn C C1
    turn D D1
    turn E E1
    turn E E2
    turn D D2
    turn C C2
    turn Bcopy B2
    turn A A2
    python3 -IB trial/run.py summary "$out"
    python3 -IB trial/audit.py "$work" "$out"
    zstd -q "$work/fresh.profdata" -o "$work/fresh.profdata.zst"
    stat -c '%s %n' "$work/fresh.profdata" "$work/fresh.profdata.zst" > "$out/profile-size"
    (cd rattle && sha256sum --check --quiet "$out/frozen")
    ;;
refusals)
    for arm in A B C D E; do
        install_arm "$arm"
        (cd rattle && bazel test --nocache_test_results --test_output=errors \
            //tests/prover:refusals_test //tests/prover:refused_records_test //tests/prover/axioms:refusals_test \
            //tests/prover:cutoff_test //tests/prover:unmet_test //tests/config:checked_test)
        drop_base
        echo passed > "$out/$arm.refusals"
    done
    # The production checkout, outside the archive with the logging switch.
    # Run every kernel integration test with the candidate profile, including
    # the same recorded refusals, damaged inputs and resource limits.
    (cd antt
        RUSTFLAGS="$(grep -o -- '-C[^"]*' ../rattle/bazel/rust.bzl | xargs) $(flags B | paste -sd' ')"
        export RUSTFLAGS
        cargo test --offline --locked --release --target "$host" --target-dir "$work/test-kernels" \
            --jobs 4 --tests -p antt-judge -p antt-proved 2>&1 | tee "$work/tests.log"
        grep -E '^test result: ok\. [1-9]' "$work/tests.log" > "$out/kernels.tests"
    )
    sha256sum --check --quiet "$out/inputs"
    sha256sum --check --quiet "$out/fresh.sha256"
    python3 -IB trial/run.py require-equal "$out"
    mv "$work/fresh.profdata.zst" "$out/"
    ;;
*) exit 2 ;;
esac
git diff --exit-code --quiet HEAD --
