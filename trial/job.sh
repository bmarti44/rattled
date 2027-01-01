#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh STEP [CRATE], the steps of .github/workflows/diff.yml. It answers one question: what do the three largest theorem
# steps save if they leave no file of the modules that AnTT checked? HEAD^ has that option, and two small changes to AnTT's
# elaborator. The arms:
#
#   A  the compiler with the elaborator as it was before (HEAD~5), with files
#   B  this commit's compiler, with files
#   C  this commit's compiler, with `--no-module-files`
#
# Each crate has a machine of its own and runs A B C C B A there, just as a build runs the step. Without A, whose building has
# failed in both earlier trials, it runs B C C B. tool.py has the rule for what counts as a saving, written before any run.
#
# A has the build ID of B, so that it takes the same inputs. So nothing that this makes may be published or kept but numbers,
# names and hashes.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR ANTT_RECORD RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES ANTT TIME
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS MODULE_FILES
[[ $# -ge 1 && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
root=$PWD out=$PWD/times arms=$PWD/arms work=${RUNNER_TEMP:?}/files
[[ $work =~ ^/[A-Za-z0-9_./-]+$ && "$work/" != "$root/"* ]]
base=1ad9abbf8c5c242a27944cac536a7876306e9d7a
[[ $(git rev-parse HEAD~5) == "$base" ]]
diff -u <(printf '%s\n' .github/workflows/diff.yml trial/{job.sh,tool.py}) <(git diff --name-only --no-renames HEAD^ HEAD)
git diff --exit-code --quiet HEAD --
musl=x86_64-unknown-linux-musl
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
    --noshow_loading_progress --noshow_progress --experimental_ui_max_stdouterr_bytes=33554432)

case "$1" in
check)
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
    mkdir -p "$out" "$work"
    date +%s > "$work/began"
    git rev-parse HEAD HEAD~{1..5} > "$out/commits"
    lscpu > "$out/lscpu"
    grep 'Model name' "$out/lscpu"
    grep -E '^(MemTotal|SwapTotal)' /proc/meminfo > "$out/memory"
    ;;

compiler)
    [[ -n ${GH_TOKEN:-} && ! -e rattle/build ]]
    /usr/bin/time -o "$out/compiler.time" -f %e,%U,%S,%M,%x tools/ci/get-compiler .
    unset GH_TOKEN
    cd rattle
    [[ -x build/last && -s build/kept/image ]] || { echo "error: a published compiler, which has no parts to link"; exit 1; }
    build/rattle --version
    mkdir "$arms"
    install build/rattle "$arms/new"
    ;;
before)
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} && -x $arms/new ]]
    # What A is compiled from, and first whether it compiles at all.
    # AnTT whole, since links lead from its crates to its third_party.
    of() { GIT_INDEX_FILE=$work/older.index git read-tree "$1"; git ls-tree -r -z --name-only "$1" "$2" | GIT_INDEX_FILE=$work/older.index git checkout-index -z --stdin --prefix="$work/older/"; }
    of "$base" antt
    of HEAD rattle/compiler/antt-facade
    git show "$base:rattle/compiler/antt-facade/src/replay.rs" > "$work/older/rattle/compiler/antt-facade/src/replay.rs"
    diff <(git -c core.quotePath=false ls-tree -r --name-only "$base" antt && git -c core.quotePath=false ls-tree -r --name-only HEAD rattle/compiler/antt-facade) \
        <(cd "$work/older" && find antt rattle ! -type d | LC_ALL=C sort)
    nowhere=$(find -L "$work/older" -type l)
    [[ ! $nowhere ]] || { echo "error: these links lead nowhere: $nowhere"; exit 1; }
    git diff --name-only "$base" HEAD~3 -- antt/crates rattle/compiler/antt-facade/src | grep -v '/src/tests/' | tee "$work/changed"
    # Cargo sees this commit's sources, so AnTT's own hash of them is the same in both compilers. Only rustc gets the older ones, of these two crates.
    cat > "$work/wrap" <<END
#!/usr/bin/env bash
args=()
for it in "\$@"; do
    case \$it in
        antt/crates/antt-elab/src/lib.rs | */antt/crates/antt-elab/src/lib.rs) it=\${it%antt/crates/antt-elab/src/lib.rs}older/antt/crates/antt-elab/src/lib.rs; echo antt-elab >> "$work/swapped" ;;
        facade/src/lib.rs | */facade/src/lib.rs) it=\${it%facade/src/lib.rs}older/rattle/compiler/antt-facade/src/lib.rs; echo antt-facade >> "$work/swapped" ;;
    esac
    args+=("\$it")
done
exec "$root/rattle/bootstrap/for-musl.sh" "\${args[@]}"
END
    chmod +x "$work/wrap"
    # Read after bootstrap/steps.sh.
    cat > "$work/older.sh" <<END
eval "new_\$(declare -f lay_out_image)"
lay_out_image() { new_lay_out_image; cp -Rp "$work/older" "\$workspace/older"; }
require_listed_sources() { python3 -IB "$root/trial/tool.py" made_of "\$1" "\$workspace" "$work/changed"; }
END
    (cd antt && rustup toolchain install && rustup target add "$musl")
    said "look whether it compiles"
    (
        cd rattle
        # shellcheck source=/dev/null
        source bootstrap/steps.sh
        # shellcheck source=/dev/null
        source "$work/older.sh"
        workspace=$work/look
        lay_out_image
        cd ../antt
        cargo fetch --manifest-path "$workspace/Cargo.toml" --target "$musl"
        RUSTC_WRAPPER=$work/wrap CARGO_TARGET_DIR=$work/look-target cargo check --release --lib --offline --target "$musl" --manifest-path "$workspace/Cargo.toml"
    )
    [[ $(sort -u "$work/swapped" | xargs) == 'antt-elab antt-facade' ]]
    rm -rf -- "${work:?}"/{look,look-target,swapped}
    said "it does"
    cd rattle
    # shellcheck disable=SC2016
    /usr/bin/time -o "$out/image.time" -f %e,%U,%S,%M,%x bash -euo pipefail -c 'source bootstrap/steps.sh; source "$3"
        export RUSTC_WRAPPER=$1 CARGO_TARGET_DIR=$2 JOBS=4; build_image' - "$work/wrap" "$work/cargo" "$work/older.sh" > "$work/image.log" 2>&1 ||
        { tail -60 "$work/image.log"; exit 1; }
    grep '^made of' "$work/image.log"
    [[ $(sort -u "$work/swapped" | xargs) == 'antt-elab antt-facade' ]]
    tool name build/kept/image "$work/cargo/$musl/release/image" "$work/image"
    (
        # shellcheck source=/dev/null
        source bootstrap/steps.sh
        mkdir build/before
        ln build/stage3/*.object build/before/
        link build/last build/before rattle --image "$work/image"
    ) >> "$work/image.log" 2>&1 || { tail -40 "$work/image.log"; exit 1; }
    cmp <("$arms/new" --version) <(build/before/rattle --version)
    if cmp -s "$arms/new" build/before/rattle; then echo "error: both are the same"; exit 1; fi
    install build/before/rattle "$arms/old"
    sha256sum "$arms"/* | tee "$out/arms"
    ;;
take)
    [[ ! -e rattle/build ]]
    chmod +x "$arms"/*
    mkdir rattle/build
    cp "$arms/new" rattle/build/rattle
    sha256sum "$arms"/* | tee "$out/arms"
    [[ -e $arms/old ]] || echo "the older compiler is missing" | tee "$out/no-older"
    ;;
build)
    crate=$2 label=//${package[$2]}:$2
    said "the theorem of $crate, as a build makes it"
    cd rattle
    "${bazel[@]}" build "${common[@]}" --output_groups=crate_theorem "$label" > "$work/build.log" 2>&1 || { tail -60 "$work/build.log"; exit 1; }
    "${bazel[@]}" aquery "${common[@]}" --output=jsonproto "mnemonic(\"Rattle(Theorem|Contracts|Typing)\", $label)" > "$work/aquery" 2> "$work/aquery.log" ||
        { tail -20 "$work/aquery.log"; exit 1; }
    for it in theorem contracts typing; do tool command "$work/aquery" "$it" "$work/$it.command"; done
    exec=$work/base/execroot/_main
    [[ -d $exec/compiler && -s $(realpath bazel-bin)/${package[$crate]}/$crate.theorem ]]
    said "all is there"
    df -h / | tail -1
    ;;

pairs)
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
    crate=$2 to=$out/runs
    built=$(realpath rattle/bazel-bin)/${package[$crate]}
    fresh "$to"
    mapfile -d '' -t env < <(tool env "$work/theorem.command")
    [[ ${#env[@]} -gt 0 ]]
    declare -A compiler=([A]=old [B]=new [C]=new)
    order=(A1 B1 C1 C2 B2 A2)
    [[ -e $arms/old ]] || order=(B1 C1 C2 B2)

    # run LABEL: the step in that arm, alone on the machine. Then the hashes of all that it left.
    run() (
        label=$1 more=()
        [[ $label != C* ]] || more=(--no-module-files)
        fresh "$work/state"
        tool argv "$work/theorem.command" "$arms/${compiler[${label:0:1}]}" "$work/state/out.theorem" "${more[@]}" > "$work/argv"
        mapfile -d '' -t words < "$work/argv"
        cd "$work/base/execroot/_main"
        sync # so that no run pays for what the one before has written
        status=0
        tool busy > "$to/$label.busy"
        /usr/bin/time -o "$to/$label.usage" -f "%e,%U,%S,%M,%x" env -i "${env[@]}" RATTLED_PROOF_TIMES=1 "${words[@]}" > "$work/$label.log" 2>&1 || status=$?
        tool busy >> "$to/$label.busy"
        sync
        tool busy >> "$to/$label.busy"
        grep -E '^(antt-time-v1|rattle-time-v1|proof-family-v1) ' "$work/$label.log" > "$to/$label.log" || :
        grep -vE '^(rattle-time-v1|proof-family-v1|antt-[a-z-]+-v1) ' "$work/$label.log" > "$to/$label.said" || :
        (cd "$work/state" && find . -type f -print0 | sort -z | xargs -0 -r sha256sum) > "$work/$label.files"
        grep -v ' \./out\.theorem\.cache/' "$work/$label.files" > "$to/$label.results" || :
        grep ' \./out\.theorem\.cache/' "$work/$label.files" > "$work/$label.cache" || :
        echo "$(wc -l < "$work/$label.cache"),$(du -sk "$work/state/out.theorem.cache" | cut -f 1),$(sha256sum < "$work/$label.cache" | cut -c 1-64)" > "$to/$label.cache"
        [[ $label != C* ]] || cut -c 67- "$work/$label.cache" > "$to/$label.left"
        said "$label ended with $status: $(tail -1 "$to/$label.usage")"
        if [[ $status != 0 ]]; then tail -40 "$to/$label.said"; fi
    )
    sha256sum < "$built/$crate.theorem" | cut -c 1-64 > "$to/by-bazel"
    for it in "${order[@]}"; do run "$it"; done
    tool judge "$to" "$crate" "$out/lscpu" "$out/verdict.json"
    ;;
*) exit 2 ;;
esac
git diff --exit-code --quiet HEAD --
