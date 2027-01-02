#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Two things that JOIN-6's judge wants to see and its full run doesn't show. One machine, no compiler of Rattle, nothing is proved anew.
# 1. Both of AnTT's kernels read the whole proofs of resolve, simplify and proof_terms, which run 53288313064 kept.
# 2. What the scope checker writes for each group of the builder's two halves is the same with main and with JOIN-6.
# README.md says what this doesn't show.
# job.sh check|core|get CRATE|kernels CRATE|rows
set -Eeuo pipefail
trap 'echo "error: job.sh stopped at line $LINENO"' ERR
export LC_ALL=C CARGO_INCREMENTAL=0
unset ANTT_CACHE_DIR ANTT_SCOPED_DIGESTS
main=e62b1a4e1cfccd203d83a1389207623d19bba074
join=0b1418227c6bcfb22f11650f81b5e4d311fb4fb6
rows=17788
trial=$PWD/trial out=$PWD/times work=${WORK:-${RUNNER_TEMP:?}/evidence}
kernel=${KERNEL:-both} # the proved one runs only on Linux, so a rehearsal elsewhere takes `new`
[[ ! ${GITHUB_ACTIONS:-} || $kernel == both ]]

case ${1:?} in
check)
    [[ $(git rev-parse HEAD^) == "$join" && $(git rev-list --count "$main..$join") == 7 ]]
    git merge-base --is-ancestor "$main" "$join"
    git diff --quiet "$join" HEAD -- antt rattle
    # both read the same texts, so a difference in the rows is the program's
    git diff --quiet "$main" "$join" -- antt/fixtures antt/lib
    mkdir -p "$out" "$work"
    git worktree add --quiet --detach "$work/tree" "$main"
    ;;
core)
    cd "$work/tree/antt"
    git checkout --quiet --detach "$join"
    if [[ ${GITHUB_ACTIONS:-} ]]; then rustup toolchain install; fi
    rustc -vV | tee "$out/toolchain"
    CARGO_TARGET_DIR=$work/core cargo build --locked --release --package antt-core
    [[ ! $(git status --short) ]]
    cp "$work/core/release/antt-core" "$work/antt-core"
    sha256sum "$work/antt-core" | tee "$out/antt-core"
    ;;
get)
    [[ ${GH_TOKEN:-} || ! ${GITHUB_ACTIONS:-} ]]
    mkdir -p "$work/zips/$2"
    [[ $(grep -c " $2$" "$trial/artifacts") == 2 ]]
    while read -r id sum zipped crate; do
        [[ $crate == "$2" ]] || continue
        gh api "repos/bmarti44/rattled/actions/artifacts/$id/zip" > "$work/zips/whole"
        echo "$sum  $work/zips/whole" | sha256sum --check
        unzip -q -j "$work/zips/whole" "$zipped" -d "$work/zips/$2"
        rm "$work/zips/whole"
    done < "$trial/artifacts"
    ;;
kernels)
    [[ -z ${GH_TOKEN:-} ]]
    crate=$2 laid=$work/$2
    python3 -IB "$trial/lay.py" B "$crate" "$laid" "$work/zips/$crate"/*.zip | tee "$out/$crate.laid"
    rm -rf "$work/zips/$crate"
    mapfile -t inputs < "$laid/inputs"
    # As verdict.sh asks it, but no axiom at all is allowed, also none of Prim's. So if one is used, it's named and refused.
    status=0
    memory=-v
    [[ $(uname) == Linux ]] || memory=-l
    /usr/bin/time $memory -o "$out/$crate.time" "$work/antt-core" --kernel "$kernel" -j "$(getconf _NPROCESSORS_ONLN)" --step-limit 400000000000 --memory-limit 256GiB \
        --process-memory 50GiB --arena-nodes 4000000000 --allow-native-ext nat,char,string "${inputs[@]}" > "$out/$crate.checked" 2> "$out/$crate.said" || status=$?
    cat "$out/$crate.said"
    grep -iE 'elapsed|user|system time|maximum resident' "$out/$crate.time"
    tail -n 5 "$out/$crate.checked"
    [[ $status == 0 ]]
    want="kernel: new,kernel: proved,passed"
    [[ $kernel == both ]] || want="kernel: $kernel,passed"
    [[ $(grep -xE 'kernel: (new|proved)|passed' "$out/$crate.checked" | paste -sd, -) == "$want" ]]
    # Each kernel says of every folder how many modules it read, and for each one those have to be all.
    awk '/^kernel: / { kernel = $2 } /^"[^"]*": [0-9]+ modules? checked(; left for last: [0-9]+ large proofs?)?; not checked: 0 files with statements alone, / { sub(/^"[^"]*": /, ""); all[kernel] += $1 }
        END { for (it in all) print it, all[it] }' "$out/$crate.checked" | sort > "$out/$crate.counted"
    for it in new proved; do
        [[ $kernel != both && $kernel != "$it" ]] || echo "$it $(< "$laid/modules")"
    done | diff - "$out/$crate.counted"
    echo "$crate: kernel $kernel accepted all $(< "$laid/modules") modules, and they rest on no axiom"
    rm -rf "$laid"
    ;;
rows)
    flags=()
    # The crates below the elaborator are optimized, as in the prelude's trial 53255199587. That changes only the time.
    for library in '"*"' antt-{appendvec,bytes,formats,matches,terms,text,tree,values}; do
        flags+=(--config "profile.dev.package.$library.opt-level=3")
    done
    mkdir -p "$out/rows"
    for arm in main join; do
        cd "$work/tree/antt"
        # (a checkout gives each file that differs the time of now, so Cargo builds it again)
        git checkout --quiet --detach "${!arm}"
        export CARGO_TARGET_DIR=$work/tests
        cargo test --locked "${flags[@]}" --package antt-elab --lib --no-run --message-format=json-render-diagnostics > "$work/$arm.json"
        program=$(jq -r 'select(.profile.test == true and .target.name == "antt_elab" and .executable != null) | .executable' "$work/$arm.json")
        [[ -x $program && ! $(git status --short) ]]
        echo "$arm ${!arm} $(sha256sum "$program" | cut -d ' ' -f 1)" | tee -a "$out/rows/programs"
        cd crates/antt-elab
        for half in 1 2; do
            ANTT_SCOPED_DIGESTS=$out/rows/$arm-$half "$program" --include-ignored --exact --nocapture \
                "tests::build::every_group_of_the_fixtures_and_the_library_is_rebuilt_the_same_$half" > "$out/rows/$arm-$half.log" 2>&1 || { tail -n 30 "$out/rows/$arm-$half.log"; exit 1; }
            grep '^test result: ok. 1 passed; 0 failed;' "$out/rows/$arm-$half.log"
        done
    done
    [[ $(cut -d ' ' -f 3 "$out/rows/programs" | sort -u | wc -l) == 2 ]]
    python3 -IB "$trial/rows.py" "$out/rows" "$rows" | tee "$out/rows.txt"
    ;;
*) exit 2 ;;
esac
