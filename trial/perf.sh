#!/bin/bash
# Where single steps spend their time, alone on the machine, after both builds. It writes files again, so it comes last.
set -uo pipefail
top=$PWD
cd new/rattle
export TRACER=none
[ -n "${PERF:-}" ] || { echo "no perf"; exit 0; }
TIMEFORMAT='alone: %R s on the clock, %U s of user, %S s of system'

show() { # LABEL COMMAND..
  local label=$1
  shift
  echo
  echo "#### $label"
  time "$@" > /dev/null 2>&1
  "$PERF" record -q -e cpu-clock -F 499 -o "$top/perf.data" -- "$@" > /dev/null 2>&1
  "$PERF" report -i "$top/perf.data" --stdio --no-children -g none --percent-limit 0 --sort symbol 2> /dev/null | grep -v '^#' | grep . > "$top/perf.txt"
  head -28 "$top/perf.txt" | cut -c1-170
  python3 -I ../trial/by_crate.py "$top/perf.txt"
}

step() {
  local words
  words=$(python3 -B ../trial/new.py --argv "$1") || return 0
  eval "set -- \"\$1\" $words"
  show "$@"
}

show "antt nf, not optimized" build/cargo/release/antt nf --whole --no-cache compiler/backend/abi/tables/assembly/src/Print.antt text
for it in "2 interface core" "2 interface assembled" "2 object assembled" "2 object driver" "3 bodies assembled" "3 object assembled" "3 object driver" \
  "4 bodies assembled" "4 object assembled" "4 object driver" "5 object assembled" "5 object driver" "5 object simplify"; do
  step "$it"
done
