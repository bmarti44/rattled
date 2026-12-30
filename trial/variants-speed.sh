#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Repeat two parts of the edit tests with different thread counts for each compiler.
set -euo pipefail
export LC_ALL=C
lscpu | grep -E 'Model name|^CPU\(s\):'
cd rattle
sha256sum build/rattle
python3 - <<'PY'
from pathlib import Path
p=Path("tests/programs/variants.sh")
s=p.read_text()
assert s.count('"$RATTLE" $1 --library-crates')==1
s=s.replace('"$RATTLE" $1 --library-crates','/usr/bin/time -q -a -o "$work/durations" -f "STEP $1 $2 %e %U %S %M %x" "$RATTLE" $1 --library-crates')
s=s.replace('--threads 8 --output','--threads "$DUR_THREADS" --output')
s=s.replace('    echo "$1 took ', '    cat "$work/durations"\n    echo "$1 took ')
p.write_text(s)
PY
git diff --stat
tmp=$(mktemp -d)
run_variant() {
  local part=$1 th=$2 id=$3
  echo "Starting $part/$th $id"
  /usr/bin/time -f "TEST $part $th $id %e %U %S %M" bazelisk test --noshow_progress --test_output=errors --define=checked=off --test_env=VARIANTS="$part/18" --test_env=DUR_THREADS="$th" --nocache_test_results --nobuild_runfile_links //tests/programs:variants_test
  log=bazel-testlogs/tests/programs/variants_test/test.log
  grep -E '^.+ (fails|proves):' "$log" | LC_ALL=C sort > "$tmp/$part-$id"
  if [[ $id != 1 ]]; then cmp "$tmp/$part-1" "$tmp/$part-$id"; fi
  grep ' took .* seconds' "$log" | head -30
  sed -n '/^STEP /p' "$log" | awk '$1=="STEP" {print}' >"$tmp/$part-$id.steps"
  python3 - "$part" "$th" "$id" "$tmp/$part-$id.steps" <<'PY'
from collections import Counter
import sys
p,t,i,file=sys.argv[1:]
wall,cpu,count,peak=Counter(),Counter(),Counter(),Counter()
for line in open(file):
    tag,step,crate,w,u,s,m,code=line.split()
    wall[step]+=float(w)
    cpu[step]+=float(u)+float(s)
    count[step]+=1
    peak[step]=max(peak[step],int(m))
assert len(count)>0
print('VARIANT',p,t,i,'CPU seconds',round(cpu.total(),2),'actions',count.total())
for step,dur in cpu.most_common():
    print('STEPS',p,t,i,step,'count',count[step],'CPU',round(dur,2),'elapsed sum',round(wall[step],2),'peak KiB',peak[step])
PY
  echo "Checked $(wc -l < "$tmp/$part-$id") answers"
}
# Time the build separately so the first sample only times what the test does.
bazelisk build --noshow_progress --define=checked=off --nobuild_runfile_links //tests/programs:variants_test
run_variant 9 8 1
run_variant 9 1 2
run_variant 9 2 3
run_variant 9 8 4
run_variant 1 1 1
run_variant 1 8 2
run_variant 1 2 3
run_variant 1 1 4
