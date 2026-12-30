#!/usr/bin/env bash
# By the Rattled project. Compare identical proof actions in two jobs of this trial.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
# As in tests.yml, restore executable permissions lost by Actions.
tools/ci/use-antt
test -x rattle/build/rattle
[ ! -f rattle/build/antt ] || test -x rattle/build/antt
lscpu | grep -E 'Model name|^CPU\(s\):'
echo "CLK_TCK $(getconf CLK_TCK)"
labels=("//targets/aarch64-$OS:ordered_proofs")
printf '%s\n' "${labels[@]}"
tmp=$RUNNER_TEMP/compare-proofs
mkdir -p "$tmp" measurements
exec > >(tee "measurements/$1.log") 2>&1
cold=rattle/build/checked
sha256sum rattle/build/rattle
trap 'df -h .; du -sh "$cold" || true' EXIT
df -h .
test -d rattle/build/checked
run_once() {
  local label=$1
  shift
  (cd rattle && bazelisk clean)
  # All passes use the same local compiler. Test results are never reused.
  echo "### PASS $label"
  /usr/bin/time -f "PASS $label %e elapsed" tools/ci/tests.py 1 1 --define=target=aarch64-"$OS" --define=loads=ordered \
    --cache_test_results=no "$@" "${labels[@]}"
  du -sh "$cold" rattle/bazel-bin/ || true
  cp results-1-of-1.json "$tmp/$label.results"
  (cd rattle/bazel-bin && find -L . \( -name '*.runfiles' -o -name '*.cache' \) -prune -o -type f \
     \( -name '*.theorem' -o -name '*.records' -o -name '*.contracts' -o -name '*.below' -o -name '*.axioms' \
       -o -name '*.bodies' -o -name '*.rti' -o -name '*.rtc' -o -name '*.o' -o -name '*.linked-theorem' \
       -o -name '*.verdict' -o -name '*.rests_on' -o -name '*.left_out' -o -name '*.interface' -o -name '*.layouts' \) \
     -print0 | LC_ALL=C sort -z | xargs -r0 sha256sum) > "$tmp/$label.hashes"
  wc -l "$tmp/$label.hashes"
  grep -q "\\.theorem$" "$tmp/$label.hashes"
  grep -E '/compiler/resolve/[^/]*\.theorem$' "$tmp/$label.hashes" |sed -n '1,4p' || true
  python3 - "$tmp" "$label" <<'PY'
from collections import Counter
from pathlib import Path
import gzip,json,sys
folder,name=Path(sys.argv[1]),sys.argv[2]
targets=json.loads((folder/(name+".results")).read_text())
status={k:v["status"] for k,v in targets.items()}
print("RESULTS",name,len(status),Counter(status.values()))
(folder/(name+".status")).write_text(json.dumps(status,sort_keys=True))
events=json.load(gzip.open("profile-1.gz"))["traceEvents"]
kinds=Counter()
for e in events:
    if e.get("cat") == "action processing":
        kinds[e.get("args",{}).get("mnemonic","")]+=1
print("ACTIONS",name,kinds.most_common(12))
for k in ["CPU usage (total)", "CPU usage (Bazel)"]:
    print(k,round(sum(sum(e["args"].values()) for e in events if e.get("ph") == "C" and e["name"]==k)))
PY
  df -h .
}
sha256sum rattle/build/rattle rattle/build/antt > measurements/tools
run_once "$1" --define=checked=targets
cp "$tmp/$1.hashes" "$tmp/$1.status" profile-1.gz measurements/
if [ "$1" = again ]; then
  cmp prev/measurements/tools measurements/tools
  for suffix in status hashes; do
    diff -u "prev/measurements/record.$suffix" "$tmp/again.$suffix"
  done
  echo "Matched all the targets, their results and the compared outputs"
fi
