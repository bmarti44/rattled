#!/bin/bash
# The same with trial/new.py. If a way of its own fails, once more without that.
set -euo pipefail
top=$PWD
export TRACER=$top/bin/trace TRACE=$top/out/new.trace ANTT_HUGE_PAGES=1
cd new/rattle
export ANTT_CACHE_DIR=$PWD/build/stage1/antt-cache
try() {
  rm -rf build "$TRACE" "$top"/out/new.{samples,log}
  mkdir -p build
  zstd -q -d "$top/seed/seed.zst" -o build/seed
  chmod +x build/seed
  python3 -I "$top/src/trial/sample.py" "$top/out/new.samples" &
  local sampler=$! status=0
  WITHOUT="$1" ../tools/ci/measure.py new python3 -B ../trial/new.py build/seed 2>&1 | python3 -I "$top/src/trial/stamp.py" "$top/out/new.log" || status=1
  kill $sampler
  return $status
}
try "${WITHOUT:-}" || try "${WITHOUT:-} empty" || try "${WITHOUT:-} empty stub threads"
find build -type f -printf '%s %p\n' > "$top/out/new.sizes"
