#!/usr/bin/env bash
# Both sides get main's compiler, and main's sources build with it.
. "$1/tools/ci/once/common.sh"
cd "$repo"
export USE_BAZEL_VERSION; USE_BAZEL_VERSION=$(cat rattle/.bazelversion)
git show 11849151d3:tools/ci/diff.py > /tmp/old.py; cp tools/ci/diff.py /tmp/new.py; cp main/rattle/build/rattle /tmp/compiler
git -C "$repo" config --global --add safe.directory '*'
rm -rf edited; cp -r main edited; mkdir -p edited/tools/ci
# counts builds: each call of Bazel is one line
mkdir -p /tmp/bin; real=$(command -v bazelisk)
printf '#!/usr/bin/env bash\necho "$1" >> /tmp/calls\nexec %s "$@"\n' "$real" > /tmp/bin/bazelisk; chmod +x /tmp/bin/bazelisk
PATH=/tmp/bin:$PATH
one() { # NAME SCRIPT TARGET
  cp "$2" edited/tools/ci/diff.py; chmod +x edited/tools/ci/diff.py
  rm -rf /tmp/w difference /tmp/calls; mkdir /tmp/w
  (cd edited/rattle && "$real" clean --expunge > /dev/null 2>&1)
  timed "$1" python3 edited/tools/ci/diff.py main "$3"
  echo "NOTED $1: calls $(sort /tmp/calls | uniq -c | tr -s ' \n' ' ')"; cat $out/last.log | grep -v "^INFO\|^Loading\|^Analy" | cut -c1-200 | head -12
}
for target in //library/std //compiler/mir; do
  for round in 1 2; do
    cp /tmp/compiler edited/rattle/build/rattle; one "old $target $round" /tmp/old.py "$target"; cp difference/summary.txt /tmp/old.txt
    cp /tmp/compiler edited/rattle/build/rattle; one "new $target $round" /tmp/new.py "$target"
    cmp /tmp/old.txt difference/summary.txt && echo "SAME summary for $target" || echo "OTHER summary for $target"
  done
done
# One more byte at the end of the program makes it another compiler for Bazel, which writes the same MIR
cp /tmp/compiler edited/rattle/build/rattle; chmod u+w edited/rattle/build/rattle; printf x >> edited/rattle/build/rattle
one "PLANTED other bytes //compiler/mir" /tmp/new.py //compiler/mir
