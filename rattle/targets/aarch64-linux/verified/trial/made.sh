#!/bin/bash
# Throwaway: by-compiler/recheck.sh on a program. Its compiler is the ordinary build of the small compiler, without a proof, in
# place of what by-compiler/compiler.sh will leave.
set -euo pipefail
shopt -s inherit_errexit
exec 2>&1
# made.sh TOOLS FOLDER OUTPUT, where TOOLS has what was built for Linux, and FOLDER is the program's.
tools=$(realpath "$1") folder=$2 result=$(realpath "$3")
export ANTT=$tools/antt ANTT_CORE=$tools/antt-core LISTING=$tools/listing RUN_UNDER='' KERNEL=both JOBS=4 LC_ALL=C
compiler=$tools/verified name=${folder##*/} out=$(mktemp -d)
rattle=$(realpath "$(dirname "$0")/../../../..")
say() { echo "== $(date +%T) $*"; }
cd "$rattle"
bin=$(realpath "${BIN:-bazel-bin}")
bootstrap/recheck/for-target.sh aarch64-linux linux "$out/system"
BIN=$bin "$out/system/rattle/bootstrap/recheck/caches.sh" $folder > "$out/listed"
mapfile -t caches < "$out/listed"
printf '%s\n' "${caches[@]}"

# compiles_in FOLDER: what the compiler's claim in $out/linux says of an output, as compiler.sh writes it down.
compiles_in() (
  here=$rattle/bootstrap/recheck root=$rattle program=verified caches=("${caches[@]}")
  source "$here/session.sh"
  prepare
  tree=$out/linux/rattle
  session "$out/claim-$1"
  claim_from_source verified
  mkdir "$out/$1"
  compiles_of "$out/$1/verified.compiles" claim.cache
)

say "what the compiler's claim says of an output, in its own tree"
bootstrap/recheck/for-target.sh aarch64-linux linux "$out/linux"
compiles_in compiler
wc -l "$out/compiler/verified.compiles"
cp "$compiler" "$out/compiler/verified"
(cd "$out/compiler" && sha256sum verified > verified.sha256)

say "MIR"
"$out/system/rattle/bootstrap/recheck/mir.sh" "$LISTING" $folder > "$out/$name.mir"
export MIR=$out/$name.mir
export SAME_AS=$rattle/../${MADE:-proof/$folder}/$name.baseline
if [ ! -e "$SAME_AS" ]; then
  # A run with older proofs has no such file. Then this shows all steps up to the comparison, which has to refuse an empty file.
  SAME_AS=$out/empty
  : > "$SAME_AS"
fi

say "the recheck"
status=0
COMPILER=$out/compiler WORK=$out/work bootstrap/recheck/by-compiler/recheck.sh aarch64-linux $name "$out/$name" "${caches[@]}" > "$out/first" 2>&1 || status=$?
cat "$out/first"
say "ended with $status"
made=$out/work/program/made
if [ -e "$made" ] && ! cmp -s "$made" "$SAME_AS"; then
  say "what differs"
  mkdir -p "$result/differ-$name"
  cp "$made" "$result/differ-$name/by-verified"
  cp "$SAME_AS" "$result/differ-$name/by-rattle"
  cp "$out/work/program/cut.mir" "$MIR" "$result/differ-$name"
  "$compiler" compile --unproved < "$MIR" > "$result/differ-$name/by-verified-uncut" || echo "the uncut MIR isn't compiled"
  (
    cd "$result/differ-$name"
    ls -l; sha256sum ./*; cmp -l by-verified by-rattle | wc -l; cmp -l by-verified by-rattle | head -n 60
    for it in by-verified by-rattle; do readelf -SWl $it > $it.sections; readelf -sW $it > $it.symbols; done
    diff by-verified.sections by-rattle.sections && echo "the sections are laid out alike"
    diff by-verified.symbols by-rattle.symbols | head -n 60
  ) || :
fi
if [ ! -s "$SAME_AS" ]; then
  [ $status != 0 ]
  tail -n 1 "$out/first" | grep -q 'rattle made another executable of this program'
  [ ! -e "$out/$name" ]
  sha256sum "$out/work/program/made"
  mkdir -p "$result/$name"
  cp "$out/work/program/made" "$result/$name/$name"
  say "NOTHING TO COMPARE WITH, and all steps before that went through"
  exit
fi
[ $status = 0 ]
file -b "$out/$name"; ls -l "$out/$name"
if [ "${PLANTED:-}" = no ]; then # run 52174102208 plants them
  mkdir -p "$result/$name"
  cp "$out/$name" "$MIR" "$result/$name"
  say "DONE, with nothing planted"
  exit
fi

# mistake NAME FILE FROM TO: changes that only in the compiler's session.
mistake() {
  say "refused if only the compiler's session has another $1"
  local file=$out/linux/rattle/$2
  cp "$file" "$out/kept"
  [ "$(grep -cF -- "$3" "$file")" = 1 ]
  python3 -I -c 'import sys; p, a, b = sys.argv[1:]; s = open(p).read(); open(p, "w").write(s.replace(a, b))' "$file" "$3" "$4"
  ! diff "$out/kept" "$file"
  compiles_in "$1"
  cp "$out/kept" "$file"
  ! diff "$out"/{compiler,"$1"}/verified.compiles
  cp "$out"/compiler/verified{,.sha256} "$out/$1"
  if COMPILER=$out/$1 WORK=$out/work-$1 bootstrap/recheck/by-compiler/recheck.sh aarch64-linux $name "$out/none" "${caches[@]}" > "$out/said" 2>&1; then echo FAILED; exit 1; fi
  tail -n 6 "$out/said" | cut -c1-400
  grep -q 'the compiler was proved for another meaning of its claim' "$out/said"
  [ ! -e "$out/none" ]
}
mistake Compiles targets/aarch64-linux/verified/specs/Compiling.antt 'config.stack_size ≡ 8 * 1024 * 1024' 'config.stack_size ≡ 9 * 1024 * 1024'
mistake short-type bootstrap/recheck/types/core-crate-declarations.antt 'option-Option-Value T = option-Option T' \
  'option-Option-Value T = let it : Type 0 = option-Option T in it'

say "a crate that nobody proved has to be refused, by each kernel"
# As if only the contracts of `std` had been checked.
for kernel in new proved; do
  few=()
  for cache in "${caches[@]}"; do case $cache in */std.theorem.cache | */std.typing.cache) ;; *) few+=("$cache") ;; esac; done
  [ ${#few[@]} -lt ${#caches[@]} ]
  if KERNEL=$kernel COMPILER=$out/compiler WORK=$out/work3-$kernel bootstrap/recheck/by-compiler/recheck.sh aarch64-linux $name - "${few[@]}" > "$out/said" 2>&1; then
    echo "FAILED: $kernel accepts it"; exit 1
  fi
  tail -n 6 "$out/said" | cut -c1-400
  grep -qE 'has no whole file|no definition .Rattle-std-' "$out/said" || { echo "FAILED: refused, but not for the theorem that is missing"; exit 1; }
done

# flip FILE: changes one bit in its middle.
flip() {
  local at=$(($(stat -c %s "$1") / 2)) byte
  byte=$(od -An -tu1 -j "$at" -N1 "$1")
  printf "\\x$(printf %02x $((byte ^ 1)))" | dd of="$1" bs=1 seek="$at" conv=notrunc status=none
}

say "a compiler with one changed bit has to be refused"
cp -r "$out/compiler" "$out/flipped"
chmod u+w "$out/flipped/verified"
flip "$out/flipped/verified"
[ "$(cmp -l "$out"/{compiler,flipped}/verified | wc -l)" = 1 ]
if COMPILER=$out/flipped WORK=$out/work4 bootstrap/recheck/by-compiler/recheck.sh aarch64-linux $name "$out/none" "${caches[@]}" > "$out/said" 2>&1; then echo FAILED; exit 1; fi
tail -n 3 "$out/said"
grep -q 'verified: FAILED' "$out/said"
[ ! -e "$out/none" ]

say "one changed bit in the executable that rattle made has to be refused"
cp "$SAME_AS" "$out/$name.changed"
chmod u+w "$out/$name.changed"
flip "$out/$name.changed"
[ "$(cmp -l "$SAME_AS" "$out/$name.changed" | wc -l)" = 1 ]
if SAME_AS=$out/$name.changed COMPILER=$out/compiler WORK=$out/work5 bootstrap/recheck/by-compiler/recheck.sh aarch64-linux $name "$out/none" "${caches[@]}" > "$out/said" 2>&1; then echo FAILED; exit 1; fi
tail -n 3 "$out/said"
grep -q 'rattle made another executable of this program' "$out/said"
[ ! -e "$out/none" ]

say "the file"
sha256sum "$out/$name"
mkdir -p "$result/$name"
cp "$out/$name" "$MIR" "$result/$name"
say "ALL DONE"
