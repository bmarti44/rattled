#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# The job with T40 alone was lost twice. This is the same job, twice more, but it is watched and stopped after 40 minutes.
# job.sh check|acquire|compiler|prove PATCHES: counts the steps of `resolve` and `proof_terms` with these patches on the commit
# below this one. What is proved is the base of run 53099493565 in each job, but for the logic, so its counts are the ones to
# compare with. The times of different jobs say nothing, since each has a machine of its own.
set -euo pipefail
umask 077
export LC_ALL=C
unset RUN_UNDER ANTT_CACHE_DIR RATTLED_PROOF_TIMES RATTLED_GENERATION_TIMES ANTT TIME
unset MAX_TYPE_DEPTH SEARCH_DEPTH MAX_MACRO_DEPTH PROCESS_MEMORY JOBS RATTLED_ORDER_IDENTITY
[[ $# == 2 && ${GITHUB_REPOSITORY:?} == bmarti44/rattled && ${GITHUB_EVENT_NAME:?} == workflow_dispatch ]]
[[ $(uname -sm) == 'Linux x86_64' && ${GITHUB_SHA:?} == "$(git rev-parse HEAD)" ]]
read -ra patches <<< "$2"
base=3af8c47e9ce1e97d104b92509a2123b7ea136a10
[[ $(git rev-parse HEAD~3) == "$base" ]]
out=$PWD/times
pair=${RUNNER_TEMP:?}/pair
if [[ $1 == check ]]; then
    [[ ! -e rattle/build && ! -e $out && ! -e $pair ]]
    mkdir "$out" "$pair"
    { git rev-parse HEAD HEAD^ "$base"; sha256sum trial/*; echo "$2"; } > "$out/inputs"
    exit
fi
if [[ $1 == acquire ]]; then
    image=$(tools/ci/compiler-inputs image)
    antt=$(tools/ci/compiler-inputs antt)
    seed=rattle-dcb64ea5484a4558
    mkdir -p rattle/build/{kept,published}
    gh release download toolchain --repo "$GITHUB_REPOSITORY" --dir rattle/build/published --pattern "$seed.zst"
    zstd -qdf "rattle/build/published/$seed.zst" -o rattle/build/last
    echo '164baff05148da225a38407a2ef39812867ad330f815450d315ae84e9ec4a6a2  rattle/build/last' | sha256sum -c -
    tools/ci/earlier.py "parts-$image" rattle/build/kept
    [[ $(<rattle/build/kept/inputs) == "$image" ]]
    tools/ci/earlier.py "antt-$antt" rattle/build antt
    chmod +x rattle/build/{last,antt} rattle/build/kept/antt
    exit
fi
[[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
if [[ $1 == compiler ]]; then
    /usr/bin/time -o "$out/made.time" -f %e,%U,%S,%M,%x bash trial/compiler.sh "$pair/made" HEAD^ "${patches[@]}"
    mkdir "$pair/tree"
    git archive "$base" -- rattle antt x86-model | tar -xf - -C "$pair/tree"
    for patch in "${patches[@]}"; do
        (cd "$pair/tree" && git apply --include='rattle/logic/*' "$OLDPWD/trial/$patch.patch")
    done
    # The proofs rest on the logic that the compiler knows.
    diff -r "$pair/tree/rattle/logic" "$pair/made/rattle/logic"
    mkdir "$pair/tree/rattle/build"
    install -m 700 "$pair/made/rattle/build/stage3/rattle" "$pair/tree/rattle/build/rattle"
    install -m 700 rattle/build/antt "$pair/tree/rattle/build/antt"
    sha256sum "$pair/tree/rattle/build/"{rattle,antt} >> "$out/inputs"
    rm -rf "$pair/made"
    exit
fi
[[ $1 == prove ]]
status=0
# The others took 20 to 25 minutes. This one was twice lost after 57, and nothing was kept of it.
(cd "$pair/tree/rattle" && /usr/bin/time -o "$out/build.time" -f %e,%U,%S,%M,%x \
    python3 -IB "$OLDPWD/trial/watched.py" "$out" "$pair/base" 2400 bazelisk --ignore_all_rc_files --batch \
    "--output_base=$pair/base" build --keep_going --jobs=4 --define=checked=off --define=proof_times=on --repo_contents_cache= \
    --disk_cache= --remote_cache= --remote_executor= --lockfile_mode=error --incompatible_strict_action_env \
    --sandbox_default_allow_network=false --@rules_rust//rust/toolchain/channel=nightly --//bazel:rattle=//:bootstrapped \
    --noshow_loading_progress --noshow_progress --color=no --curses=no --experimental_ui_max_stdouterr_bytes=33554432 \
    "--profile=$out/profile.gz" --output_groups=own_proofs \
    //compiler/resolve:resolve //compiler/proving/proof-terms:proof_terms) || status=$?
grep -v '^proof-' "$out/bazel.log" | tail -60
root=$(readlink -f "$pair/tree/rattle/bazel-bin")
# What each run wrote, to compare the goals and contracts with the base's, and a few proofs to look at.
(cd "$root" && find compiler -type f \( -name '*.oantt' -o -name '*.contracts*' -o -name '*.theorem' -o -name '*.typing' \) -print0 |
    sort -z | xargs -0 sha256sum) | gzip -n > "$out/files.gz"
(cd "$root" && find compiler/resolve compiler/proving/proof-terms -name '*-crate-needs-*.oantt' ! -name '*.decls.oantt' | sort |
    awk 'NR % 40 == 1' | tar -cf - -T - | zstd -q -10 > "$out/needs.tar.zst")
ls -l "$out"
exit "$status"
