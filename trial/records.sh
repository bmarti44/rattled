# shellcheck shell=bash disable=SC2154 # variants.sh sets work, here and out
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# What this trial adds to the programs of variants.sh, which reads this file. AnTT makes records of single declarations only for
# modules that had a file before, and a build begins with none. So here a file of another build stands for each module.

packs() { python3 -IB "$TRIAL/packs.py" "$@"; }

# from_build CRATE [FOLDER]: links to all that the build made of a crate of the library, as at the start of a program. The
# folders of checked modules come from FOLDER if there is one.
from_build() {
    local crate=${1:?} folder=${2:-} made
    rm -rf "${out:?}/${crate:?}".*
    ln -s "$SEEN_MADE/$crate".* "$out"
    for made in ${folder:+"$folder/$crate".*.cache}; do ln -sfn "$made" "$out/${made##*/}"; done
}

# proved_from nothing|spoiled CRATE: the crate's steps, with nothing in the folders for checked modules, as in a build, or with
# files there that AnTT can't use.
proved_from() {
    local crate=${2:?} step
    from_build "$crate"
    for step in contracts theorem; do
        own "$out/$crate.$step"
        if [[ $1 == spoiled ]]; then
            packs spoil "$out/$crate.$step.cache"
        else
            rm -rf "${out:?}/${crate:?}.${step:?}.cache"
            mkdir "$out/$crate.$step.cache"
        fi
    done
    build_crate "$crate"
}

# compared CRATE: says how large the crate's folders are, and whether all in them is as the build made it.
compared() {
    local step
    for step in contracts theorem; do
        packs sizes "$out/$1.$step.cache"
        packs same "$SEEN_MADE/$1.$step.cache" "$out/$1.$step.cache" || echo "OTHER FILES: $1 $step"
        cmp "$SEEN_MADE/$1.$step" "$out/$1.$step" || echo "OTHER RESULT: $1 $step"
    done
}

# What records cost: each proof twice without them and twice with them, and once more where AnTT itself says what they took.
costs() {
    local round
    for round in 1-nothing 1-spoiled 2-spoiled 2-nothing; do
        echo "== $1, $round"
        SEEN_LABEL=$round proved_from "${round#*-}" "$1"
        compared "$1"
    done
    echo "== $1, said"
    SEEN_LABEL=said ANTT_CACHE_DEBUG=1 proved_from spoiled "$1" 2> "$work/errors" || { tail -n 50 "$work/errors"; return 1; }
}
check_cost_core() { costs core; }
check_cost_std() { costs std; }

# Leaves the records of core and std in $KEEP, each in a folder that has the build's files too.
check_make_records() {
    local crate step
    for crate in core std; do
        SEEN_LABEL='make' proved_from spoiled $crate
        compared $crate
        for step in contracts theorem; do cp -r "$out/$crate.$step.cache" "$KEEP/"; done
    done
}

# Records that lack a read. Only the function's body is wrong, so its proof has to be refused. First its record is as AnTT made
# it. Then it lacks the read that AnTT found stale. Then all records about the function lack all reads of its parts.
check_lacking() {
    local way stale='' name=option-impl-Option-T-4-filter
    for way in whole one all; do
        from_build core "$WITH_RECORDS"
        own "$out/core.theorem"
        case $way in
            one) packs lack "$out/core.theorem.cache" $name "$stale" | grep -E 'TAKEN|changed' || echo "== nothing was taken out" ;;
            all) packs lack "$out/core.theorem.cache" $name all | tail -n 1 || echo "== nothing was taken out" ;;
        esac
        edit core/src/option.rt 'if keep(&value)' 'if !keep(&value)'
        if SEEN_LABEL=lacking-$way ANTT_CACHE_DEBUG=1 build_crate core 2> "$work/errors"; then
            echo "== $way: core PROVES, so AnTT noticed nothing"
        else
            echo "== $way: core is refused: $(refused | sort -u | tr '\n' ' ')"
        fi
        grep -F ": $name: " "$work/errors" | grep -E ': (not )?reused' | cut -c1-400 || true
        if [[ $way == whole ]]; then
            stale=$(packs stale "$work/errors" $name) || stale=unknown
            echo "== the first record of its proof is stale by: $stale"
        fi
        restore
    done
}
