#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Two jobs, each on a disposable runner of its own. No compiler, cache, proof or profile leaves it.
#   paths: one program that can take the old or the new bodies of the three commits (L, N), and large pages as well (E).
#   profile: today's image (A) and the same with a profile of what it does (B). T counts for that profile.
# Every image has the settings of 4c739ce35, whose image.sh lies beside this file. How it builds, links, proves, compares and
# rechecks is taken from trial/twenty-image-build, which did it on such a runner (53204614019).
set -Eeuo pipefail
trap 'echo "error: job.sh stopped at line $LINENO"' ERR
export LC_ALL=C
unset ANTT_CACHE_DIR ANTT RATTLED_PROOF_TIMES MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH RUN_UNDER TIME JOBS ENGINE_SIDE LLVM_PROFILE_FILE
[[ ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ ${GITHUB_REF:?} == refs/heads/trial/engine-profile-2 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 ]]
root=$PWD lab=$PWD/trial work=${RUNNER_TEMP:?}/engine out=$PWD/times
[[ $work =~ ^/[A-Za-z0-9_./-]+$ && $work/ != "$root/"* ]]
git diff --exit-code --quiet HEAD --
code=858577939b4e39d69cf86a07486a773333bdd9dd
pages=5616965400ebaee39841da16c5fd0b20a3a9cf73
musl=x86_64-unknown-linux-musl
case ${PART:?} in
    paths) first=N programs=N ;;
    profile) first=A programs='A B' ;;
    *) exit 2 ;;
esac
measured=(//compiler/base:base //compiler/syntax:syntax //library/os:os //library/core:core
    //tests/programs/reports:reports //tests/programs/reports/never:never //tests/programs/reports:reports.baseline)
compare() { python3 -B "$lab/compare.py" "$1" "$work" "$out" "${@:2}"; }
witness() { python3 -B "$lab/witness.py" "$1" "$work" "$out" "${@:2}"; }
profdata() { "$(cd "$root/antt" && rustc --print target-libdir)/../bin/llvm-profdata" "$@"; }

fetch() {
    mkdir "$out" "$work"
    local seed
    seed=$(gh release view toolchain --repo "$GITHUB_REPOSITORY" --json assets \
        --jq '.assets | sort_by(.createdAt)[].name | select(endswith(".sha256")) | rtrimstr(".sha256")' | tail -1)
    [[ $seed =~ ^rattle-[0-9a-f]{16}$ ]]
    gh release download toolchain --repo "$GITHUB_REPOSITORY" --dir "$work" -p "$seed.zst" -p "$seed.sha256"
    echo "$seed" > "$work/seed"
}

# All but the image: the two files that it needs, and the objects that it is linked to.
objects() (
    local seed
    seed=$(< "$work/seed")
    [[ ! -e rattle/build && $seed =~ ^rattle-[0-9a-f]{16}$ ]]
    lscpu > "$out/cpu"
    cat /sys/kernel/mm/transparent_hugepage/{enabled,defrag} > "$out/hugepages"
    mkdir -p rattle/build/{stage2,stage3}
    zstd -qd "$work/$seed.zst" -o rattle/build/last
    echo "$(cut -d ' ' -f 1 "$work/$seed.sha256")  rattle/build/last" | tee "$out/seed" | sha256sum -c -
    chmod 755 rattle/build/last
    (cd antt
        rustup toolchain install
        rustup target add "$musl"
        rustup component add llvm-tools
        rustc -vV | tee "$out/toolchain"
        cargo fetch --locked
    )
    cd rattle
    # shellcheck source=/dev/null
    source bootstrap/steps.sh
    export ANTT_CACHE_DIR=$PWD/build/antt-cache
    build_antt --config profile.release.lto=false --config profile.release.codegen-units=16 --config profile.release.opt-level=0
    generate_sources
    bootstrap/mounts/generate.sh
    compile_with_prover build/last build/stage2
    optimize build/last build/stage3
)

# image PROGRAM COMMIT OPTION... makes an image in a copy of that commit, and links the compiler to it. The options go only to
# crates of the image, never to a build script.
image() (
    local arm=$1 rev=$2 dir=$work/$1 src=$work/$1/src
    mkdir -p "$src/rattle/build/stage2"
    printf '%s\n' "${@:3}" | sed '/^$/d' | tee "$out/$arm.options" > "$dir/options"
    git archive "$rev" antt rattle/bootstrap/image rattle/bootstrap/for-musl.sh rattle/bazel/rust.bzl \
        rattle/compiler/antt-facade/src rattle/third_party/llvm-libc/bootstrap/image | tar xf - -C "$src"
    cp "$lab/image.sh" "$src/rattle/bootstrap/image.sh"
    if [[ $arm == N ]]; then python3 -B "$lab/switch.py" "$src"; fi
    cp rattle/build/stage2/{antt.shims,rattle.imports} "$src/rattle/build/stage2/"
    cat > "$dir/wrapper" <<'END'
#!/usr/bin/env bash
set -euo pipefail
here=$(dirname "$0")
# Cargo gives antt-elab's stamp to rustc like this, wherever it keeps what the build script said.
if [[ ${ANTT_SOURCE_STAMP:-} ]]; then echo "$ANTT_SOURCE_STAMP" >> "$here/stamps"; fi
if [[ " $* " == *" --target x86_64-unknown-linux-musl "* ]]; then
    mapfile -t options < "$here/options"
    set -- "$@" "${options[@]}"
fi
exec "$here/src/rattle/bootstrap/for-musl.sh" "$@"
END
    chmod +x "$dir/wrapper"
    # shellcheck disable=SC2016 # The timed shell supplies the arguments.
    (cd "$src/rattle" && /usr/bin/time -o "$out/$arm.time" -f '%e s, %U user, %S system, %M KiB' bash -euo pipefail -c '
        source bootstrap/image.sh
        export RUSTC_WRAPPER=$1 CARGO_TARGET_DIR=$2
        build_image
    ' - "$dir/wrapper" "$dir/target") > "$dir/log" 2>&1 || { tail -50 "$dir/log"; echo "error: no image for $arm"; exit 1; }
    grep -Ei 'profile|mismatch|out of date' "$dir/log" | head -50 > "$out/$arm.warnings" || true
    mv "$dir/target/$musl/release/image" "$dir/image"
    sort -u "$dir/stamps" > "$dir/source"
    [[ $(< "$dir/source") =~ ^[0-9a-f]{64}$ ]] || { echo "error: not one stamp for $arm:"; cat "$dir/source"; exit 1; }
    rm -rf -- "$dir/target" "$src"

    cd rattle
    # shellcheck source=/dev/null
    source bootstrap/steps.sh
    mkdir "build/$arm"
    ln build/stage3/*.object "build/$arm/"
    link build/last "build/$arm" rattle --image "$dir/image"
    mv "build/$arm/rattle" "$dir/rattle"
    rm -rf -- "build/$arm"
    # witness.py needs it there just once.
    [[ $(grep -oaFf "$dir/source" "$dir/rattle" | wc -l) == 1 ]] || { echo "error: $arm doesn't have its stamp just once"; exit 1; }
    LLVM_PROFILE_FILE=$dir/first.profraw "$dir/rattle" --version
    stat -c '%s %n' "$dir/image" "$dir/rattle" > "$out/$arm.sizes"
    readelf -n "$dir/rattle" | grep 'Build ID:' > "$out/$arm.note"
    cat "$out/$arm.time"
)

# No remote or disk cache. Each program has its own Bazel root, and so has the one with the common stamp.
bazel() {
    local arm=$1 op=$2
    shift 2
    bazelisk --ignore_all_rc_files --batch "--output_base=$work/$arm/base" "$op" \
        --lockfile_mode=error --repo_contents_cache= --disk_cache= --remote_cache= --incompatible_strict_action_env \
        --sandbox_default_allow_network=false --jobs=4 --@rules_rust//rust/toolchain/channel=nightly \
        --//bazel:rattle=//:bootstrapped --define=checked=off --noshow_loading_progress --noshow_progress \
        --experimental_ui_max_stdouterr_bytes=33554432 "$@"
}

use_compiler() {
    install -m 755 "$work/$1/rattle" build/next
    mv -T build/next build/rattle
}

# prove PROGRAM TARGET... makes their proofs with it, and lists the commands for that.
prove() (
    local arm=$1
    shift
    cd rattle
    [[ ! -e $work/$arm/base ]]
    use_compiler "$arm"
    bazel "$arm" build --output_groups=verdict,crate_theorem "$@"
    cmp bazel-bin/rattle "$work/$arm/rattle"
    bazel "$arm" aquery --output=jsonproto \
        "mnemonic(\"Rattle(Logic|Contracts|Theorem|Verdict)\", set(//bazel:checked_logic //bazel:checked_linux_logic $*))" \
        > "$work/$arm/actions.json"
    df -h "$work" | tail -1
)

remove_base() {
    local folder=$work/$1/base
    [[ $1 =~ ^(T|control)$ && -d $folder && ! -L $folder && $(realpath "$folder") == "$folder" ]]
    find -P "$folder" -type d -exec chmod u+rwx {} +
    rm -rf -- "$folder"
}

# The second kernel lives in the independent checker. Use every folder listed by the verdict,
# the same limits and the same two assertions as verdict.sh for this program with no further axioms.
recheck() (
    local arm=$1
    cd "$work/$arm/base/execroot/_main"
    local made
    made=$(jq -er '[.actions[]|select(.mnemonic=="RattleVerdict")|.arguments as $a |
      $a[($a|index("--output"))+1] | select(endswith("/tests/programs/reports/reports.verdict"))] |
      if length==1 then .[0] else error("missing verdict") end' "$work/$arm/actions.json")
    [[ ! -s $made.axioms ]]
    mapfile -t rests < "$made.rests_on"
    [[ ${#rests[@]} -gt 1 ]]
    cmp "${rests[0]}" "$work/$arm/rattle"
    unread=$(find -L "${rests[@]:1}" -mindepth 1 -maxdepth 1 \
        \( -name no-module-files -o \( -type d ! -name long ! -name records ! -name carried \) \))
    [[ -z $unread ]]
    theorem=$(grep -rahoE "Program\.piece'[0-9]+\.theorem" "${rests[-1]}" | sort -u || true)
    "$work/core" --kernel both -j 4 --step-limit 400000000000 --memory-limit 256GiB --arena-nodes 4000000000 \
        --allow-native-ext nat,char,string --allow-axioms Prim.Axiom.ac,Prim.Axiom.lem \
        --show "${theorem:-Program.theorem}" "${rests[@]:1}" > "$work/$arm/checked" || { tail -20 "$work/$arm/checked"; exit 1; }
    grep -xE 'kernel: (new|proved)|passed' "$work/$arm/checked" > "$out/$arm.rechecked"
    [[ $(paste -sd, "$out/$arm.rechecked") == 'kernel: new,kernel: proved,passed' ]]
    grep -q '^-- it rests on .*; axioms: none' "$work/$arm/checked"
    cmp "$work/$first/checked" "$work/$arm/checked"
)

case ${1:?} in
    fetch) fetch ;;
    objects) objects ;;
    images)
        if [[ $PART == paths ]]; then
            image N "$pages"
            exit
        fi
        # The one that can fail in the most ways comes first.
        image T "$code" "-Cprofile-generate=$work/unmeasured"
        [[ -s $work/T/first.profraw ]] || { echo "error: T writes no counters when it ends"; exit 1; }
        prove T //library/std:std //tests/programs/reports:reports
        compare learn
        remove_base T
        profdata merge -sparse -o "$work/profdata" "$work"/counters/*.profraw
        profdata show "$work/profdata" | tee "$out/profile"
        rm -rf -- "$work/counters" "$work/unmeasured"
        image A "$code"
        image B "$code" "-Cprofile-use=$work/profdata" -Cllvm-args=-pgso=false
        if cmp -s "$work/A/image" "$work/B/image"; then echo "error: the profile changed nothing"; exit 1; fi
        ;;
    proofs)
        for arm in $programs; do prove "$arm" "${measured[@]}"; done
        if [[ $PART == paths ]]; then
            compare trees LNE
        else
            for arm in $programs; do witness inspect "$arm"; done
        fi
        ;;
    measure)
        compare measure "$PART"
        cat "$out/summary.md" >> "$GITHUB_STEP_SUMMARY"
        ;;
    control)
        witness copy B
        prove control "${measured[@]}"
        witness inspect control
        remove_base control
        ;;
    kernels)
        (cd rattle
            use_compiler "$first"
            bazel "$first" build @antt_src//:antt-core
            file=$(bazel "$first" cquery --output=files @antt_src//:antt-core)
            install -m 755 "$work/$first/base/execroot/_main/$file" "$work/core"
        )
        for arm in $programs; do recheck "$arm"; done
        ;;
    *) exit 2 ;;
esac
git diff --exit-code --quiet HEAD --
