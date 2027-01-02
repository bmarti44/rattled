#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh STAGE, on a machine that is thrown away. Nothing here goes into main.
#
# Three builds are timed: `old` has the image of main's own run, `buffers` is the branch without the remembered count, and `names` is the branch.
# A fourth, `one`, holds all three forms, so that the stamp of the prover is the same and every byte can be compared.
set -eEuo pipefail
trap 'echo "job.sh: line $LINENO ended with $?" >&2' ERR
umask 077
export LC_ALL=C
unset NAMES_FORM NAMES_TIMED RUN_UNDER ANTT_CACHE_DIR ANTT_RECORD ENGINE_WRITE ENGINE_REPLAY RATTLED_PROOF_TIMES ANTT TIME
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS MODULE_FILES
[[ ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ ${GITHUB_REF:?} == refs/heads/trial/names-2 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 ]]
root=$PWD work=${RUNNER_TEMP:?}/names out=$PWD/times here=tools/ci/trial_names
[[ $work =~ ^/[A-Za-z0-9_./-]+$ && "$work/" != "$root/"* ]]
base=51d203163d8ddfee8e1acf7bab4550d4b9fff04a
musl=x86_64-unknown-linux-musl
files=(.github/workflows/diff.yml "$here"/{control.py,forms.py,forms_test.py,install.py,job.sh,main.py,same.py,tape.rs,times.py,words.py})
git merge-base --is-ancestor "$base" HEAD^
git diff --exit-code --quiet HEAD --
diff -u <(printf '%s\n' "${files[@]}") <(git diff --name-only --no-renames HEAD^ HEAD)
# Neither kernel differs, nor anything that says how an image is built.
git diff --exit-code --quiet "$base" HEAD^ -- antt/kernels rattle/bootstrap antt/Cargo.lock antt/Cargo.toml

# sources FORM: the branch's sources, changed for this form.
sources() {
    local src=$work/$1/src
    mkdir -p "$src/rattle/build/stage2"
    git archive HEAD^ antt rattle/bootstrap/image rattle/bootstrap/image.sh rattle/bootstrap/for-musl.sh \
        rattle/bazel/rust.bzl rattle/compiler/antt-facade/src rattle/third_party/llvm-libc/bootstrap/image | tar xf - -C "$src"
    case $1 in
    names) ;;
    buffers)
        python3 -IB - "$src/antt/crates/antt-elab/src/scope/exports.rs" <<'PY'
import sys
from pathlib import Path

path = Path(sys.argv[1])
text = path.read_text()
before = "*self.1.parameters.get_or_init(count)"
assert text.count(before) == 1
path.write_text(text.replace(before, "count()"))
PY
        ;;
    one)
        python3 -IB "$here/control.py" "$src"
        python3 -IB "$here/install.py" "$src"
        ;;
    *) return 2 ;;
    esac
    cp "$work/base/rattle/build/stage2/"{antt.shims,rattle.imports} "$src/rattle/build/stage2/"
}

# linked FORM IMAGE: main's objects with this image.
linked() (
    cd "$work/base/rattle"
    # shellcheck disable=SC1091 # it is in the checkout of main
    source bootstrap/steps.sh
    mkdir "build/$1"
    ln build/stage3/*.object "build/$1/"
    link build/last "build/$1" rattle --image "$2"
    mkdir -p "$work/$1"
    mv "build/$1/rattle" "$work/$1/rattle"
    # It runs. But on Linux it doesn't name its prover, so the image's own id says which one this is.
    NAMES_FORM=names "$work/$1/rattle" --version
    readelf --notes "$2" | sed -n 's/^ *Build ID: //p' > "$out/$1.id"
    grep -Exq '[0-9a-f]{40}' "$out/$1.id"
    sha256sum "$2" "$work/$1/rattle" > "$out/$1.sha256"
)

image() {
    sources "$1"
    (
        cd "$work/$1/src/rattle"
        bash -euo pipefail -c 'source bootstrap/image.sh
            export CARGO_TARGET_DIR=$1 JOBS=4
            # As get-compiler does it, since build_image uses Cargo offline.
            lay_out_image
            manifest=$PWD/$workspace/Cargo.toml
            (cd ../antt && cargo fetch --manifest-path "$manifest" --target "$musl")
            build_image' - "$work/$1/target"
    )
    mv "$work/$1/target/$musl/release/image" "$work/$1/image"
    linked "$1" "$work/$1/image"
    rm -rf -- "$work/$1/target" "$work/$1/src"
}

bazel() {
    local command=$1
    shift
    (cd rattle && bazelisk --ignore_all_rc_files --batch "--output_base=$work/cache" "$command" \
        --lockfile_mode=error --repo_contents_cache= --disk_cache= --remote_cache= --incompatible_strict_action_env \
        --sandbox_default_allow_network=false --jobs=4 --@rules_rust//rust/toolchain/channel=nightly \
        --//bazel:rattle=//:bootstrapped --define=checked=off --noshow_loading_progress --noshow_progress \
        --experimental_ui_max_stdouterr_bytes=33554432 "$@")
}

# recheck FOLDER KERNEL: antt-core checks all again that the verdict in this pass's folder rests on, in the order that Bazel names in its
# own list. That list has the places of Bazel's own build, so each folder is taken here by its name.
recheck() (
    made=$1/local_items.baseline.verdict inputs=()
    [[ -s $made && ! -s $made.axioms ]]
    mapfile -t rests < "$work/rests_on"
    for it in "${rests[@]:1}"; do
        [[ -d $1/${it##*/} ]] || { echo "this pass has no ${it##*/}" >&2; exit 1; }
        inputs+=("$1/${it##*/}")
    done
    [[ ${#inputs[@]} -ge 4 && ${inputs[-1]} == "$made.cache" ]]
    theorem=$(grep -rahoE "Program\.piece'[0-9]+\.theorem" "${inputs[-1]}" | sort -u || true)
    status=0
    "$(<"$work/core")" --kernel "$2" -j 4 --step-limit 400000000000 --memory-limit 256GiB --arena-nodes 4000000000 \
        --allow-native-ext nat,char,string --allow-axioms Prim.Axiom.ac,Prim.Axiom.lem --show "${theorem:-Program.theorem}" "${inputs[@]}" \
        2> "$work/said" || status=$?
    cat "$work/said" >&2
    # As in verdict.sh: it has accepted all, and can't print a large table.
    if [[ $status == 3 ]] && grep -q '^antt-core: all was accepted, but these are too large to print' "$work/said"; then
        echo passed
    else
        exit "$status"
    fi
)

main() {
    sha256sum --check --quiet "$out/inputs"
    python3 -B "$here/main.py" "$1" "$work" "$out"
}

date -u
case "$1" in
check)
    mkdir "$out" "$work"
    tools/ci/make-room 8
    git log --format='%H %s' "$base..HEAD" > "$out/commits"
    lscpu > "$out/cpu"
    sha256sum "${files[@]}" > "$out/inputs"
    python3 -B "$here/forms_test.py"
    (cd antt && rustup toolchain install && rustup target add "$musl")
    ;;
tests)
    (
        cd antt
        export CARGO_TARGET_DIR=$work/units CARGO_INCREMENTAL=0 CARGO_PROFILE_DEV_DEBUG=0
        cargo test --locked -p antt-elab --lib -- scope::exports:: a_guess_of_the_size_changes_no_group 2>&1 | tee "$work/elab.log"
        cargo test --locked -p antt-terms --lib -- globals:: 2>&1 | tee "$work/terms.log"
        cargo test --locked -p antt-text --test antt_text_doors -- a_promise_is_kept_or_withdrawn 2>&1 | tee "$work/doors.log"
        for name in a_spelling_finds_exactly_its_rows_in_insertion_order the_parameter_count_follows_insertions_and_late_rows \
            a_guess_of_the_size_changes_no_group; do grep -q "$name ... ok" "$work/elab.log"; done
        grep -q 'a_shelf_counts_a_shared_spelling_once_until_its_last_owner_leaves ... ok' "$work/terms.log"
        for name in racing_promises_report_the_first_conflict_and_keep_one_whole_group \
            a_reader_beside_sees_a_promise_come_and_go_as_a_whole; do grep -q "$name ... ok" "$work/doors.log"; done
        grep -hE '^test result' "$work"/{elab,terms,doors}.log > "$out/tests"
    )
    rm -rf -- "$work/units"
    ;;
compiler)
    git worktree add --quiet --detach "$work/base" "$base"
    seed=$(gh release view toolchain --repo "$GITHUB_REPOSITORY" --json assets \
        --jq '.assets | sort_by(.createdAt)[].name | select(endswith(".sha256")) | rtrimstr(".sha256")' | tail -1)
    [[ $seed =~ ^rattle-[0-9a-f]+$ ]]
    "$work/base/tools/ci/get-compiler" "$work/base" trial "$seed"
    unset GH_TOKEN
    cd "$work/base/rattle/build"
    cmp stage3/rattle rattle
    sha256sum last rattle kept/image stage2/{antt.shims,rattle.imports} > "$out/main.sha256"
    ;;
images)
    cp "$work/base/rattle/build/kept/image" "$work/old.image"
    linked old "$work/old.image"
    cmp "$work/old/rattle" "$work/base/rattle/build/rattle"
    for form in buffers names one; do
        image "$form"
        date -u
    done
    [[ $(cat "$out"/{old,buffers,names,one}.id | sort -u | wc -l) == 4 ]]
    ;;
inputs)
    mkdir rattle/build
    cp "$work/old/rattle" rattle/build/rattle
    bazel test --test_output=errors //compiler/antt-facade:stacks_test //compiler/antt-facade:definitions_test
    bazel build --output_groups=+verdict //tests/language/local_items:local_items.baseline
    cp "$work"/cache/execroot/_main/bazel-out/*/bin/tests/language/local_items/local_items.baseline.verdict.rests_on "$work/rests_on"
    bazel aquery --output=jsonproto \
        'mnemonic("Rattle(Logic|Contracts|Theorem|Verdict)", set(//bazel:checked_logic //bazel:checked_linux_logic //library/core:core //tests/language/local_items:local_items.baseline))' > "$work/actions.json"
    bazel build @antt_src//:antt-core
    realpath "$work/cache/execroot/_main/$(bazel cquery --output=files @antt_src//:antt-core)" > "$work/core"
    echo yes > "$out/prepared"
    ;;
times | same | words | tape)
    main "$1"
    ;;
recheck)
    for form in old names; do
        recheck "$(echo "$work"/pass-[13]-"$form")" both > "$work/$form.checked"
        grep -xE 'kernel: (new|proved)|passed' "$work/$form.checked" > "$out/$form.rechecked"
        [[ $(paste -sd, "$out/$form.rechecked") == 'kernel: new,kernel: proved,passed' ]]
    done
    cmp <(grep -v '^time' "$work/old.checked") <(grep -v '^time' "$work/names.checked")
    ;;
*) exit 2 ;;
esac
date -u
cd "$root"
git diff --exit-code --quiet HEAD --
