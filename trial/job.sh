#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh STEP [ARGUMENT...], the steps of .github/workflows/diff.yml. It asks two things of the branch `free-before-check`, which
# frees what the proofs are made from before antt checks them:
#
# - how much less memory do the three largest theorem steps take, and do they take longer?
# - does each step that is refused print exactly what it printed before?
#
# trial/base names the commit before the branch, and HEAD^ is its tip. There are two compilers, `old` of the base and `new` of the
# branch. `new` takes the generated crates of `old`, and one of those has the hash of the compiler's sources, which each
# compiler puts in every file that it writes. So equal work gives equal bytes. Only a comparison may do that.
set -euo pipefail
umask 022
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR ANTT_RECORD RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES RATTLED_ORDER_IDENTITY ANTT TIME
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS MODULE_FILES
[[ $# -ge 1 && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
root=$PWD out=$PWD/results arms=$PWD/arms work=${RUNNER_TEMP:?}/files base=$(< trial/base)
[[ $work =~ ^/[A-Za-z0-9_./-]+$ && "$work/" != "$root/"* && $base =~ ^[0-9a-f]{40}$ ]]
git merge-base --is-ancestor "$base" HEAD^
git diff --exit-code --quiet HEAD --
declare -A package=([resolve]=compiler/resolve [proof_terms]=compiler/proving/proof-terms
    [simplify]=compiler/backend/codegen/optimizing/passes/simplify)
tool() { python3 -IB "$root/trial/tool.py" "$@"; }
said() { echo "== $((($(date +%s) - $(<"$work/began")) / 60)) min: $*"; }

# fresh FOLDER: an empty folder, one of this job's own.
fresh() {
    [[ $1 == "$work"/?* || $1 == "$out"/?* ]] || exit 1
    [[ ! -d $1 ]] || chmod -R u+w "$1" # Bazel's outputs are read-only
    rm -rf -- "${1:?}"
    mkdir -p -- "$1"
}

bazel=(bazelisk --ignore_all_rc_files --batch "--output_base=$work/base")
common=(--lockfile_mode=error --repo_contents_cache= --disk_cache= --remote_cache= --incompatible_strict_action_env
    --sandbox_default_allow_network=false --jobs=4 --@rules_rust//rust/toolchain/channel=nightly
    --//bazel:rattle=//:bootstrapped --define=checked=off
    --noshow_loading_progress --noshow_progress --color=no --curses=no --experimental_ui_max_stdouterr_bytes=33554432)

case "$1" in
check)
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} && ! -e rattle/build && ! -e $out && ! -e $work ]]
    [[ -x trial/swap.sh ]] # Bazel starts it by its name
    mkdir -p "$out" "$work"
    date +%s > "$work/began"
    # The branch changes the two files of the compiler, and this commit nothing but its own files and the workflow.
    diff <(git diff --name-only --no-renames "$base" HEAD^) - <<'END'
rattle/compiler/cli/rattle/src/proofs.rt
rattle/compiler/proving/prover/src/theorem.rt
END
    diff <(git diff --name-only --no-renames HEAD^ HEAD | grep -v '^trial/') <(echo .github/workflows/diff.yml)
    { echo "$base"; git rev-parse HEAD^ HEAD; } > "$out/commits"
    lscpu > "$out/lscpu"
    uname -r > "$out/kernel"
    grep 'Model name' "$out/lscpu"
    grep -E '^(MemTotal|SwapTotal)' /proc/meminfo | tee "$out/memory"
    ;;
compilers)
    [[ -n ${GH_TOKEN:-} && ! -e $arms ]]
    git worktree add --quiet --detach "$work/old" "$base"
    # With a name it always builds, and then all that the other compiler needs is there.
    last=$(gh release view toolchain --repo "$GITHUB_REPOSITORY" --json assets \
        --jq '.assets | sort_by(.createdAt)[].name | select(endswith(".sha256")) | rtrimstr(".sha256")' | tail -n 1)
    echo "$last" | tee "$out/last"
    said "the compiler of the base"
    /usr/bin/time -o "$out/old.time" -f %e,%U,%S,%M,%x tools/ci/get-compiler "$work/old" trial "$last"
    unset GH_TOKEN
    said "the one of the branch"
    from=$work/old/rattle
    mkdir "$work/new"
    git archive HEAD^ | tar -xf - -C "$work/new"
    (
        cd "$work/new/rattle"
        mkdir -p build/stage3
        cp "$from/build/last" build/last
        cp -R "$from/build/compiler" build/compiler
        # shellcheck source=/dev/null # the copy has it
        source bootstrap/steps.sh
        : "${image:?steps.sh gives its place}"
        install -D "$from/$image" "$image"
        # shellcheck disable=SC2016 # the inner shell expands it
        /usr/bin/time -o "$out/new.time" -f %e,%U,%S,%M,%x bash -euo pipefail -c 'source bootstrap/steps.sh
          optimize build/last build/stage3
          link build/last build/stage3 rattle --image "$image"
          step build/last build/stage3 rattle imports build/stage3/*.object'
        # The image fits only compilers that import what the ordinary one does.
        cmp build/stage3/rattle.imports "$from/build/stage2/rattle.imports"
    )
    for file in "$work"/new/rattle/build/stage3/*.object; do
        cmp -s "$file" "$from/build/stage3/${file##*/}" || echo "${file##*/}"
    done | tee "$out/differ"
    # Just the prover and what may inline its functions
    ! grep -vxE '(prover|rattle|plain_executable)\.object' "$out/differ"
    grep -qx prover.object "$out/differ"
    mkdir "$arms"
    install -m 755 "$from/build/rattle" "$arms/old"
    install -m 755 "$work/new/rattle/build/stage3/rattle" "$arms/new"
    sha256sum "$arms"/* | tee "$out/arms"
    [[ $(cut -d ' ' -f 1 "$out/arms" | sort -u | wc -l) == 2 ]]
    ;;
take)
    # take ARM: the compiler with which Bazel makes everything here
    [[ ! -e rattle/build && ( $2 == old || $2 == new ) ]]
    chmod 755 "$arms"/{old,new}
    mkdir rattle/build
    cp "$arms/$2" rattle/build/rattle
    sha256sum "$arms"/* | tee "$out/arms"
    ;;
build)
    crate=$2 label=//${package[$2]}:$2
    said "the theorem of $crate, as a build makes it"
    cd rattle
    "${bazel[@]}" build "${common[@]}" --output_groups=crate_theorem "$label" > "$work/build.log" 2>&1 || { tail -60 "$work/build.log"; exit 1; }
    "${bazel[@]}" aquery "${common[@]}" --output=jsonproto "mnemonic(\"RattleTheorem\", $label)" > "$work/aquery" 2> "$work/aquery.log" ||
        { tail -20 "$work/aquery.log"; exit 1; }
    tool command "$work/aquery" theorem "$work/theorem.command"
    [[ -d $work/base/execroot/_main/compiler && -s $(realpath bazel-bin)/${package[$crate]}/$crate.theorem ]]
    said "all is there"
    df -h / | tail -1
    ;;
run)
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
    crate=$2 tag=$3 to=$out/$3
    fresh "$to"
    fresh "$work/state"
    mapfile -d '' -t env < <(tool env "$work/theorem.command")
    [[ ${#env[@]} -gt 0 ]]
    mapfile -d '' -t words < <(tool argv "$work/theorem.command" "$arms/${tag%-*}" "$work/state/out.theorem" --no-module-files)
    # Each begins alike: nothing in swap, and no file in memory.
    sudo -n swapoff -a
    sudo -n swapon /mnt/more-swap
    sync
    sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches; echo 1 > /proc/sys/vm/compact_memory'
    sleep 5
    said "$crate, $tag"
    status=0
    (cd "$work/base/execroot/_main" && env -i "${env[@]}" RATTLED_PROOF_TIMES=1 python3 -IB "$root/trial/tool.py" watch "$to" "${words[@]}") || status=$?
    { grep -vE '^[0-9]+ (rattle-time-v1|proof-family-v1|antt-[a-z-]+-v1) ' "$to/said" || [[ $? == 1 ]]; } | tail -20
    [[ $status == 0 ]]
    cmp "$work/state/out.theorem" "$(realpath rattle/bazel-bin)/${package[$crate]}/$crate.theorem"
    sha256sum < "$work/state/out.theorem" > "$to/theorem"
    ;;
compare)
    tool steps "$out"
    ;;
tests)
    # tests ARM NAME [TARGET...]: runs the tests with this compiler behind the recorder. All that they start from comes from
    # `old`, as Bazel made it. A test that fails is no reason to stop, since the comparison has to say whether both do.
    arm=$2 name=$3
    shift 3
    fresh "$work/arm"
    ln "$arms/$arm" "$work/arm/real" 2> /dev/null || cp "$arms/$arm" "$work/arm/real"
    fresh "$work/$name"
    said "the tests, $name"
    cd rattle
    if [[ $# == 0 ]]; then
        "${bazel[@]}" query --noshow_progress 'kind("logic_test rule", //tests/prover/... + //tests/config/... + //tests/unproved/...)
            except attr(tags, manual, //tests/...)' > "$work/targets" 2> "$work/query.log" || { tail "$work/query.log"; exit 1; }
        mapfile -t targets < "$work/targets"
        cp "$work/targets" "$out/targets"
    else
        targets=("$@")
    fi
    [[ ${#targets[@]} -gt 0 ]]
    status=0
    "${bazel[@]}" test "${common[@]}" --keep_going --local_test_jobs=3 --nocache_test_results --test_output=errors \
        --test_timeout=600,1800,10800,14400 --zip_undeclared_test_outputs "--run_under=$root/trial/swap.sh $work/arm" \
        "${targets[@]}" > "$work/$name.log" 2>&1 || status=$?
    grep -E '^(//|Executed|ERROR)' "$work/$name.log" > "$out/$name.results" || true
    tail -3 "$out/$name.results"
    [[ $status == 0 || $status == 3 ]] || { tail -60 "$work/$name.log"; exit 1; }
    from=$(realpath bazel-testlogs)
    while read -r -d '' file; do
        install -D "$from/$file" "$work/$name/$file"
    done < <(cd "$from" && find . -name outputs.zip -newer "$work/arm" -print0)
    cp "$work/$name.log" "$out/$name.log"
    said "ended with $status"
    ;;
refused)
    # Both have to pass the same tests, and all of them.
    status=0
    tool refused "$work/old" "$work/new" "$out/refused.json" || status=$?
    (cd "$work" && tar -I 'zstd -q -6 -T0' -cf "$out/recorded.tar.zst" old new)
    for arm in old new; do
        ! grep -E '^//.* (FAILED|TIMEOUT|NO STATUS|FAILED TO BUILD)' "$out/$arm.results" || status=1
    done
    exit "$status"
    ;;
again)
    # After `refused` has failed: the tests that differ once more with `old`. What differs between its own two runs says nothing.
    [[ -s $out/refused.json ]] || exit 0
    mapfile -t targets < <(tool differing "$out/refused.json")
    [[ ${#targets[@]} -gt 0 ]] || exit 0
    bash trial/job.sh tests old old-again "${targets[@]}"
    fresh "$work/old-same"
    for it in "${targets[@]}"; do
        it=${it#//}
        mkdir -p "$work/old-same/${it%:*}"
        cp -R "$work/old/${it/://}" "$work/old-same/${it%:*}/"
    done
    tool refused "$work/old-same" "$work/old-again" "$out/old-again.json" 0 || echo "these differ for one compiler too"
    ;;
proofs)
    said "the theorems of the two changed crates"
    cd rattle
    /usr/bin/time -o "$out/proofs.time" -f %e,%U,%S,%M,%x "${bazel[@]}" build "${common[@]}" --output_groups=crate_theorem \
        //compiler/proving/prover //compiler/cli/rattle > "$work/proofs.log" 2>&1 || { tail -80 "$work/proofs.log"; exit 1; }
    for it in proving/prover/prover.theorem cli/rattle/rattle.crate.theorem; do
        ls -l "$(realpath bazel-bin)/compiler/$it"
    done | tee "$out/proofs"
    said "both are proved"
    ;;
*) exit 2 ;;
esac
git diff --exit-code --quiet HEAD --
