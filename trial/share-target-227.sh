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
# Use the exact list of the plain macOS job in this revision.
mapfile -t labels < <(python3 - <<'PY'
from pathlib import Path
text = Path(".github/workflows/tests.yml").read_text()
import os
names = text.split("- target: aarch64-"+os.environ["OS"]+"\n            loads: plain\n            targets: >-\n")[1].split("\n          #")[0]
for label in names.split('\n          - target:')[0].split():
    assert label.startswith("//")
    print(label)
PY
)
test "${#labels[@]}" -gt 8
printf '%s\n' "${labels[@]}"
tmp=$RUNNER_TEMP/compare-proofs
mkdir -p "$tmp" measurements
exec > >(tee "measurements/$1.log") 2>&1
cold=$tmp/cold
mkdir -p "$cold"
sha256sum rattle/build/rattle
trap 'df -h .; du -sh "$cold" || true' EXIT
df -h .
mkdir -p rattle/build/checked
run_once() {
  local label=$1
  shift
  (cd rattle && bazelisk clean)
  # All passes use the same local compiler. Test results are never reused.
  echo "### PASS $label"
  /usr/bin/time -f "PASS $label %e elapsed" tools/ci/tests.py 1 1 --define=target=aarch64-$OS --define=loads=plain \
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
  python3 - "$tmp" "$label" <<'PY'
from pathlib import Path
import sys,os,hashlib,json,shutil
from collections import Counter
work, mode=Path(sys.argv[1]),sys.argv[2]
entries={}
taken=set()
for folder in Path("rattle/bazel-bin").glob("**/*.record"):
    if not folder.is_dir() or ".runfiles" in str(folder) or ".cache" in str(folder):
        continue
    for f in folder.glob("*.taken"):
        taken.add(f.stem)
    for f in folder.glob("*.tar"):
        entries[f.stem]=f
print("PROOFS",mode,"taken",len(taken),"computed",len(entries),"bytes",sum(p.stat().st_size for p in entries.values()))
print("BY TYPE",Counter(p.parent.name.removesuffix(".record").split(".")[-1] for p in entries.values()))
if mode=="record":
    assert entries and not taken
    for f in entries.values():
        try:
            os.link(f,work/"cold"/f.name)
        except OSError:
            shutil.copyfile(f,work/"cold"/f.name)
elif mode in ("again","edited"):
    assert taken and entries
    with (work/"sample").open() as stream:
        chosen=json.load(stream)
    for key,source in chosen.items():
        if key not in entries and mode=="edited":
            continue
        with entries[key].open("rb") as inp:
            assert hashlib.file_digest(inp,"sha256").hexdigest()==source,key
    print("MATCHED REBUILT SAMPLE",mode,len(chosen.keys() & entries.keys()),"of",len(chosen))
PY
  df -h .
}
compare() {
  for suffix in status hashes; do
    diff -u "$tmp/$1.$suffix" "$tmp/$2.$suffix"
  done
  echo "Matched the tested targets, their results, theorems and other compared outputs for $1 and $2"
}
run_once record --define=checked=targets
cp "$tmp/"record.{hashes,status} measurements/
sha256sum rattle/build/rattle rattle/build/antt > measurements/tools
cp profile-1.gz measurements/
(cd "$cold" && sha256sum -- *.tar) > measurements/entries
test "$(wc -l < measurements/entries)" -gt 250
