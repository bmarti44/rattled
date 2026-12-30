#!/usr/bin/env bash
# By the Rattled project. Trial. Time keeping only the theorem of each large compiler crate beside the usual proofs.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
# As in tests.yml, restore executable permissions lost by Actions.
tools/ci/use-antt
test -x rattle/build/rattle
[ ! -f rattle/build/antt ] || test -x rattle/build/antt
lscpu | grep -E 'Model name|^CPU\(s\):'
echo "CLK_TCK $(getconf CLK_TCK)"
# Change nothing of the compiler, only what proof steps are candidates in this trial.
cp trial/checked.bzl trial/proofs.bzl rattle/bazel/
git diff --stat
labels=(//compiler/resolve:resolve_test //compiler/typeck:typeck_test)
test ! -d rattle/build/checked
mkdir rattle/build/checked
echo '{}' > rattle/build/checked-makers.json
tmp=$(mktemp -d)
cold=$tmp/cold
mkdir "$cold"
sha256sum rattle/build/rattle
trap 'df -h .; du -sh "$cold" || true' EXIT
df -h .
run_once() {
  local label=$1
  shift
  (cd rattle && bazelisk clean)
  # All passes use the same local compiler. Test results are never reused.
  echo "### PASS $label"
  /usr/bin/time -f "PASS $label %e elapsed" tools/ci/tests.py 1 1  \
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
  find -L rattle/bazel-bin/compiler -path '*.record/*' -type f \
    -printf '%h %f %s\n' |sort -u |tee "$tmp/$label.records"
  df -h .
}
compare() {
  for suffix in status hashes; do
    diff -u "$tmp/$1.$suffix" "$tmp/$2.$suffix"
  done
  echo "Matched the tested targets, their results, theorems and other compared outputs for $1 and $2"
}
run_once record --define=checked=keep
for crate in resolve typeck; do
  grep -E "/$crate.theorem.record [a-f0-9]+\\.tar " "$tmp/record.records"
done
/usr/bin/time -f 'PACK %e elapsed' tools/ci/kept_proofs.py pack
entries=rattle/build/checked-proofs/checked.tar.zst
ls -l "$entries"
test "$(stat -c %s "$entries")" -le 999990000
/usr/bin/time -f 'UNPACK %e elapsed' tar --zstd -xf "$entries" -C rattle/build/checked
du -sh rattle/build/checked
run_once again --define=checked=keep
compare record again
for crate in resolve typeck; do
  grep -E "/$crate.theorem.record [a-f0-9]+\\.taken " "$tmp/again.records"
done
sed -i '3a -- Trial by the Rattled project. Move the list of proofs down one line.' rattle/compiler/resolve/proofs/Lib.antt
run_once edited --define=checked=keep
grep -E '/resolve\.theorem\.record [a-f0-9]+\.tar ' "$tmp/edited.records"
grep -E '/typeck\.theorem\.record [a-f0-9]+\.taken ' "$tmp/edited.records"
run_once from_nothing --define=checked=off
test ! -s "$tmp/from_nothing.records"
compare edited from_nothing
