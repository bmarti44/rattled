#!/usr/bin/env bash
# By the Rattled project. Sample the CPU used by a clean, named proof on this runner.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
tools/ci/use-antt
lscpu | grep -E 'Model name|^CPU\(s\):'
perf=$(find -L /usr/lib/linux-tools* -name perf -type f 2>/dev/null|sort -V|tail -1) || true
if [[ ! -x $perf ]]; then
  sudo apt-get -q update
  sudo apt-get -q install -y --no-install-recommends linux-tools-generic
  perf=$(find -L /usr/lib/linux-tools* -name perf -type f|sort -V|tail -1)
fi
test -x "$perf"
"$perf" version
record=(-e cpu-clock:u -F 49 -o "$RUNNER_TEMP/rattle.samples")
echo "Sampling in user mode at 49 Hz"
if ! "$perf" record -e cpu-clock:u -F 49 -o "$RUNNER_TEMP/probe.samples" -- rattle/build/rattle --version; then
  echo 'Child sampling unavailable to this runner.'
  exit 3
fi
cd rattle
sha256sum build/rattle
"$perf" record "${record[@]}" -- bazelisk --batch test --noshow_progress \
  --define=target=aarch64-macos --define=loads=plain --strategy=RattleTheorem=local \
  --norun_validations //compiler/resolve:resolve_test
"$perf" report --stdio -n --no-children --sort=dso,symbol --percent-limit=0.005 -i "$RUNNER_TEMP/rattle.samples" > "$RUNNER_TEMP/report"
echo "CPU sample summary"
head -19 "$RUNNER_TEMP/report" | cut -c 1-230
awk '/ [^ ]*rattle[^ ]* +\[\.\] / {print}' "$RUNNER_TEMP/report" |head -310 |cut -c1-218 || true
echo "Sampled objects"
"$perf" report --stdio -n --no-children --sort=dso --percent-limit=0.1 -i "$RUNNER_TEMP/rattle.samples" |head -31 || true
