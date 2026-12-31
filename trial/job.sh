#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# job.sh STEP, the steps of .github/workflows/diff.yml. Its two parts run on a machine each:
#
#   profile:  check perf walker acquire profile
#   replay:   check perf replay acquire measure
#
# The profile: where do the four processors' time and the threads' waiting go in a whole theorem step, by function and caller? The
# compiler is the ordinary one. It keeps no frame pointers, so perf copies a piece of the stack with each sample, and
# trial/profile finds the callers afterwards. A second look by the clock says what waiting threads wait for.
#
# The replay: what share of a theorem step is the work of AnTT's everyday kernel, `judge`, and what do two of its habits cost? A compiler whose
# kernel writes down each task and answer proves three crates. Then the unchanged kernel and three variants get the same
# tasks again, one after another, and have to give the same answers, byte for byte. In those are the verdict, its text, the
# limit that was met, the steps, the most bytes held and what was read.
#
#   base   the kernel of the parent
#   reads  the table of what a task has read keeps its room between tasks (reads.patch)
#   code   so does the room for lowered code, up to 8 MiB (code.patch)
#   both   the two together
#
# The compiler here has the build ID of the ordinary one, so that it takes the same inputs. So nothing that this makes may be
# published or kept, and the tasks stay on this machine. Only `times` leaves it, which holds numbers and names of functions.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR ANTT_RECORD RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES ANTT TIME
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS
[[ $# == 1 && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
root=$PWD out=$PWD/times work=${RUNNER_TEMP:?}/kernel
[[ $work =~ ^/[A-Za-z0-9_./-]+$ && "$work/" != "$root/"* ]]
parent=4199a518f323ce40947a898f6ff765cf37e82ef1
seed=rattle-dcb64ea5484a4558
musl=x86_64-unknown-linux-musl
[[ $(git show -s --format=%P HEAD) == "$parent" ]]
diff -u <(printf '%s\n' .github/workflows/diff.yml trial/{arm.sh,code.patch,job.sh} \
    trial/profile/{code,main,perf,x86}.rs trial/{reads.patch,record.patch} \
    trial/replay/Cargo.toml trial/replay/src/{damage,frame,main,prof,stats}.rs \
    trial/{stacks.py,tools.py,toy.answers,toy.py}) \
    <(git diff --name-only --no-renames "$parent" HEAD)
git diff --exit-code --quiet HEAD --
tools() { python3 -IB "$root/trial/tools.py" "$@"; }
stacks() { python3 -IB "$root/trial/stacks.py" "$@"; }

# sampled PROGRAM PREFIX COMMAND...: runs the command, and writes the stacks of all of the program's processes.
rate=47 every=50
sampled() {
    local program=$1 prefix=$2 status=0 watch
    "$work/walk" watch "$program" "$prefix-waits" "$every" > "$prefix-waits.log" 2>&1 & watch=$!
    perf record -q -o "$work/samples" -F "$rate" -e cpu-clock --clockid monotonic --call-graph dwarf,32768 -m 4M -- "${@:3}" || status=$?
    touch "$prefix-waits.stop"
    wait "$watch" || status=$?
    ls -l "$work/samples"
    "$work/walk" stacks "$program" "$work/samples" "$prefix" || status=$?
    rm -f -- "$work/samples"
    cat "$prefix-waits.log"
    return "$status"
}

crates=(resolve proof_terms simplify)
declare -A package=([resolve]=compiler/resolve [proof_terms]=compiler/proving/proof-terms
    [simplify]=compiler/backend/codegen/optimizing/passes/simplify)

case "$1" in
check)
    [[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} && ! -e rattle/build && ! -e $out && ! -e $work ]]
    mkdir "$out" "$work"
    git rev-parse HEAD HEAD^ HEAD:rattle HEAD:antt HEAD:x86-model HEAD:tools/ci > "$out/inputs"
    git ls-files -s trial .github/workflows/diff.yml > "$out/scripts"
    for patch in record reads code; do git apply --check "trial/$patch.patch"; done
    exit ;;
perf)
    # A machine without it still gives the times.
    # (the last lets one program of ours read another's stack)
    sudo sysctl -q -w kernel.perf_event_paranoid=-1 kernel.kptr_restrict=0 kernel.yama.ptrace_scope=0 || :
    perf --version || { sudo apt-get -q update && sudo apt-get -q install -y "linux-tools-$(uname -r)"; } > "$work/apt.log" 2>&1 || tail -5 "$work/apt.log"
    if perf record -q -o "$work/try" -F 997 -e cpu-clock --call-graph fp -- sha256sum /usr/bin/python3 > /dev/null 2>&1; then
        echo yes > "$out/perf"
    else
        echo no > "$out/perf"
    fi
    perf stat -e instructions:u,cycles:u true > "$out/counters" 2>&1 || :
    cat "$out/perf" "$out/counters"
    exit ;;
replay)
    lscpu > "$out/lscpu"
    lscpu -p=CPU,CORE > "$out/cores"
    grep -E '^(MemTotal|SwapTotal)' /proc/meminfo > "$out/memory"
    uname -r > "$out/system"
    cat /sys/kernel/mm/transparent_hugepage/enabled >> "$out/system"
    (cd antt && rustup toolchain install && rustup target add "$musl" && cargo fetch --locked --target "$musl")
    JOBS=4 bash trial/arm.sh "$work/arms/base"
    python3 -IB trial/toy.py > "$work/toy"
    "$work/arms/base/run" run < "$work/toy" | tee "$work/toy.txt"
    grep -qx 'frames 3, other than recorded 0' "$work/toy.txt"
    exit ;;
walker)
    [[ $(<"$out/perf") == yes ]]
    lscpu > "$out/lscpu"
    grep -E '^(MemTotal|SwapTotal)' /proc/meminfo > "$out/memory"
    uname -r > "$out/system"
    (cd antt && rustup toolchain install && rustup target add "$musl" &&
        rustc --edition 2024 -O -Dwarnings --target "$musl" -o "$work/walk" "$root/trial/profile/main.rs")
    mkdir "$work/try"
    sampled "$work/walk" "$work/try/spin" "$work/walk" spin 6
    stacks test "$work/try"
    exit ;;
acquire)
    [[ -n ${GH_TOKEN:-} && ! -e rattle/build ]]
    # LAST is given, so this makes stage 3 even if there is a finished compiler. That leaves the parts to link another image to.
    /usr/bin/time -o "$out/acquire.time" -f %e,%U,%S,%M,%x tools/ci/get-compiler . trial "$seed"
    unset GH_TOKEN
    cd rattle
    [[ $(<build/built-with) == "$seed" ]]
    echo '164baff05148da225a38407a2ef39812867ad330f815450d315ae84e9ec4a6a2  build/last' | sha256sum -c -
    cmp build/stage3/rattle build/rattle
    if [[ -f build/antt ]]; then chmod +x build/antt; fi
    sha256sum build/{last,rattle} build/kept/image > "$out/ordinary.sha256"
    exit ;;
measure | profile) ;;
*) exit 2 ;;
esac

[[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
(cd rattle && sha256sum --check --quiet "$out/ordinary.sha256")
began=$SECONDS
said() { echo "== $(((SECONDS - began) / 60)) min: $*"; }
left() { (( SECONDS - began < $1 * 60 )); }
report() { tools summary "$out" > "$work/summary.json" && mv "$work/summary.json" "$out/summary.json"; }

# inputs JOBS: what each theorem step reads, made by the ordinary compiler.
inputs() {
    local crate devs=()
    local common=(--lockfile_mode=error --repo_contents_cache= --disk_cache= --remote_cache= --incompatible_strict_action_env
        --sandbox_default_allow_network=false --jobs="$1" --@rules_rust//rust/toolchain/channel=nightly
        --//bazel:rattle=//:bootstrapped --define=checked=off
        --noshow_loading_progress --noshow_progress --experimental_ui_max_stdouterr_bytes=33554432)
    if [[ -f rattle/build/antt ]]; then common+=(--//bazel:antt=//:build/antt); fi
    for crate in "${crates[@]}"; do devs+=("//${package[$crate]}:$crate.dev"); done
    said "the inputs of three theorem steps"
    (cd rattle && bazelisk --ignore_all_rc_files --batch --output_base="$work/base" build "${common[@]}" "${devs[@]}") \
        > "$work/inputs.log" 2>&1 || { tail -60 "$work/inputs.log"; exit 1; }
}

# theorem CRATE LABEL COMPILER [VARIABLE...]: the crate's theorem step, as its author runs it, alone on the machine. Then the hashes of what
# it wrote. The compiler's processes are sampled if the label is `profiled`.
theorem() (
    dev=$(realpath rattle/bazel-bin)/${package[$1]}/$1.dev
    [[ $dev == "$work/base/execroot/"* && $(grep -cE '^\./\S+ theorem --threads "\$\(nproc\)" ' "$dev") == 1 ]]
    sed -E "s|^\./\S+ theorem |$3 theorem |" "$dev" > "$work/$1-$2.sh"
    mkdir "$work/state"
    cd "$dev.runfiles/_main"
    status=0
    run=(/usr/bin/time -o "$out/theorem-$1-$2.usage" -f "%e,%U,%S,%M,%x"
        env "${@:4}" RATTLE_DEV_STATE="$work/state" RATTLED_PROOF_TIMES=1 bash "$work/$1-$2.sh")
    if [[ $2 == profiled ]]; then run=(sampled "$3" "$out/$1" "${run[@]}"); fi
    "${run[@]}" > "$work/theorem.log" 2>&1 || status=$?
    if [[ $2 == profiled ]]; then grep -E '^(stacks|samples|  not told|-rw)|lost' "$work/theorem.log" | tee "$out/$1.walk" || :; fi
    # (of the log, the lines with the times and no other)
    grep -E '^(antt-time-v1 [0-9]+ check|rattle-time-v1) ' "$work/theorem.log" > "$out/theorem-$1-$2.log" || :
    if [[ $status != 0 ]]; then tail -40 "$work/theorem.log"; exit "$status"; fi
    (cd "$work/state/theorem.cache" && find . -type f -print0 | sort -z | xargs -0 sha256sum) > "$work/$1-$2.files"
    rm -rf -- "$work/state"
)

if [[ $1 == profile ]]; then
    inputs 4
    df -h / "$work" | tail -2
    for crate in simplify proof_terms resolve; do
        if ! left 75; then echo "no time for $crate"; continue; fi
        said "$crate, with samples"
        theorem "$crate" profiled "$root/rattle/build/rattle"
        stacks tables "$out/$crate" "$rate" "$every" > "$out/$crate.txt"
        head -12 "$out/$crate.txt"
        gzip -9 "$out/$crate".{frames,nodes,samples,places} "$out/$crate-waits".{frames,nodes,samples,threads}
        if left 80; then
            said "$crate, without"
            theorem "$crate" ordinary "$root/rattle/build/rattle"
            if cmp "$work/$crate-ordinary.files" "$work/$crate-profiled.files"; then echo same; else echo different; fi > "$out/$crate.same"
        fi
        report
    done
    cat "$out/summary.json"
    du -sh "$out"
    (cd rattle && sha256sum --check --quiet "$out/ordinary.sha256")
    git diff --exit-code --quiet HEAD --
    exit
fi

# The image of the ordinary compiler, but for the kernel's sources, which are those with the recorder. Cargo doesn't see that, and
# AnTT's own hash of its sources covers the checkout. So both compilers say that they are the same.
recording_image() {
    git archive HEAD^ antt/kernels/judge | tar -xf - -C "$work"
    (cd "$work" && GIT_CEILING_DIRECTORIES=$(dirname "$work") git apply --whitespace=nowarn "$root/trial/record.patch")
    cat > "$work/wrap" <<END
#!/usr/bin/env bash
args=()
for it in "\$@"; do
    case \$it in
        *kernels/judge/src/lib.rs) args+=("$work/antt/kernels/judge/src/lib.rs"); echo "\$it" >> "$work/swapped" ;;
        *) args+=("\$it") ;;
    esac
done
exec "$root/rattle/bootstrap/for-musl.sh" "\${args[@]}"
END
    chmod +x "$work/wrap"
    cd rattle
    # shellcheck disable=SC2016
    /usr/bin/time -o "$out/image.time" -f %e,%U,%S,%M,%x bash -euo pipefail -c 'source bootstrap/steps.sh
        export RUSTC_WRAPPER=$1 CARGO_TARGET_DIR=$2 JOBS=2; build_image' - "$work/wrap" "$work/cargo" > "$work/image.log" 2>&1
    [[ $(wc -l < "$work/swapped") == 1 ]]
    tools name build/kept/image "$work/cargo/$musl/release/image" "$work/image"
    rm -rf -- "$work/cargo"
    (
        # shellcheck source=/dev/null
        source bootstrap/steps.sh
        mkdir build/recording
        ln build/stage3/*.object build/recording/
        link build/last build/recording rattle --image "$work/image"
    ) >> "$work/image.log" 2>&1
    cmp <(build/rattle --version) <(build/recording/rattle --version)
    ! cmp -s build/rattle build/recording/rattle
}

arms() {
    bash trial/arm.sh "$work/arms/reads" reads.patch
    bash trial/arm.sh "$work/arms/code" code.patch
    bash trial/arm.sh "$work/arms/both" reads.patch code.patch
    bash trial/arm.sh "$work/arms/pointers" -Cforce-frame-pointers=yes
}

(recording_image) & image=$!
(arms > "$work/arms.log" 2>&1) & variants=$!

inputs 2
wait "$variants" || { tail -40 "$work/arms.log"; exit 1; }
grep run "$work/arms.log" | sed 's|  .*/arms/|  |' > "$out/arms.sha256"
wait "$image" || { tail -40 "$work/image.log"; exit 1; }
said "all is built"
df -h / "$work" | tail -2

# lane CPU CRATE ARM...: replays one after another on one processor.
lane() {
    local cpu=$1 crate=$2 arm k=0
    for arm in "${@:3}"; do
        k=$((k + 1))
        taskset -c "$cpu" "$work/arms/$arm/run" run < "$work/$crate.record" > "$out/replay-$crate-$arm-$k.txt"
    done
}

# Two processors that share no core.
read -r one two < <(awk -F, '!/^#/ && !seen[$2]++ { printf "%s ", $1 } END { print "" }' "$out/cores")
[[ $one =~ ^[0-9]+$ && $two =~ ^[0-9]+$ ]]

for crate in "${crates[@]}"; do
    left 55 || { echo "no time for $crate"; continue; }
    said "$crate, recorded"
    theorem "$crate" recorded "$root/rattle/build/recording/rattle" ANTT_RECORD="$work/$crate.record"
    # Each process that asks a kernel writes a file of its own. The theorem's is by far the largest, and `bytes` shows the others.
    stat -c '%s %n' "$work/$crate.record".* | sort -rn > "$work/$crate.records"
    awk '{ print $1 }' "$work/$crate.records" > "$out/$crate.bytes"
    mv "$(head -1 "$work/$crate.records" | cut -d ' ' -f 2-)" "$work/$crate.record"
    if [[ $crate == resolve ]]; then
        said "resolve's tasks once, for the first numbers"
        lane "$one" resolve base
        mv "$out/replay-resolve-base-1.txt" "$out/replay-resolve-alone-1.txt"
        report
        cat "$out/summary.json"
    fi
done

said "the variants, two replays at a time on processors $one and $two"
(lane "$one" resolve base reads code both both code reads base) & a=$!
(
    for crate in proof_terms simplify; do
        if [[ -f $work/$crate.record ]]; then lane "$two" "$crate" base both both base; fi
    done
) & b=$!
wait "$a"
wait "$b"
report
cat "$out/summary.json"

profile() {
    local data=$work/perf-$1
    perf record -q -o "$data.data" -F 997 -e cpu-clock --call-graph fp -- \
        "$work/arms/pointers/run" run < "$work/$1.record" > "$out/profiled-$1.txt"
    # (an older perf doesn't know the option)
    perf script -i "$data.data" --no-demangle --no-inline -F ip,sym,symoff,dso > "$data.script" ||
        perf script -i "$data.data" --no-inline -F ip,sym,symoff,dso > "$data.script"
    tools top "$data.script" "$work/arms/pointers/run" > "$out/profile-$1.txt"
    rm -f "$data.data" "$data.script"
}

if [[ $(<"$out/perf") == yes ]] && left 92; then
    said "where the time of the tasks goes"
    jobs=()
    for crate in "${crates[@]}"; do
        if [[ -f $work/$crate.record ]]; then
            (profile "$crate") 2> "$work/perf-$crate.log" & jobs+=("$! $crate")
        fi
    done
    for job in "${jobs[@]}"; do
        if wait "${job% *}"; then head -32 "$out/profile-${job#* }.txt"; else tail -5 "$work/perf-${job#* }.log"; fi
    done
fi

# What the recorder itself costs, and that it changes nothing in what the step writes.
if left 98; then
    said "resolve with the ordinary compiler"
    theorem resolve ordinary "$root/rattle/build/rattle"
    if cmp "$work/resolve-ordinary.files" "$work/resolve-recorded.files"; then echo same; else echo different; fi > "$out/files"
    wc -l < "$work/resolve-ordinary.files" >> "$out/files"
fi
report
cat "$out/summary.json"
(cd rattle && sha256sum --check --quiet "$out/ordinary.sha256")
git diff --exit-code --quiet HEAD --
python3 -IB -c 'import json, sys; sys.exit(len(json.load(open(sys.argv[1]))["problems"]) > 0)' "$out/summary.json"
