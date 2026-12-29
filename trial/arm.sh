#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
#
# arm.sh NAME today|fixed TARGET...: one trial from nothing, as tests.yml has it, with the seconds of each phase.
# `fixed` proves with the compiler that is published for the commit of main that this branch began at.
set -uo pipefail
name=$1 kind=$2; shift 2
export GITHUB_OUTPUT=$PWD/output-$name
: > "$GITHUB_OUTPUT"
say() { echo "$*" | tee -a times.txt "$GITHUB_STEP_SUMMARY"; }

(cd rattle && bazelisk shutdown) > /dev/null 2>&1
for folder in ~/.cache/bazel rattle/build rattle/bazel-*; do
  [ -L "$folder" ] && rm "$folder"
  [ ! -d "$folder" ] || { chmod -R u+w "$folder"; rm -rf "$folder"; }
done
mkdir -p rattle/build
sync

say "== $name ($kind), $(lscpu | sed -n 's/^Model name: *//p'), $(nproc) processors, at $(git rev-parse --short HEAD): $*"
began=$SECONDS
if [ "$kind" = today ]; then
  tools/ci/get-compiler . trial > "compiler-$name.log" 2>&1 || { tail -40 "compiler-$name.log"; exit 1; }
  how=$(cat rattle/build/built-with 2> /dev/null || echo "published or taken")
else
  base=$(git merge-base origin/main HEAD)
  [ -d ../base ] || git worktree add --quiet --detach ../base "$base"
  (cd ../base && rm -rf rattle/build && tools/ci/get-compiler . "") > "compiler-$name.log" 2>&1 || { tail -40 "compiler-$name.log"; exit 1; }
  ! grep -q '^Building' "compiler-$name.log" || { echo "error: no compiler is published for $base"; exit 1; }
  cp ../base/rattle/build/rattle rattle/build/rattle
  tools/ci/earlier.py "antt-$(tools/ci/compiler-inputs image)" rattle/build || true
  how="published for $base"
fi
say "- compiler: $((SECONDS - began)) s, SHA-256 $(sha256sum < rattle/build/rattle | cut -c 1-16), $how; AnTT $([ -f rattle/build/antt ] && echo taken || echo missing)"
chmod +x rattle/build/*
rm -rf rattle/build/{published,stage*,cargo,kept,last}
at=$SECONDS
tools/ci/kept_proofs.py get
say "- kept proofs: $((SECONDS - at)) s, $(find rattle/build/checked -name '*.tar' | wc -l) entries"
at=$SECONDS
tools/ci/measure.py "$name" tools/ci/tests.py 1 1 "$@"
say "- tests: $((SECONDS - at)) s, exit code $?"
say "- to the answer: $((SECONDS - began)) s"
mkdir -p "kept-$name"
mv results-1-of-1.json profile-1.gz events.json targets "$name.json" "compiler-$name.log" "kept-$name/" 2> /dev/null
