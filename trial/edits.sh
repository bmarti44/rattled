#!/bin/bash
# TRIAL. How long deflate's theorem takes as its author edits it (NAME.dev), with AnTT's cache kept and with it emptied.
set -euo pipefail
cd "$(dirname "$0")/../rattle"
export RATTLE_DEV_STATE=/tmp/dev
target=//examples/zlib/deflate:deflate.dev
run() {
  bazelisk build --noshow_progress "$target" 2> /dev/null
  local from=$(date +%s.%N) status=0
  bazelisk run --noshow_progress "$target" > /tmp/said 2>&1 || status=$?
  echo "[edit] $1: $(awk -v a="$from" -v b="$(date +%s.%N)" 'BEGIN { printf "%.1f", b - a }') s, status $status, cache $(du -sm /tmp/dev/theorem.cache | cut -f1) MB, $(tail -1 /tmp/said)"
  [ $status = 0 ] || tail -40 /tmp/said
}
edit() { # FILE OLD NEW
  [ "$(grep -cF "$2" "$1")" = 1 ] || { echo "$1 has not one line with $2"; exit 1; }
  python3 -I -c 'import sys; p, a, b = sys.argv[1:]; s = open(p).read(); open(p, "w").write(s.replace(a, b))' "$@"
}
sources=examples/zlib/deflate/src
run "from nothing"
run "nothing edited, cache kept"
edit $sources/prices.rt '([8u32; ALL]' '([9u32; ALL]'
run "one line of prices.rt, cache kept"
rm -rf /tmp/dev/theorem.cache
run "the same, cache emptied"
edit $sources/passes.rt 'hashes: [0; STRETCH]' 'hashes: [1; STRETCH]'
run "one line of passes.rt, cache kept"
rm -rf /tmp/dev/theorem.cache
run "the same, cache emptied"
# A lemma more in a file that others import.
python3 -I - <<'P'
p = "examples/zlib/deflate/proofs/Counting.antt"
s = open(p, encoding="utf-8").read()
i, j = s.index("pub product :"), s.index("pub as_words :")
open(p, "w", encoding="utf-8").write(s[:j] + s[i:j].replace("product", "product_again") + s[j:])
P
run "one lemma more in proofs/Counting.antt, cache kept"
rm -rf /tmp/dev/theorem.cache
run "the same, cache emptied"
