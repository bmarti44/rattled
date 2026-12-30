#!/usr/bin/env bash
# By the Rattled project. Trial. Repeat the Mac proof job on two machines, passing a disk cache within this trial alone.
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
names = text.split("- target: aarch64-macos\n            loads: plain\n            targets: >-\n")[1].split("\n          #")[0]
for label in names.split():
    assert label.startswith("//")
    print(label)
PY
)
test "${#labels[@]}" -gt 8
printf '%s\n' "${labels[@]}"
test ! -d rattle/build/checked
tmp=$RUNNER_TEMP/bazel-check
mkdir -p "$tmp" measurements
exec > >(tee "measurements/$1.log") 2>&1
cold=$tmp/cold
mkdir -p "$cold"
sha256sum rattle/build/rattle
trap 'df -h .; du -sh "$cold" || true' EXIT
df -h .
run_once() {
  local label=$1
  shift
  (cd rattle && bazelisk clean)
  if [[ "$label" == again || "$label" == edited ]]; then
    available=$(df -B1 --output=avail . |tail -1)
    if ((available < 48 * 1024 * 1024 * 1024)); then
      echo "Less than 48 GiB free for the proof outputs."
      exit 1
    fi
  fi
  # All passes use the same local compiler. Test results are never reused.
  echo "### PASS $label"
  /usr/bin/time -f "PASS $label %e elapsed" tools/ci/tests.py 1 1 --define=target=aarch64-macos --define=loads=plain \
    --define=checked=off --cache_test_results=no "$@" "${labels[@]}"
  du -sh "$cold" rattle/bazel-bin/ || true
  cp results-1-of-1.json "$tmp/$label.results"
  if [ "$label" != minimal ]; then
  (cd rattle/bazel-bin && find -L . \( -name '*.runfiles' -o -name '*.cache' \) -prune -o -type f \
     \( -name '*.theorem' -o -name '*.records' -o -name '*.contracts' -o -name '*.below' -o -name '*.axioms' \
       -o -name '*.bodies' -o -name '*.rti' -o -name '*.rtc' -o -name '*.o' -o -name '*.linked-theorem' \
       -o -name '*.verdict' -o -name '*.rests_on' -o -name '*.left_out' -o -name '*.interface' -o -name '*.layouts' \) \
     -print0 | LC_ALL=C sort -z | xargs -r0 sha256sum) > "$tmp/$label.hashes"
  wc -l "$tmp/$label.hashes"
  grep -q "\\.theorem$" "$tmp/$label.hashes"
  grep -E '/compiler/resolve/[^/]*\.theorem$' "$tmp/$label.hashes" |sed -n '1,4p' || true
  fi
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
case "$1" in
record)
run_once record --disk_cache="$cold"
(cd rattle && bazelisk clean)
sha256sum rattle/build/rattle > "$tmp/binaries"
if [[ -e rattle/build/antt ]]; then sha256sum rattle/build/antt >> "$tmp/binaries"; fi
(cd "$tmp" && /usr/bin/time -f 'PACK %e elapsed' bash -euo pipefail -c 'tar -cf - -C cold . | zstd -1 -qT0 -c | split -b 1024m -d - block-')
du -ch "$tmp"/block-* |tail -1
(cd "$tmp" && /usr/bin/time -f 'HASH %e elapsed' sha256sum block-* record.status record.hashes binaries > sums)
;;
again)
(cd "$tmp" && /usr/bin/time -f 'VERIFY %e elapsed' sha256sum -c sums)
sha256sum -c "$tmp/binaries"
(cd "$tmp" && /usr/bin/time -f 'UNPACK %e elapsed' bash -euo pipefail -c 'cat block-* | zstd -qdc | tar -C cold -xf -')
rm "$tmp"/block-*
du -sh "$cold"
run_once minimal --disk_cache="$cold"
diff -u "$tmp/record.status" "$tmp/minimal.status"
echo "Matched all results on the second machine before requesting the intermediate files"
run_once again --disk_cache="$cold" --remote_download_outputs=all
compare record again
;;
*) exit 2 ;;
esac
cp "$tmp/"*.status "$tmp/"*.hashes measurements/
df -h .
