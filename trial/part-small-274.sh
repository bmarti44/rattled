#!/usr/bin/env bash
# By the Rattled project. Compare two x86-64 test parts on ordinary GitHub machines.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
tools/ci/use-antt
python3 - <<'EDIT'
from pathlib import Path
f=Path("rattle/bazel/checked.bzl")
s=f.read_text()
old='if extension not in ["contracts", "typing", "theorem"] or'
assert s.count(old)==1
f.write_text(s.replace(old, 'if extension != "theorem" or not ctx.label.package.startswith("compiler/") or'))
EDIT
test -x rattle/build/rattle
test -x rattle/build/antt
mkdir -p measurements
exec > >(tee "measurements/$1.log") 2>&1
trap 'df -h .; du -sh rattle/bazel-bin/ || true' EXIT
lscpu | grep -E 'Model name|^CPU\(s\):'
df -h .
if [ "$1" = record ]; then mkdir -p rattle/build/checked; else test -s rattle/build/checked/sample.json; fi
sudo sysctl --quiet --write kernel.core_pattern=core
/usr/bin/time -f "TEST elapsed %e user %U system %S" tools/ci/measure.py "part-$PART" tools/ci/tests.py "$PART" 21 \
    --define=checked=targets --cache_test_results=no
df -h .
cp profile-"$PART".gz proofs-"$PART".json.gz part-"$PART".json results-"$PART"-of-21.json measurements/
sha256sum rattle/build/rattle rattle/build/antt > measurements/tools
(cd rattle/bazel-bin && find -L . \( -name '*.runfiles' -o -name '*.cache' \) -prune -o -type f \
  \( -name '*.theorem' -o -name '*.records' -o -name '*.contracts' -o -name '*.below' -o -name '*.axioms' \
  -o -name '*.bodies' -o -name '*.rti' -o -name '*.rtc' -o -name '*.o' -o -name '*.linked-theorem' \
  -o -name '*.verdict' -o -name '*.rests_on' -o -name '*.left_out' -o -name '*.interface' -o -name '*.layouts' \) \
  -print0 | LC_ALL=C sort -z | xargs -r0 sha256sum) > measurements/hashes
wc -l measurements/hashes
grep -q '\.theorem$' measurements/hashes
python3 - "$PART" "$1" <<'PY'
import os,sys,json,gzip,collections
from pathlib import Path
p,mode=sys.argv[1:]
base=Path("measurements")
results=json.loads((base/f"results-{p}-of-21.json").read_text())
statuses={k:v["status"] for k,v in results.items()}
print("TARGETS",len(results),collections.Counter(statuses.values()))
(base/"status").write_text(json.dumps(statuses,sort_keys=True))
profile=json.load(gzip.open(base/f"proofs-{p}.json.gz"))
cost=profile["steps"]
records=[]
taken=set()
for folder in Path("rattle/bazel-bin").glob("**/*.record"):
    if not folder.is_dir() or ".runfiles" in str(folder) or ".cache" in str(folder): continue
    [entry]=folder.iterdir()
    if entry.suffix==".taken":
        taken.add(entry.name)
        continue
    assert entry.suffix==".tar"
    name=str(folder.relative_to("rattle/bazel-bin")).removesuffix(".record")
    records.append((entry,name,entry.stat().st_size,cost.get("bazel-out/k8-fastbuild/bin/"+name,0)))
print("PROOFS",len(records),"TAKEN",len(taken),"BYTES",sum(z for f,n,z,t in records))
print("BY TYPE",collections.Counter(n.split(".")[-1] for f,n,z,t in records))
(base/"records").write_text(json.dumps([[f.name,n,z,t] for f,n,z,t in records]))
if mode=="record":
    assert records and not taken
    out=Path("stored")
    out.mkdir()
    used=0
    seconds=0
    # If the whole set won't fit, give the steps with the largest CPU cost per byte first choice.
    for entry,name,size,elapsed in sorted(records,key=lambda row:(-row[3]/row[2],row[1])):
        if used+size>5_995_000_000 or (out/entry.name).exists():
            continue
        os.link(entry,out/entry.name)
        used+=size
        seconds+=elapsed
    print("KEPT",len(list(out.iterdir())),used,"BYTES",round(seconds),"CPU seconds of",round(sum(t for f,n,z,t in records)))
else:
    assert records and taken
PY
if [ "$1" = record ]; then
  (cd stored && sha256sum -- *.tar) > measurements/entries
else
  for f in tools hashes status; do cmp "measurements/$f" "prev/measurements/$f"; done
  echo 'Matched all checked outputs and test results'
fi
