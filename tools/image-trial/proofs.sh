#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
export LC_ALL=C
unset ANTT_CACHE_DIR ANTT RATTLED_PROOF_TIMES MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH RUN_UNDER TIME JOBS
root=$PWD work=${RUNNER_TEMP:?}/images out=$PWD/times lab=$PWD/tools/image-trial
[[ ${GITHUB_REF:?} == refs/heads/trial/twenty-image-build && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
[[ $work == /* && $work/ != "$root/"* && -s $work/started ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 ]]
git diff --exit-code --quiet HEAD --
witness() { python3 -B "$lab/witness.py" "$1" "$work" "$out" "${@:2}"; }

choice() {
    chosen=$(< "$out/winner")
    [[ $chosen == B || $chosen == C ]]
}

# No remote or disk cache. Each compiler has its own Bazel root, including the common-stamp control.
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

prepare() (
    local arm=$1
    local targets=(//compiler/base:base //compiler/syntax:syntax //library/os:os //library/core:core
        //tests/programs/reports:reports //tests/programs/reports/never:never //tests/programs/reports:reports.baseline)
    cd rattle
    [[ ! -e $work/$arm/base ]]
    use_compiler "$arm"
    bazel "$arm" build --output_groups=verdict,crate_theorem "${targets[@]}"
    cmp bazel-bin/rattle "$work/$arm/rattle"
    bazel "$arm" aquery --output=jsonproto \
        "mnemonic(\"Rattle(Logic|Contracts|Theorem|Verdict)\", set(//bazel:checked_logic //bazel:checked_linux_logic ${targets[*]}))" \
        > "$work/$arm/actions.json"
    witness inspect "$arm"
    df -h "$work" | tail -1
)

remove_base() {
    local folder=$work/$1/base
    [[ $1 =~ ^(B|C|control)$ && -d $folder && ! -L $folder && $(realpath "$folder") == "$folder" ]]
    find -P "$folder" -type d -exec chmod u+rwx {} +
    rm -rf -- "$folder"
}

# Real chosen build with the same bytes and its own proof inputs. No measurement flags or stamp changes.
refusals() (
    cd rattle
    use_compiler "$chosen"
    bazel "$chosen" test --nocache_test_results --test_output=errors \
        //tests/prover:refusals_test //tests/prover:refused_records_test //tests/prover/axioms:refusals_test \
        //tests/prover:cutoff_test //tests/prover:unmet_test //tests/config:checked_test \
        //tests/config:effort_test //tests/config:deep_types_test //tests/config:deep_constant_theorem_test
    cmp bazel-bin/rattle "$work/$chosen/rattle"
    echo passed > "$out/refusals"
)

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
        --show "${theorem:-Program.theorem}" "${rests[@]:1}" > "$work/$arm/checked"
    grep -xE 'kernel: (new|proved)|passed' "$work/$arm/checked" > "$out/$arm.rechecked"
    [[ $(paste -sd, "$out/$arm.rechecked") == 'kernel: new,kernel: proved,passed' ]]
    grep -q '^-- it rests on .*; axioms: none' "$work/$arm/checked"
    cmp "$work/A/checked" "$work/$arm/checked"
)

case ${1:?} in
    setup)
        for arm in A B C; do prepare "$arm"; done
        python3 -B "$lab/compare.py" pilot "$work" "$out"
        choice
        ;;
    profile)
        choice
        python3 -B "$lab/compare.py" profile "$work" "$out"
        ;;
    compare)
        choice
        for arm in B C; do
            if [[ $arm != "$chosen" ]]; then remove_base "$arm"; fi
        done
        # Protect time for the large actions, the independent rebuild, and the stack/refusal checks.
        reserve=2900
        if [[ $chosen == C ]]; then reserve=3500; fi
        seconds=$((10400 - $(date +%s) + $(< "$work/started") - reserve))
        python3 -B "$lab/compare.py" measure "$work" "$out" "$seconds"
        ;;
    control)
        choice
        witness copy "$chosen"
        prepare control
        remove_base control
        rm "$work/control/rattle"
        ;;
    refuse)
        choice
        refusals
        ;;
    check)
        choice
        (cd rattle
            use_compiler "$chosen"
            bazel "$chosen" build @antt_src//:antt-core
            file=$(bazel "$chosen" cquery --output=files @antt_src//:antt-core)
            install -m 755 "$work/$chosen/base/execroot/_main/$file" "$work/core"
        )
        recheck A
        recheck "$chosen"
        ;;
    *) exit 2 ;;
esac
git diff --exit-code --quiet HEAD --
