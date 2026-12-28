#!/bin/bash
# mac.sh THREADS: whether macOS's own `cmp` crashes as it starts under a limit on address space.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
at=$1/plain/library/std/tests/threads/released/released_test
name=library/std/tests/threads/released/released
chmod -R u+rwx "$1"
sw_vers
# The scripts, from both forms of defs.bzl. The old one has to be the one that failed.
for form in old new; do
  defs=$here/old.bzl; [ $form = old ] || defs=$here/../rattle/tests/defs.bzl
  python3 "$here/script_of.py" "$defs" released $name yes "-s 16384" "-v 278528" > "$at/$form.sh"
  chmod +x "$at/$form.sh"
done
cmp "$at/old.sh" "$at/${name}_test.sh" && echo "the old script is the one that failed"

cat > alone.sh <<'S'
#!/bin/sh
# alone.sh LIMIT OUT: 100 starts of cmp under this limit, or none.
if [ "$1" != none ]; then
  used=0 step=$((1 << 40))
  while [ $step -gt 512 ]; do
    ulimit -S -v $((used + step)) 2> /dev/null || used=$((used + step))
    step=$((step / 2))
  done
  ulimit -s 16384 || exit
  ulimit -v $((used + $1)) || exit
fi
n=0
while [ $n -lt 100 ]; do
  cmp /dev/null /dev/null; echo "status $?"
  n=$((n + 1))
done
S
chmod +x alone.sh
# alone LIMIT HUNDREDS: how each start ended
alone() {
  echo "== cmp alone, limit $1, $2 hundred starts, MallocProbGuard=${MallocProbGuard:-}"
  : > said
  time seq "$2" | xargs -P 3 -I N sh -c "./alone.sh $1 2>> said" | sort | uniq -c
  sed 's/line [0-9]*: *[0-9]*/line/' said | sort | uniq -c | sort -rn | head -5
}
# Each program of Apple's takes a guarding allocator by chance, once in many starts. This asks for it.
export MallocProbGuard=1
for limit in none 1000000 278528 262144; do alone $limit 20; done
unset MallocProbGuard
for limit in none 278528; do alone $limit 3000; done

cat > often.sh <<'S'
#!/bin/sh
# often.sh FORM: one run of the test, in a folder of its own.
TEST_TMPDIR=$(mktemp -d) && export TEST_TMPDIR
said=$(./$1.sh 2>&1); status=$?
rm -rf "$TEST_TMPDIR"
echo "status $status: $said" | sed 's/line \([0-9]*\): *[0-9]*/line \1/' | tr '\n' ' '
echo
S
cp often.sh "$at/"; chmod +x "$at/often.sh"
for form in old new; do
  echo "== the whole test, $form script"
  (cd "$at" && time seq 20000 | xargs -P 3 -I N ./often.sh $form | sort | uniq -c)
done

echo "== crash reports"
sleep 20
ls ~/Library/Logs/DiagnosticReports | sed 's/-20.*//' | sort | uniq -c
for report in $(ls ~/Library/Logs/DiagnosticReports/cmp* 2> /dev/null | head -3; ls ~/Library/Logs/DiagnosticReports/{bash,released}* 2> /dev/null | head -3); do
  echo "-- $report"
  python3 -I - "$report" <<'P'
import json, sys
text = open(sys.argv[1]).read().split("\n", 1)[1]
said = json.loads(text)
for key in ("procName", "parentProc", "exception", "termination", "asi", "vmSummary"):
    print(key, said.get(key))
images = said["usedImages"]
for frame in said["threads"][said.get("faultingThread", 0)]["frames"][:25]:
    print("  ", images[frame["imageIndex"]].get("name"), frame.get("symbol"), frame.get("imageOffset"))
P
done
true
