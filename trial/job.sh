#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh STEP [WORD], the steps of .github/workflows/diff.yml. HEAD^ and the three before it are changes to a theorem step
# and to who reads what it leaves:
#
#   HEAD~4  a generated name is looked for from the last one back (AnTT)
#   HEAD~3  a group that the facade gives away isn't copied (AnTT and the facade)
#   HEAD~2  the recheck refuses a folder that has no checked module
#   HEAD~1  with `--no-module-files` a step leaves no file of the modules that it checked
#
# The jobs: `units` has the tests of AnTT's elaborator and of the facade, and plants faults. `arms` builds two compilers, `after`, which is this
# commit's, and `before`, whose image has the first two changes taken out and is otherwise the same. `steps` runs the three largest theorem steps
# just as a build does, by both, with files and without, sampled and not, and then with a wrong function, and also the contracts and typing
# steps of those crates by both. `others` proves some 70 of the compiler's crates by `before`, then by `after` without files and with them,
# and adds up the processor seconds of each kind of step. `gate` runs the tests of the option and of whoever reads the files.
#
# `before` has the build ID of `after`, so that it takes the same inputs. So nothing that this makes may be published or kept but numbers,
# names of functions, hashes, and what a step says of a wrong function.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR ANTT_RECORD RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES ANTT TIME
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS MODULE_FILES
[[ $# -ge 1 && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
root=$PWD out=$PWD/times arms=$PWD/arms work=${RUNNER_TEMP:?}/elaboration
[[ $work =~ ^/[A-Za-z0-9_./-]+$ && "$work/" != "$root/"* ]]
base=1ad9abbf8c5c242a27944cac536a7876306e9d7a
[[ $(git rev-parse HEAD~5) == "$base" ]]
diff -u <(printf '%s\n' .github/workflows/diff.yml trial/job.sh trial/profile/{code,main,perf,x86}.rs trial/{stacks,tool}.py) \
    <(git diff --name-only --no-renames HEAD^ HEAD)
git diff --exit-code --quiet HEAD --
musl=x86_64-unknown-linux-musl
declare -A package=([resolve]=compiler/resolve [proof_terms]=compiler/proving/proof-terms
    [simplify]=compiler/backend/codegen/optimizing/passes/simplify)
stacks() { python3 -IB "$root/trial/stacks.py" "$@"; }
tool() { python3 -IB "$root/trial/tool.py" "$@"; }
said() { echo "== $((($(date +%s) - $(<"$work/began")) / 60)) min: $*"; }
left() { (($(date +%s) - $(<"$work/began") < $1 * 60)); }

# fresh FOLDER: an empty folder, one of this job's own.
fresh() {
    [[ $1 == "$work"/?* || $1 == "$out"/?* ]] || exit 1
    [[ ! -d $1 ]] || chmod -R u+w "$1" # Bazel's outputs are read-only
    rm -rf -- "${1:?}"
    mkdir -p -- "$1"
}

record() {
    perf record -q -o "$2" -F "$1" -e cpu-clock --clockid monotonic --call-graph dwarf,32768 -m 4M -- "${@:3}"
}

# sampled RATE EVERY PROGRAM PREFIX COMMAND...: runs the command, and writes the stacks of all of the program's processes: RATE
# times for each second that a processor works, and of each thread by the clock once in EVERY milliseconds.
sampled() {
    local rate=$1 every=$2 program=$3 prefix=$4 status=0 watch
    rm -f -- "${work:?}/samples" "${prefix:?}-waits.stop"
    "$work/walk" watch "$program" "$prefix-waits" "$every" > "$prefix-waits.log" 2>&1 & watch=$!
    record "$rate" "$work/samples" "${@:5}" || status=$?
    touch "$prefix-waits.stop"
    wait "$watch" || status=$?
    "$work/walk" stacks "$program" "$work/samples" "$prefix" || status=$?
    rm -f -- "${work:?}/samples" "${prefix:?}-waits.stop"
    return "$status"
}

bazel=(bazelisk --ignore_all_rc_files --batch "--output_base=$work/base")
common=(--lockfile_mode=error --repo_contents_cache= --disk_cache= --remote_cache= --incompatible_strict_action_env
    --sandbox_default_allow_network=false --jobs=4 --@rules_rust//rust/toolchain/channel=nightly
    --//bazel:rattle=//:bootstrapped --define=checked=off
    --noshow_loading_progress --noshow_progress --experimental_ui_max_stdouterr_bytes=33554432)

# busy: the seconds that all processors have worked since the machine started.
busy() { awk -v hz="$(getconf CLK_TCK)" '/^cpu / { print int(($2 + $3 + $4 + $7 + $8) / hz) }' /proc/stat; }

elaborator_test() { (cd "$root/antt" && cargo test --locked -p antt-elab --lib -- "$@"); }
facade_test() { (cd "$root/rattle" && bazelisk test --noshow_progress --test_output=errors "$@"); }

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

elaborator)
    (cd antt && rustup toolchain install && cargo fetch --locked)
    said "the lints"
    (cd antt && cargo clippy --locked -p antt-elab --all-targets -- -D warnings) 2>&1 | tail -40
    said "the tests of both changes"
    elaborator_test generated_names filled instances names print 2>&1 | tee "$out/elaborator.log" | tail -60
    said "they pass"
    ;;
facade)
    facade_test //compiler/antt-facade:all 2>&1 | tee "$out/facade.log" | tail -80
    ;;

faults)
    # noticed WHAT FILE OLD NEW WORDS COMMAND...: with this fault the command has to fail, by a test and not because it can't be compiled.
    failed=0
    noticed() {
        local what=$1 status=0
        tool fault "$2" "$3" "$4"
        "${@:6}" > "$work/fault.log" 2>&1 || status=$?
        git checkout -q -- "$2"
        if [[ $status != 0 ]] && grep -qE "$5" "$work/fault.log" && ! grep -qE '^error(\[E[0-9]+\])?: ' <(grep -vE '^error: (test failed|[0-9]+ target)' "$work/fault.log"); then
            said "NOTICED: $what" | tee -a "$out/faults"
        else
            said "NOT NOTICED (status $status): $what" | tee -a "$out/faults"
            tail -60 "$work/fault.log"
            failed=1
        fi
    }
    e=antt/crates/antt-elab/src f=rattle/compiler/antt-facade/src
    noticed 'a generated name is found one place too early' $e/token.rs 'Some(from + n)' 'Some(from + n.saturating_sub(1))' \
        'a_generated_name_is_found_wherever_it_stands' elaborator_test a_generated_name_is_found
    noticed 'the last generated name is never found' $e/token.rs 'let (mut to, mut reach) = (table.len(), 1);' \
        'let (mut to, mut reach) = (table.len().saturating_sub(1), 1);' 'a_generated_name_is_found_wherever_it_stands' elaborator_test a_generated_name_is_found
    ahead=groups_that_are_submitted_ahead_fare_as_those_that_are_waited_for
    noticed 'what a look-up goes by is not written into a group that was given' $e/session/admit.rs \
        'Handed::Given(own) => (own, Set::default()),' 'Handed::Given(own) => return (own, false),' $ahead elaborator_test $ahead
    noticed 'a group that was given counts as one that was not rewritten' $e/session/admit.rs \
        'let (group, has_instances) = self.instances_written_in(tk, handed, &mut copy);' \
        'let given = matches!(handed, Handed::Given(_)); let (group, mut has_instances) = self.instances_written_in(tk, handed, &mut copy); has_instances &= !given;' \
        $ahead elaborator_test $ahead
    noticed 'an entry with a print writes into a group that was given' $e/session/entry.rs \
        'match self.printing.is_some() {' 'match self.printing.is_some() && false {' $ahead elaborator_test $ahead
    noticed 'a check takes a folder that says it has no files' $f/check/no_files.rs '.find(is_marked)' '.find(|it| is_marked(it) && it.as_os_str().is_empty())' \
        'no_files_test' facade_test //compiler/antt-facade:no_files_test
    noticed 'the files are written all the same' $f/check.rs 'true => |_| false,' 'true => |_| true,' \
        'no_files_test' facade_test //compiler/antt-facade:no_files_test
    noticed 'a check begins over files of another' $f/check/no_files.rs 'if entry.map_err(cannot)?.file_name() != MARK {' \
        'if entry.map_err(cannot)?.file_name() == "none" {' 'no_files_test' facade_test //compiler/antt-facade:no_files_test
    exit $failed
    ;;
whole)
    status=0
    timeout 45m bash -c 'cd antt && exec cargo test --locked -p antt-elab --lib' > "$out/whole.log" 2>&1 || status=$?
    echo "$status" > "$out/whole.status"
    tail -30 "$out/whole.log"
    [[ $status == 0 || $status == 124 ]]
    ;;

compiler)
    [[ -n ${GH_TOKEN:-} && ! -e rattle/build ]]
    /usr/bin/time -o "$out/compiler.time" -f %e,%U,%S,%M,%x tools/ci/get-compiler . trial
    unset GH_TOKEN
    cd rattle
    [[ -x build/last && -s build/kept/image ]] || { echo "error: an earlier run's compiler, which has no parts to link"; exit 1; }
    build/rattle --version
    mkdir "$arms"
    install build/rattle "$arms/after"
    ;;
older)
    # What `before` is compiled from, and whether it compiles at all, before anything that takes long. The first trial was red only after that.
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
    (cd antt && rustup toolchain install)
    said "look whether it compiles"
    cd rattle
    (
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
    [[ ! -e build && $(sort -u "$work/swapped" | xargs) == 'antt-elab antt-facade' ]]
    rm -rf -- "${work:?}"/{look,look-target,swapped}
    said "it does"
    ;;
before)
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} && -x $arms/after && -x $work/wrap ]]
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
    cmp <("$arms/after" --version) <(build/before/rattle --version)
    if cmp -s "$arms/after" build/before/rattle; then echo "error: both are the same"; exit 1; fi
    install build/before/rattle "$arms/before"
    sha256sum "$arms"/* | tee "$out/arms"
    ;;
take)
    [[ ! -e rattle/build ]]
    chmod +x "$arms"/{before,after}
    mkdir rattle/build
    cp "$arms/after" rattle/build/rattle
    sha256sum "$arms"/* | tee "$out/arms"
    ;;

perf)
    # The last lets one program of ours read another's stack. If one of them can't be set, what is tried next shows whether it matters.
    sudo sysctl -q -w kernel.perf_event_paranoid=-1 kernel.kptr_restrict=0 kernel.yama.ptrace_scope=0 || :
    if ! perf --version; then
        sudo apt-get -q update
        sudo apt-get -q install -y "linux-tools-$(uname -r)"
        perf --version
    fi
    (cd antt && rustup toolchain install && rustup target add "$musl" &&
        rustc --edition 2024 -O -Dwarnings --target "$musl" -o "$work/walk" "$root/trial/profile/main.rs")
    fresh "$work/spin"
    sampled 47 50 "$work/walk" "$work/spin/spin" "$work/walk" spin 6
    stacks test "$work/spin"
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

pairs | refused | beside)
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
    crate=$2 to=$out/$1
    built=$(realpath rattle/bazel-bin)/${package[$crate]}
    fresh "$to"
    step=theorem
    mapfile -d '' -t env < <(tool env "$work/theorem.command")
    [[ ${#env[@]} -gt 0 ]]

    # run LABEL ARM HOW [OPTION...]: the step with that compiler, alone on the machine, sampled if HOW is `sampled`. Then the hashes of all that it left.
    run() (
        label=$1 arm=$arms/$2 how=$3
        fresh "$work/state"
        tool argv "$work/$step.command" "$arm" "$work/state/out.$step" "${@:4}" > "$work/argv"
        mapfile -d '' -t words < "$work/argv"
        cd "$work/base/execroot/_main"
        status=0
        run=(/usr/bin/time -o "$to/$label.usage" -f "%e,%U,%S,%M,%x" env -i "${env[@]}" RATTLED_PROOF_TIMES=1 "${words[@]}")
        if [[ $how == sampled ]]; then run=(sampled 47 50 "$arm" "$to/$label" "${run[@]}"); fi
        "${run[@]}" > "$work/$label.log" 2>&1 || status=$?
        echo "$status" > "$work/$label.status"
        grep -E '^(antt-time-v1 [0-9]+ check|rattle-time-v1) ' "$work/$label.log" > "$to/$label.log" || :
        grep -vE '^(antt-time-v1|rattle-time-v1|antt-[a-z-]+-v1|stacks|samples|  not told) ' "$work/$label.log" > "$work/$label.said" || :
        (cd "$work/state" && find . -type f -print0 | sort -z | xargs -0 -r sha256sum) > "$work/$label.files"
        grep -v " \./out\.$step\.cache/" "$work/$label.files" > "$work/$label.results" || :
        du -sk "$work/state/out.$step.cache" | cut -f 1 > "$to/$label.kilobytes"
        if [[ $how == sampled ]]; then
            stacks tables "$to/$label" 47 50 > "$to/$label.tables"
            rm -f -- "$to/$label".{frames,nodes,samples,places} "$to/$label-waits".{frames,nodes,samples,threads}
        fi
        said "$label ended with $status: $(tail -1 "$to/$label.usage")"
    )
    wrong=0
    # same WHAT A B: whether both files have the same bytes.
    same() {
        if cmp "$2" "$3"; then echo "same: $1"; else echo "DIFFERENT: $1"; diff "$2" "$3" | head -20; fi | tee -a "$to/compared"
        cmp -s "$2" "$3" || wrong=1
    }
    # empty LABEL: that run has left nothing but the mark.
    empty() {
        if [[ $(grep -o ' \./out\.theorem\.cache/.*' "$work/$1.files") == ' ./out.theorem.cache/no-module-files' ]]; then
            echo "only the mark: $1" | tee -a "$to/compared"
        else
            echo "DIFFERENT: $1 has other files" | tee -a "$to/compared"
            wrong=1
        fi
    }

    if [[ $1 == pairs ]]; then
        # Machines differ, and one machine can get slower. So all run on this one, and each pair lies evenly about the middle.
        run before-1 before sampled
        run without-1 after sampled --no-module-files
        run after-1 after sampled
        run after-2 after plain
        run without-2 after plain --no-module-files
        run before-2 before plain
        for it in {before,after,without}-{1,2}; do
            [[ $(<"$work/$it.status") == 0 && -s $work/$it.results ]] || { echo "$it failed"; tail -40 "$work/$it.said"; exit 1; }
        done
        sha256sum < "$built/$crate.theorem" | cut -c 1-64 > "$work/by-bazel"
        grep ' \./out\.theorem$' "$work/before-1.results" | cut -c 1-64 > "$work/by-before"
        same "the theorem of Bazel's own step, and before" "$work/by-bazel" "$work/by-before"
        same "all files of two runs, before" "$work/before-1.files" "$work/before-2.files"
        same "all files, before and after" "$work/before-1.files" "$work/after-1.files"
        same "all but the modules' files, with them and without" "$work/after-1.results" "$work/without-1.results"
        same "the same once more" "$work/after-1.results" "$work/without-2.results"
        same "what the step says, before and after" "$work/before-1.said" "$work/after-1.said"
        same "what it says, with files and without" "$work/after-1.said" "$work/without-1.said"
        empty without-1
        empty without-2
        grep -c '\.oantt$' "$work/before-1.files" > "$to/files"
        cat "$work/before-1.results" > "$to/results"
        same "all files of two runs, after" "$work/after-1.files" "$work/after-2.files"
    elif [[ $1 == beside ]]; then
        # The two changes to the elaborator count here too, and the option doesn't. What the files cost these steps is in the samples.
        for step in contracts typing; do
            run "$step-before-1" before sampled
            run "$step-after-1" after sampled
            run "$step-after-2" after plain
            run "$step-before-2" before plain
            for it in "$step"-{before,after}-{1,2}; do
                [[ $(<"$work/$it.status") == 0 && -s $work/$it.results ]] || { echo "$it failed"; tail -40 "$work/$it.said"; exit 1; }
            done
            same "all files of two runs, $step, before" "$work/$step-before-1.files" "$work/$step-before-2.files"
            same "all files of two runs, $step, after" "$work/$step-after-1.files" "$work/$step-after-2.files"
            same "all files, $step, before and after" "$work/$step-before-1.files" "$work/$step-after-1.files"
            same "what the step says, $step, before and after" "$work/$step-before-1.said" "$work/$step-after-1.said"
            grep -c '\.oantt$' "$work/$step-after-1.files" > "$to/$step.count" || :
            sha256sum < "$built/$crate.$step" | cut -c 1-64 > "$work/by-bazel"
            if grep -q "^$(<"$work/by-bazel")  \./out\.$step\$" "$work/$step-after-1.results"; then echo "as Bazel's own: $step"; else echo "not as Bazel's own: $step"; fi | tee -a "$to/compared"
        done
    else
        source=rattle/${package[$crate]}/src
        case $crate in
        resolve) fault=("$source/inferred.rt" 'item.generics().lifetimes().len() + index as usize' 'index as usize') ;;
        simplify) fault=("$source/mates.rt" $'            MAX_BUILT\n        }\n    }\n\n    fn built_of' $'            MAX_BUILT + 1\n        }\n    }\n\n    fn built_of') ;;
        proof_terms) fault=("$source/terms/rows.rt" '(hash >> 32) as usize & (self.places.len() - 1)' '(hash >> 32) as usize & self.places.len()') ;;
        esac
        tool fault "${fault[@]}"
        trap 'git -C "$root" checkout -q -- rattle' EXIT
        run after-1 after plain
        run without-1 after plain --no-module-files
        run without-2 after plain --no-module-files
        run after-2 after plain
        run before-1 before plain
        git -C "$root" checkout -q -- rattle
        for it in before-1 {after,without}-{1,2}; do
            if [[ $(<"$work/$it.status") != 1 || -s $work/$it.results ]]; then echo "WRONG: $it wasn't refused" | tee -a "$to/compared"; wrong=1; fi
        done
        cp "$work/before-1.said" "$to/said"
        head -30 "$to/said"
        same "what a refused step says, before and after" "$work/before-1.said" "$work/after-1.said"
        same "what it says, with files and without" "$work/after-1.said" "$work/without-1.said"
        same "what it says in two runs" "$work/without-1.said" "$work/without-2.said"
        empty without-1
        empty without-2
    fi
    tool summary "$to" "$out/lscpu" | tee "$to/summary.json"
    [[ $wrong == 0 ]]
    ;;

many)
    # `old` is the older compiler and `new` this commit's without files. Both make every step, since the compiler is an input of each.
    # `all` is this commit's with files, so it only makes most of the theorems again.
    case $2 in
    old) arm=before files=all ;;
    new) arm=after files=needed ;;
    all) arm=after files=all ;;
    *) exit 2 ;;
    esac
    cp "$arms/$arm" rattle/build/rattle
    cd rattle
    if [[ ! -s $work/labels ]]; then
        # A crate with its tests has its contracts checked in its theorem step, which is that step's other form.
        {
            tool labels ../tools/ci/shares.json 600
            printf '%s\n' //compiler/cli/rattle:rattle.crate //compiler/{base/tests:base,encoding/tests:encoding}_tests.tests
        } > "$work/labels"
    fi
    begun=$(busy) clock=$SECONDS
    "${bazel[@]}" build "${common[@]}" "--define=module_files=$files" "--profile=$work/$2.profile.gz" --output_groups=crate_theorem \
        "--build_event_json_file=$work/$2.events" --experimental_record_metrics_for_all_mnemonics \
        "--target_pattern_file=$work/labels" > "$work/$2.log" 2>&1 || { tail -60 "$work/$2.log"; exit 1; }
    echo "$2,$((SECONDS - clock)),$(($(busy) - begun))" | tee -a "$out/rounds"
    cp "$work/$2.profile.gz" "$out/"
    tool rounds "$work" "$out/rounds.json"
    bin=$(realpath bazel-bin)
    # What each proof step wrote, with the files of the modules.
    (cd "$bin" && find compiler -type f \( -path '*.cache/*' -o -name '*.theorem*' -o -name '*.contracts*' -o -name '*.typing*' \) -print0 |
        LC_ALL=C sort -z | xargs -0 sha256sum) > "$work/$2.files"
    grep -v '\.theorem\.cache/' "$work/$2.files" > "$work/$2.results"
    (cd "$bin" && find compiler -type d -name '*.theorem.cache' -print | sort | while read -r it; do
        echo "$(find "$it" -name '*.oantt' | wc -l) $([[ -e $it/no-module-files ]] && echo marked || echo unmarked) $(du -sk "$it" | cut -f 1) $it"
    done) > "$out/$2.folders"
    cp "$work/$2.results" "$out/"
    said "$2 is done, with $(wc -l < "$work/$2.files") files"
    df -h / | tail -1
    if [[ $2 == all ]]; then
        mapfile -t labels < "$work/labels"
        tool kinds "$bin" "$out/kinds.json" "${labels[@]}"
    fi
    ;;
compare)
    n=$(wc -l < "$work/labels")
    echo "$n crates"
    [[ $(grep -c '\.theorem$' "$work/all.results") -ge $n ]]
    # The option leaves out the modules' files of most theorem steps, and nothing else.
    cmp "$work/all.results" "$work/new.results"
    # The changes to the elaborator leave each file as it was: the theorems, contracts and typing, and all their modules.
    cmp "$work/old.files" "$work/all.files"
    awk '$2 != "unmarked" || $1 == 0 { print "with files wanted:", $0; bad = 1 } END { exit bad }' "$out/old.folders" "$out/all.folders"
    awk '$4 ~ /^compiler\/(antt\/antt|base\/base|encoding\/encoding|proving\/derivation\/derivation)\.theorem\.cache$/ { always++; if ($1 == 0 || $2 != "unmarked") { print; bad = 1 }; next }
        $1 != 0 || $2 != "marked" { print; bad = 1 } END { exit bad || always != 4 }' "$out/new.folders"
    awk '{ files += $1; kilobytes += $3 } END { print files, "files,", int(kilobytes / 1024), "MB" }' "$out/all.folders" | tee "$out/not-written"
    cat "$out/rounds"
    ;;

gate)
    cd rattle
    chmod +x build/rattle
    cd ..
    sudo sysctl --quiet --write kernel.core_pattern=core
    MODULE_FILES=needed tools/ci/tests.py 1 1 --define=checked=off //tests/prover:no_module_files_test //tests/prover:assembly_test \
        //tests/unproved:refusals_test //tests/verdict:command_test || status=$?
    cp results-1-of-1.json "$out/"
    exit "${status:-0}"
    ;;
*) exit 2 ;;
esac
git diff --exit-code --quiet HEAD --
