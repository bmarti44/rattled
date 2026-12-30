#!/usr/bin/env bash
# By the Rattled project. Compare sharing this job's fresh library with checking it again.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
export LC_ALL=C
df -h .
lscpu | grep -E 'Model name|^CPU\(s\):'
if [[ $1 == record ]]; then
  tools/ci/use-antt
  sha256sum rattle/build/rattle
  cd rattle
  test ! -d build/checked
  crates=(library/*/BUILD.bazel)
  crates=("${crates[@]%/*}")
  /usr/bin/time -f 'LIBRARY %e elapsed' bazelisk build --noshow_progress --//bazel:rattle=//:bootstrapped --disk_cache= --remote_cache= --define=checked=record "${crates[@]/#///}" //tests/programs/cat:cat_test //bazel:checked_linux_logic
  shopt -s nullglob
  mkdir build/checked
  for crate in "${crates[@]}";do
    for step in contracts theorem typing; do
      test -d "bazel-bin/$crate/${crate#*/}.$step.record"
    done
  done
  count=0
  for record in bazel-bin/{bazel,library/*}/*.record; do
    entries=("$record"/*)
    [[ ${#entries[@]} == 1 && "${entries[0]}" == *.tar ]]
    cp "${entries[0]}" build/checked/
    count=$((count+1))
  done
  echo "$count steps recorded in this run"
  [[ "$count" == "$(find build/checked -name '*.tar'|wc -l)" ]]
  du -sh build/checked
  list=(checked rattle)
  if test -f build/antt;then list+=(antt);fi
  /usr/bin/time -f 'PACK %e elapsed' tar -chf - -C build "${list[@]}" | zstd -q -1 -T0 > ../share.tar.zst
  wc -c ../share.tar.zst
  exit 0
fi
mkdir -p rattle/build
/usr/bin/time -f 'UNPACK %e elapsed' tar --zstd -xf share.tar.zst -C rattle/build
sha256sum rattle/build/rattle
test -x rattle/build/rattle
tmp=$(mktemp -d)
cold=rattle/build/checked
case "$1" in
  compiler) labels=(//compiler/resolve:resolve_test //compiler/typeck:typeck_test //tests/prover:library_held_test //tests/programs/cat:cat_test) ;;
  edits) labels=(//tests/programs:variants_test --test_env=VARIANTS=9/18) ;;
  *) exit 1 ;;
esac
run_once() {
  local label=$1
  shift
  (cd rattle && bazelisk clean)
  # All passes use the same local compiler. Test results are never reused.
  echo "### PASS $label"
  /usr/bin/time -f "PASS $label %e elapsed" tools/ci/tests.py 1 1 \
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
compare() {
  for suffix in status hashes; do
    diff -u "$tmp/$1.$suffix" "$tmp/$2.$suffix"
  done
  echo "Matched the tested targets, their results, theorems and other compared outputs for $1 and $2"
}
run_once taking --define=checked=take
run_once fresh --define=checked=off
compare taking fresh

