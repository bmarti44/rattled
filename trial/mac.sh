#!/bin/bash
# TRIAL. The kept files on macOS, with its own bash and tools. mac.sh RATTLE NEW
set -uo pipefail
echo "bash $BASH_VERSION"; cp "$2" "$1/rattle-run"
export XDG_CACHE_HOME=$PWD/cache
kept=$XDG_CACHE_HOME/rattled/kept
printf 'fn main() -> u8 {\n    let mut n: u8 = 1;\n    for _ in 0..3 {\n        n = n / 2 + 1;\n    }\n    n\n}\n' > small.rt
run() {
  local status=0 began=$SECONDS
  /bin/bash "$1/rattle-run" "${@:4}" --output out small.rt > said 2>&1 || status=$?
  took=$(grep -c 'takes the proofs' said)
  grep -h 'neither takes nor keeps' said
  echo "$2: status $status, took $took, $((SECONDS - began)) s"
  [ "$took" = "$3" ] || { echo "WRONG: $2"; cat said; failed=1; }
}
failed=0
run "$1" first 0; cat said
run "$1" second 1
run "$1" 'from nothing' 0 --disk-cache=off
ls -lde "$kept" "$kept"/* "$kept"/*/*
chmod 755 "$kept"; run "$1" 'rights' 0; chmod 700 "$kept"
chmod +a "everyone allow list,search" "$kept"; ls -lde "$kept"; run "$1" 'an access list' 0; chmod -N "$kept"
run "$1" 'closed again' 1
old=$(date -v-15d +%Y%m%d%H%M) name=$(printf 'a%.0s' {1..64})
things() { mkdir -p "$1/notes" "$1/$name" "$1/${name//a/c}"; touch "$1/${name//a/c}/made-by-rattle-run" "$1/text"; touch -t "$old" "$1"/{notes,text,"$name","${name//a/c}"}; }
mkdir -m 700 private; things private; mv "$kept" elsewhere; ln -s "$PWD/private" "$kept"
run "$1" 'a link' 0; grep -q 'neither takes' said || { echo "WRONG: silent"; failed=1; }
[ "$(ls private | wc -l)" -eq 4 ] || { echo "WRONG: a link's things"; ls private; failed=1; }
rm "$kept"; mv elsewhere "$kept"
own=$(echo "$kept"/*); things "$kept"; touch -t "$old" "$own"
run "$1" 'after a long pause' 1; ls "$kept"
[ -d "$own/state" ] && [ -d "$kept/notes" ] && [ -d "$kept/$name" ] && [ -e "$kept/text" ] && [ ! -e "$kept/${name//a/c}" ] ||
  { echo "WRONG: what the clean-up deleted"; failed=1; }
file=$(find "$kept" -name '*.oantt' | head -n 1)
printf x >> "$file"; run "$1" damage 0; run "$1" 'after it' 1
sed -i '' 's/n \/ 2/n \/ 4/' small.rt; run "$1" 'an edit' 1
(ulimit -S -n 500; run "$1" 'another limit' 0; exit $failed) || failed=1
exit $failed
