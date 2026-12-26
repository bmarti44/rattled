#!/bin/bash
# Stage 1 by the tree's own scripts, as bootstrap.sh makes it. Each process is noted, and one in 100 runs under perf.
source trial/prepare.sh
tar -x --zstd -f ../state/stage0.tar.zst # AnTT and the generated sources, from the run `whole`
timed_antt
export PERF_EVERY=100 PERF_HZ=99
if [ -e "$TRIAL/until-mir" ]; then # stop before the survey
  sed -i 's|^"$here/../../bootstrap/assemble.sh" made$|exit 0|' reference/stage0/stage0.sh
  grep -qx 'exit 0' reference/stage0/stage0.sh
fi
(while sleep 5; do awk '/^MemTotal/ { total = $2 } /^MemAvailable/ { print int((total - $2) / 1024) }' /proc/meminfo; done > "$OUT/memory.txt") &
sampler=$!
status=0
began=$SECONDS
compile_with_antt build/stage1/bootstrap 2>&1 | "$TRIAL/stamp" || status=$?
echo "STAGE 1: $((SECONDS - began)) s, status $status"
kill $sampler
echo "MEMORY in use at most: $(sort -n "$OUT/memory.txt" | tail -n 1) MiB; at first $(head -n 1 "$OUT/memory.txt")"
sha256sum build/stage1/bootstrap || true
report | tee "$OUT/usage.md"
cd build/stage1/bootstrap.work
sha256sum src/Mir*.antt src/{BuiltIn,Definers}.antt Main statics skipped > "$OUT/mir.sums" || true
tar -c src/Mir*.antt | zstd -q -6 -T0 > "$OUT/mir.tar.zst" || true
wc -c src/Crate_*.antt src/Indexes_*.antt | sort -n | tail -n 200 > "$OUT/sizes.txt" || true
cp batches errors ended Ends "$OUT/" 2> /dev/null || true
cat errors 2> /dev/null | tail -n 20 || true
cd "$PERF_DIR"
for kind in check nf.StepSyntax nf.StepPart nf.StepImported nf.StepNamed nf.StepMir nf.StepSurvey nf.StepPiece; do
  find . -maxdepth 1 -name "$kind*.data" | sort > ../list
  [ -s ../list ] || continue
  xargs -a ../list python3 -I "$TRIAL/profile.py" "$PERF" > "$OUT/profile-$kind.txt" 2>&1 || true
done
rm -rf "$PERF_DIR"
exit $status
