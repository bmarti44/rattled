#!/bin/bash
# What the reference's own tests don't try: the README's command, a list that isn't there, and an uncompiled function.
set -euo pipefail
export LC_ALL=C
cd rattle
stage_0=reference/stage0/stage0.sh
mkdir ../try
printf 'fn main() -> u8 { 3 }\n' > ../try/three.rt
cp reference/tests/programs/program/skipped_impl.rt ../try/skipped.rt
printf 'core library/core/src/lib.rt\napp ../try/skipped.rt\n' > small
printf '%s\n' 'core library/core/src/lib.rt' 'os library/os/src/lib.rt' 'access library/access/src/lib.rt os' \
  'heap library/heap/src/lib.rt os' 'global library/global/src/lib.rt' 'alloc library/alloc/src/lib.rt global' \
  'std library/std/src/lib.rt os access heap global alloc' 'app ../try/three.rt std' > large

status=0; SKIPPED=not-there $stage_0 --unproved small ./app || status=$?
[ $status = 2 ]; echo "GOOD: a list that isn't there ends with 2"

WORK=$PWD/../try/small
export WORK
status=0; SKIPPED=bootstrap/skipped $stage_0 --unproved small ./app 2> said || status=$?
cat said; [ $status = 1 ] && [ ! -e app ]
grep "^error: SKIPPED doesn't list " said | sed "s/^error: SKIPPED doesn't list //" > own
grep -q '^app::_: ' own; [ "$(wc -l < own)" = 1 ]; echo "GOOD: it names the impl alone"

cat bootstrap/skipped own > allowed
status=0; SKIPPED=allowed $stage_0 --unproved small ./app 2> said || status=$?
cat said; [ $status = 1 ] && [ ! -e app ]
[ "$(grep '^error: ' said)" = "error: UNCOMPILED doesn't list app::through" ]; echo "GOOD: it names the function that would trap"

echo app::through > uncompiled
SKIPPED=allowed UNCOMPILED=uncompiled $stage_0 --unproved small ./app
status=0; ./app || status=$?
[ $status = 133 ]; echo "GOOD: with both lists it goes on as before"

WORK=$PWD/../try/large
SKIPPED=bootstrap/skipped $stage_0 --unproved large ./app
status=0; ./app || status=$?
[ $status = 3 ]; echo "GOOD: the README's command"
