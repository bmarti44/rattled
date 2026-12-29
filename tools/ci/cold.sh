#!/usr/bin/env bash
# Trial on two clean checkouts, one runner. Trust no preliminary generated table without reproducing it.
set -euo pipefail
grep -m1 'model name' /proc/cpuinfo
last=rattle-3df9aeb733696d0b
measure() (
  local mode=$1 slot=$RUNNER_TEMP/$1
  mkdir "$slot"
  git worktree add --quiet --detach "$slot/compiler"
  export CARGO_HOME=$slot/cargo
  mkdir "$CARGO_HOME"
  from=$SECONDS
  "/usr/bin/time" -v "$slot/compiler/tools/ci/$mode" "$slot/compiler" "" "$last"
  echo "$mode compiler seconds $((SECONDS-from))"
)
if [ "$ORDER" = early ]; then
  measure early
  measure get-compiler
else
  measure get-compiler
  measure early
fi
a=$RUNNER_TEMP/get-compiler/compiler/rattle/build
b=$RUNNER_TEMP/early/compiler/rattle/build
for file in rattle stage2/antt.shims stage2/rattle.imports cargo/x86_64-unknown-linux-musl/release/image; do
  cmp "$a/$file" "$b/$file"
  sha256sum "$a/$file"
done
diff -r --brief "$a/compiler" "$b/compiler"
echo 'The fresh compiler, image, both inputs and generated source files match.'
file=compiler/backend/abi/tables/listings/src/lib.rt
sha256sum "$a/$file"
echo "source_$ORDER=$(sha256sum < "$a/$file" |cut -d ' ' -f1)" >> "$GITHUB_OUTPUT"
