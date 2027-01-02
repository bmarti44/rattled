#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Run only in a disposable Linux job. No output of a compiler or a store goes to GitHub.
set -euo pipefail
umask 022
export LC_ALL=C
root=$PWD work=${RUNNER_TEMP:?}/answers out=$PWD/measurements
[[ $work == /* && $work != "$root"/* && $work =~ ^[A-Za-z0-9_./-]+$ ]]
mapfile -t targets < trial/targets
case ${1:?} in
  prepare)
    [[ ! -e $work && ! -e $out ]]
    mkdir "$work" "$out"
    date +%s > "$out/start"
    git rev-parse HEAD > "$out/tip"
    git diff --exit-code 51d203163d8ddfee8e1acf7bab4550d4b9fff04a 39057a9452c3e1b838dfe317863416adb0caac65 -- \
        antt/crates antt/kernels antt/Cargo.lock rattle/bootstrap rattle/compiler/antt-facade rattle/bazel
    while read -r n rev asset sum; do
      git merge-base --is-ancestor "$rev" HEAD
      mkdir "$work/$n"
      git archive "$rev" rattle antt x86-model | tar -xf - -C "$work/$n"
      python3 -IB trial/prepare.py rules "$work/$n/rattle/bazel/proofs.bzl"
      mkdir "$work/$n/rattle/build"
    done < trial/seeds
    # Only this private copy, used by build_image, can read answers.
    cp -R rattle/compiler/antt-facade/src/. "$work/28/rattle/compiler/antt-facade/src/"
    python3 -IB trial/prepare.py facade "$work/28/rattle/compiler/antt-facade/src"
    sha256sum trial/* .github/workflows/diff.yml > "$out/observer.sha256"
    exit ;;
  download)
    while read -r n rev asset sum; do
      last=$work/$n/rattle/build/last
      gh release download toolchain --repo bmarti44/rattled --pattern "$asset.zst" --output - | zstd -qd > "$last"
      echo "$sum  $last" | sha256sum -c -
      chmod 700 "$last"
      echo "$sum  $asset" >> "$out/published.sha256"
    done < trial/seeds
    exit ;;
esac
[[ -z ${GH_TOKEN:-}${GITHUB_TOKEN:-} ]]
sha256sum -c --quiet "$out/observer.sha256"
left=$((245 * 60 - $(date +%s) + $(< "$out/start")))
if (( left < 60 )); then echo "Insufficient time for $1" >&2; exit 1; fi
case $1 in
  build)
    begin=$SECONDS
    bash trial/build.sh "$work/28" prover
    install -D "$work/28/rattle/build/antt" "$work/27/rattle/build/cargo/release/antt"
    cp "$work/28/rattle/build/antt" "$work/27/rattle/build/antt"
    for n in 27 28; do
      bash trial/build.sh "$work/$n" objects
      b=$work/$n/rattle/build
      cmp "$b/stage2/rattle.imports" "$b/stage3/rattle.imports"
      cp "$b/compiler/cli/source-hash/src/lib.rt" "$out/source-$n"
    done
    for file in antt.shims rattle.imports; do
      cmp "$work/27/rattle/build/stage2/$file" "$work/28/rattle/build/stage2/$file"
    done
    bash trial/build.sh "$work/28" image 2>&1 | tee "$work/image.log"
    grep -F 'test result: ok. 2 passed; 0 failed;' "$work/image.log" > "$out/reader-tests"
    for n in 27 28; do
      bash trial/build.sh "$work/$n" link "$work/28/common-image"
      # These folders are all private to this invocation.
      rm -rf "$work/$n/rattle/build/"{cargo,stage2,stage3,compiler,antt-cache}
      rm "$work/$n/rattle/build/last"
    done
    python3 -IB trial/compare.py compilers "$work" "$out"
    echo "$((SECONDS - begin)) seconds building both compilers" | tee "$out/build-time"
    df -h "$work"
    ;;
  fill|take|fresh)
    n=28
    if [[ $1 == fill ]]; then n=27; fi
    phase=$work/$1
    mkdir "$phase" "$phase/begun" "$phase/events"
    begin=$SECONDS
    # New execution root, no incoming Bazel results. checked=note forces every proof action and records its outputs.
    # The sandbox can write its own stage only. The prior stage is a read-only sibling.
    ( cd "$work/$n/rattle"
      timeout --kill-after=30s "$left" bazelisk --ignore_all_rc_files --batch --output_base="$phase/base" \
        --host_jvm_args=-Xmx1536m build --lockfile_mode=error --disk_cache= --remote_cache= --remote_executor= \
        --repo_contents_cache= --nouse_action_cache --incompatible_strict_action_env --sandbox_default_allow_network=false \
        --sandbox_writable_path="$phase/begun" --sandbox_writable_path="$phase/events" \
        --@rules_rust//rust/toolchain/channel=nightly \
        --//bazel:rattle=//:bootstrapped --//bazel:antt=//:build/antt --jobs=2 --local_resources=cpu=4 \
        --define=checked=note --define=begun="$phase/begun" --define=trial_stage="$phase" \
        --output_groups=crate_theorem --noshow_progress --color=no --curses=no -- "${targets[@]}" )
    echo "$((SECONDS - begin)) seconds for $1" | tee "$out/$1-time"
    python3 -IB trial/compare.py "$1" "$work" "$out"
    chmod -R u+w "$phase/base" # Bazel leaves the proofs' folders without the right to write
    rm -rf "$phase/base"
    df -h "$work"
    ;;
  compare)
    python3 -IB trial/compare.py compare "$work" "$out" | tee -a "$GITHUB_STEP_SUMMARY"
    ;;
  *) exit 2 ;;
esac
