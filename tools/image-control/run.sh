#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Only the unfinished C commands of 53248892623. Use the very same AnTT tree.
set -euo pipefail
group=${1:?} root=$PWD work=${RUNNER_TEMP:?}/image-control
[[ $(git rev-parse HEAD) == "${GITHUB_SHA:?}" ]]
[[ $(git rev-parse HEAD:antt) == 7cbe39426421b2bbb0d1a9d2ada401bde4aa7d79 ]]
[[ $(uname -sm) == 'Linux x86_64' && $(nproc) == 4 ]]
git diff --quiet HEAD -- antt
unset RUSTFLAGS CARGO_ENCODED_RUSTFLAGS ANTT ANTT_CACHE_DIR RUSTC_WRAPPER RUSTC_WORKSPACE_WRAPPER
export LC_ALL=C CARGO_INCREMENTAL=0 CARGO_BUILD_JOBS=4
out=$root/results/$group
mkdir -p "$out"
cd antt

if [[ $group == prepare ]]; then
    mkdir "$work"
    rustup toolchain install
    rustc -vV | tee "$out/toolchain"
    lscpu > "$out/cpu"
    git rev-parse HEAD:antt > "$out/antt"
    sha256sum Cargo.lock devloop.sh tools/cfg/*.toml > "$out/inputs"
    cargo fetch --locked --target x86_64-unknown-linux-gnu
    exit 0
fi

# RUSTFLAGS masks Cargo's configured flags. Take the additional cfg from its pinned file.
cfg() {
    local value
    value=$(sed -n 's/^rustflags = \["\(.*\)"\]$/\1/p' "tools/cfg/$1.toml")
    [[ $value == "--cfg=antt_${1//-/_}" ]] || return 1
    flags+=("$value")
}

# The normal tests use the gate's dev library overrides plus C's four elaborator units.
# The other six commands have only C's CPU setting and their own original modes.
opts=()
flags=(-Ctarget-cpu=x86-64-v3)
case $group in
    deep|limits|cli)
        TEST_SCOPE=()
        # shellcheck disable=SC2034
        SCOPE=()
        eval "$(sed -n '/^TEST_SCOPE=(/,/^fi$/p' devloop.sh)"
        [[ ${#TEST_SCOPE[@]} == 18 ]]
        opts=("${TEST_SCOPE[@]}" --config profile.dev.package.antt-elab.codegen-units=4)
        ;;
esac

# Keep the pass counts per test binary, sorted to ignore execution order,
# from the completed control. Cargo must also succeed. A diagnostic failure stays red.
case $group in
    deep)
        cfg recheck
        args=(-p antt --test deep_recursion -- --include-ignored)
        want="2"
        minutes=16
        ;;
    limits)
        args=(-p antt-elab --lib -- limit refused refusal refuse budget stack cutoff damaged corrupt)
        want="799"
        minutes=26
        ;;
    cli)
        args=(-p antt --test cli_address_space_limit --test cli_import_at_a_limit
            --test the_stack_budget_has_no_default --test makers_that_take_the_stack_budget
            --test cli_memory_limit --test cli_process_memory --test elim_known_limit_words)
        want="1 1 5 7 8 8 12"
        minutes=15
        ;;
    plain-way|lower-at-once|any-unix)
        cfg "$group"
        args=(-p antt-judge)
        case $group in
            plain-way) want="0 0 2 2 11 21 28" ;;
            lower-at-once) want="0 0 2 2 22 29 31" ;;
            any-unix) want="0 1 2 2 22 29 32" ;;
        esac
        minutes=3
        ;;
    values)
        cfg any-unix
        args=(-p antt-values)
        want="1 2 3 12 26"
        minutes=3
        ;;
    meter)
        args=(--release -p antt-meter --lib)
        want="14"
        minutes=3
        ;;
    doors)
        args=(--release -p antt-text --test antt_text_doors)
        want="309"
        minutes=5
        ;;
    *) exit 2 ;;
esac

# Nine separate clocks (77 minutes summed), targets and caches. Save partial logs on timeout.
export CARGO_TARGET_DIR="$work/$group" ANTT_CACHE_DIR="$work/cache-$group"
mkdir "$ANTT_CACHE_DIR"
export RUSTFLAGS="${flags[*]}"
cmd=(cargo test --no-fail-fast --offline --locked --jobs 4 "${opts[@]}" "${args[@]}")
printf '%s\n' "${opts[@]}" "${flags[@]}" > "$out/arguments"
printf '%q ' "${cmd[@]}" > "$out/$group.command"
printf '\n' >> "$out/$group.command"
code=0
timeout --kill-after=15s "${minutes}m" "${cmd[@]}" 2>&1 | tee "$out/$group.log" || code=$?
printf '%s\t%s\n' "$group" "$code" | tee "$out/exits.tsv"
if ((code)); then exit "$code"; fi

# shellcheck disable=SC2016 # $4 is the libtest count in awk.
got=$(awk '/^test result: ok\. [0-9]+ passed; 0 failed;/ {print $4}' "$out/$group.log" | sort -n | paste -sd ' ' -)
if [[ $got != "$want" ]]; then
    echo "Expected $want passes per suite, saw '$got'" | tee "$out/missing"
    exit 1
fi
git -C "$root" diff --quiet HEAD -- antt
echo 0 > "$out/result"
