#!/usr/bin/env bash
# Trial only. Two clean reproductions per runner in reverse orders.
set -euo pipefail
grep -m1 'model name' /proc/cpuinfo
echo "processors $(nproc)"
base=$RUNNER_TEMP/independent
mkdir "$base"
last=$(gh release view toolchain --repo "$GITHUB_REPOSITORY" --json assets \
  --jq '.assets | sort_by(.createdAt)[].name | select(endswith(".sha256")) | rtrimstr(".sha256")' | tail -1)
[[ $last == rattle-* ]]
echo "Builder $last"
run() (
  local mode=$1 slot=$base/$1
  mkdir "$slot"
  export READY=$slot/image-start
  git worktree add --quiet --detach "$slot/compiler"
  git worktree add --quiet --detach "$slot/antt"
  export CARGO_HOME=$slot/cargo
  # Distinct cache folders for both fresh builds. rustup supplies the same pinned toolchain.
  mkdir "$CARGO_HOME"
  local start=$SECONDS
  echo "Begin $mode"
  (
    unset GH_TOKEN
    cd "$slot/antt/rattle"
    if [ "$mode" = image ]; then
      while [ ! -e "$READY" ]; do
        [ ! -e "$slot/finished" ] || break
        sleep 0.2
      done
    fi
    echo "$mode Bazel starts at $((SECONDS-start))"
    bazelisk --output_user_root="$slot/bazel" build --noshow_progress @antt_src//:antt
    echo "$mode Bazel ends at $((SECONDS-start))"
  ) &
  pid=$!
  result=0
  "$slot/compiler/tools/ci/get-compiler" "$slot/compiler" "" "$last" || result=$?
  touch "$slot/finished"
  echo "$mode compiler ends at $((SECONDS-start))"
  wait "$pid"
  [ "$result" = 0 ] && [ -e "$READY" ] || exit 1
  echo "$mode joint seconds $((SECONDS-start))"
  (cd "$slot/compiler/rattle" && sha256sum build/rattle) > "$slot/sums"
  (cd "$slot/antt/rattle" && sha256sum bazel-bin/external/+antt_src+antt_src/antt) >> "$slot/sums"
  cat "$slot/sums"
  (cd "$slot/antt/rattle" && bazelisk --output_user_root="$slot/bazel" shutdown)
)
if [ "$ORDER" = immediate ]; then
  run immediate
  run image
else
  run image
  run immediate
fi
diff -u "$base/immediate/sums" "$base/image/sums"
