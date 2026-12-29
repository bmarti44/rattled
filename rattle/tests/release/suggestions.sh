#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Only the little text file passes between the two runs of the installed commands. Use a separate output
# for each build. No program runs here.
set -euo pipefail
top=$PWD
[[ $RATTLE == /* ]] || RATTLE=$PWD/$RATTLE
mkdir -p "$1/release/build" "$1/systems/src"
cd "$1"
cp -L "$top/rattle-run" release
ln -s "$RATTLE" release/build/rattle
ln -s "$top/bazel/release" release/build/release
export XDG_CACHE_HOME=$PWD/cache
run=(release/rattle-run --disk-cache=off)

program() {
  cat > systems/src/main.rt <<RT
pub fn stable(x: u8) -> u8 requires { 12 ≤ x } ensures { 10 ≤ result } { x }
pub fn low(x: u8) -> u8 requires { x < 100 } ensures { x < result } { $1 }
fn main() -> u8 { low(12) }
RT
}

# Run the exact build step of the example. It gets a fresh folder each time and never invokes GitHub.
python3 -I "$top/examples/github/check.py" --show-build > build.sh
mkdir -p home/.local/bin before after/incoming
ln -s "$PWD/release/rattle-run" home/.local/bin/rattle-run

program 'x + 1'
HOME=$PWD/home RUNNER_TEMP=$PWD/before GITHUB_EVENT_NAME=push GITHUB_REF=refs/heads/main ARTIFACT='' bash build.sh
proofs=before/out/next.proofs
[ "$(head -1 "$proofs")" = 'rattled arithmetic 1' ]
[ "$(wc -l < "$proofs")" -gt 1 ]
cp "$proofs" after/incoming/next.proofs
program 'x + 2'
HOME=$PWD/home RUNNER_TEMP=$PWD/after GITHUB_EVENT_NAME=pull_request GITHUB_REF=refs/pull/1/merge ARTIFACT=1 \
  bash build.sh 2> said || { cat said; exit 1; }
grep -E 'arithmetic proofs used [1-9][0-9]*, refused 0,' said
cmp after/out/checked after/out/fresh
[ ! -e after/out/next.proofs ]

# Also try the two options together. Use the very same copy and paths for the fresh and the checked build.
cp after/out/fresh fresh
cp after/incoming/next.proofs incoming.proofs
"${run[@]}" --suggested-proofs incoming.proofs --save-proofs next.proofs --output second "$PWD/after/systems" 2> said ||
  { cat said; exit 1; }
grep -E 'arithmetic proofs used [1-9][0-9]*, refused 0,' said
cmp second fresh
[ -s next.proofs ]

program 'x'
if "${run[@]}" --output fresh systems 2> errors; then exit 1; fi
if "${run[@]}" --suggested-proofs incoming.proofs --save-proofs bad.proofs --output second systems 2> other; then exit 1; fi
[ -s errors ]
diff errors other
if grep -q 'compiler bug' errors; then exit 1; fi
for missing in fresh second bad.proofs "$XDG_CACHE_HOME/rattled/kept"; do [ ! -e "$missing" ]; done
cmp "$proofs" incoming.proofs
