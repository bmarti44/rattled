#!/usr/bin/env bash
# Two orders on two clean runners. Rebuild both files in separate worktrees in both cases.
set -euo pipefail
grep -m1 'model name' /proc/cpuinfo
echo "processors $(nproc)"
last=rattle-3df9aeb733696d0b
compiler=f4e9c1089fcd06f1bf9cb801117bfa6a942d00377e2b5e9385321eb50b7a079a
checker=4dba120668e34aac7b9f9d5e6b7461506317295f444964e34279cc5ec1907d28
measure() (
  local mode=$1 slot=$RUNNER_TEMP/$1
  mkdir "$slot"
  git worktree add --quiet --detach "$slot/compiler"
  git worktree add --quiet --detach "$slot/antt"
  export CARGO_HOME=$slot/cargo
  mkdir "$CARGO_HOME"
  local start=$SECONDS
  bazel_antt() (
    unset GH_TOKEN
    cd "$slot/antt/rattle"
    local from=$SECONDS
    bazelisk --output_user_root="$slot/bazel" build --noshow_progress @antt_src//:antt
    echo "$mode Bazel seconds $((SECONDS-from))"
    echo "$checker  bazel-bin/external/+antt_src+antt_src/antt" | sha256sum --check
  )
  if [ "$mode" = joint ]; then
    bazel_antt &
    pid=$!
  fi
  "$slot/compiler/tools/ci/get-compiler" "$slot/compiler" "" "$last"
  echo "$mode compiler seconds $((SECONDS-start))"
  echo "$compiler  $slot/compiler/rattle/build/rattle" | sha256sum --check
  if [ "$mode" = joint ]; then
    wait "$pid"
  else
    bazel_antt
  fi
  echo "$mode total seconds $((SECONDS-start))"
  (cd "$slot/antt/rattle" && bazelisk --output_user_root="$slot/bazel" shutdown)
)
if [ "$ORDER" = apart ]; then
  measure apart
  measure joint
else
  measure joint
  measure apart
fi
