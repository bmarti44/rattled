#!/bin/sh
# crash.sh FOLDER WHERE: programs that die, and one of Apple's with little address space left, as in the crash of December 28.
echo "== $2: ours"
"$1/trap_$2"
echo "status $?"
echo "== $2: a shell's child"
sh -c "$1/trap_child_$2; echo status \$?"
echo "== $2: Apple's cmp under a limit"
used=0 step=$((1 << 40))
while [ $step -gt 512 ]; do
  (ulimit -S -v $((used + step)) || exit 3)
  [ $? != 3 ] || used=$((used + step))
  step=$((step / 2))
done 2> /dev/null
for more in 1024 4096 16384 65536 131072 200000; do
  (ulimit -v $((used + more)); exec cmp /dev/null /dev/null)
  echo "cmp with $more KiB: status $?"
done
true
