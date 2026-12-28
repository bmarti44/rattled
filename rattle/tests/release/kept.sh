#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# ../../rattle-run keeps AnTT's files between two runs of one program. With them it has to say and make just what it does
# from nothing, and what isn't as it was left has to end in a proof from nothing.
set -euo pipefail

top=$PWD
[[ $RATTLE == /* ]] || RATTLE=$PWD/$RATTLE
export RATTLE
source "$top/tests/prover/edited/edits.sh"
mkdir -p "$1/release/build" "$1/programs"
cd "$1"
cp -L "$top/rattle-run" release
ln -s "$top/bazel/release" release/build/release
export XDG_CACHE_HOME=$PWD/cache
kept=$XDG_CACHE_HOME/rattled/kept

# The compiler, and what a case has happen right after the step that proves the program's functions.
cat > release/build/rattle << 'END'
#!/bin/bash
"$RATTLE" "$@" || exit
[ "$1" != theorem ] || eval "${AFTER:-}"
END
chmod +x release/build/rattle

failed=0
wrong() {
  echo "WRONG: $1"
  failed=1
}

cp -RL "$top/tests/prover/edited/low" first
chmod -R u+w first
rm first/BUILD.bazel
mv first/src/lib.rt first/src/main.rt
printf '\nfn main() -> u8 {\n    larger(coded(1), count(3))\n}\n' >> first/src/main.rt
# shellcheck disable=SC2034 # each_edit reads them
source=low/src/main.rt specs=low/specs/Lib.antt proofs=low/proofs/Lib.antt
again() { rm -rf programs/low && cp -R first programs/low; }

# run NAME OPTION...: proves the program, and leaves NAME, NAME.status, what it said and whether it took kept files.
takes='takes the proofs of an earlier run that still hold'
run() {
  local status=0 began=$EPOCHREALTIME
  "${script:-release/rattle-run}" --output "$1" "${@:2}" programs/low > "$1.said" 2>&1 || status=$?
  echo $status > "$1.status"
  echo "$(((${EPOCHREALTIME/./} - ${began/./}) / 1000)) ms" > "$1.time"
  [ "$(head -n 1 "$1.said" | grep -c "$takes")" = 1 ] && echo yes > "$1.took" || echo no > "$1.took"
  grep -v "$takes" "$1.said" > "$1.rest" || true
}

# same TOOK: the runs `clean` and `kept` say and make the same, and the second took files or didn't.
same() {
  cmp clean.status kept.status && cmp clean.rest kept.rest || { wrong 'it ends otherwise than from nothing'; head -c 3000 kept.said; }
  [ ! -e clean ] || cmp clean kept || wrong 'it makes another program than from nothing'
  [ "$(< clean.took)" = no ] || wrong '--from-nothing took something'
  [ "$(< kept.took)" = "$1" ] || wrong "whether it took files: $(< kept.took)"
  echo "$(< clean.time) from nothing, $(< kept.time) now, took files: $(< kept.took), status $(< kept.status)"
}

# edited TITLE LOW ABOVE [FILE OLD NEW]...: as in ../prover/edited. Each run has the files of the last edit that passed.
edited() {
  echo "== $1"
  # shellcheck disable=SC2034 # apply reads it
  edits=("${@:4}")
  again
  (cd programs && apply)
  rm -f clean kept
  run clean --from-nothing
  run kept
  same yes
  if [ "$2" = - ]; then
    [ "$(< clean.status)" = 0 ] || { wrong refused; head -c 3000 clean.said; }
  elif [ "$(< clean.status)" = 0 ] || ! grep -qF -- "$2" clean.said; then
    wrong "not refused with $2"
    head -c 3000 clean.said
  fi
}

again
run clean --from-nothing
[ ! -e "$kept" ] || wrong '--from-nothing kept something'
run kept
echo '== the first run'
same no
[ "$(< clean.status)" = 0 ] || { cat clean.said; exit 1; }
each_edit

# What is below goes by the program as it was. `state` is the folder of its last files.
echo '== nothing, after all that'
again
run clean --from-nothing
run kept
same yes
state=$(echo "$kept"/*/state)
[ -d "$state" ] || { wrong "not one folder: $state"; exit 1; }

# What is kept, and in which folder, since the same files can be kept anew.
sum() { (cd "$state/.." && stat -c %i state && find . -type f -exec sha256sum {} + | LC_ALL=C sort); }
# one TITLE TOOK [OPTION...]: one more run, of which AFTER may change something.
one() {
  echo "== $1"
  run kept "${@:3}"
  same "$2"
}
# unchanged TITLE TOOK [OPTION...]: the same, and it keeps nothing.
unchanged() {
  sum > before
  one "$@"
  sum | cmp - before || wrong 'it kept something'
}
# without TEXT NEW: a copy of the script with one of its rules taken out, to see that a case here depends on it.
without() {
  local text
  text=$(< release/rattle-run)
  [[ $text == *"$1"* ]] || { wrong "rattle-run doesn't have: $1"; return; }
  printf '%s\n' "${text/"$1"/"$2"}" > release/lax
  chmod +x release/lax
}

unchanged 'it is told to take nothing' no --from-nothing
file=$(find "$state/files" -name '*.oantt' | LC_ALL=C sort | head -n 1)

for damage in 'printf x >> "$file"' 'printf x | dd of="$file" bs=1 seek=100 conv=notrunc status=none' ': > "$file"' \
  'rm "$file"' 'cp "$file" "$file.more"' 'rm "$state/sum"' 'chmod 000 "$file"' 'rm -rf "$state/files"'; do
  eval "$damage"
  one "damage: $damage" no
  one 'and after it' yes
done
printf x >> "$file"
without '[ "$(cd "$2" && sum_of .)" = "$(< state/sum)" ]' true
script=release/lax run kept
[ "$(< kept.took)" = yes ] || wrong 'without the comparison of the sums, damage should pass for a kept file'
rm -rf "${state:?}"
one 'its folder is gone' no

for folder in "$kept" "${state%/state}"; do
  for mode in 755 770 701; do
    chmod $mode "$folder"
    unchanged "others have rights: $mode" no
    chmod 700 "$folder"
  done
done
mv "$kept" elsewhere
echo text > "$kept"
one 'a file has the name of its folder' no
rm "$kept"
mv elsewhere "$kept"
one 'the folder is back' yes

echo '== a program whose texts change while it is proved'
echo '== a text is saved'
sum > before
AFTER='sed -i "s/x + 3/3 + x/" programs/low/src/main.rt' run kept
[ "$(< kept.status)" != 0 ] && grep -q 'is out of date' kept.said || { wrong 'the compiler should refuse it'; cat kept.said; }
sum | cmp - before || wrong 'it kept something'
again
without '[ "$(sum_of "${sources[@]}")" != "$before" ]' false
AFTER='sed -i "s/x + 3/3 + x/" programs/low/src/main.rt' script=release/lax run kept
sum | cmp -s - before && wrong 'without the comparison of the texts, it should have kept these files'
again
one 'the text is back' yes
AFTER='mkdir "programs/low/proofs/New" && echo > programs/low/proofs/New/One.antt' unchanged 'a text is added' yes
again

echo '== what else can happen meanwhile'
# shellcheck disable=SC2016 # the wrapper expands it
AFTER='mkdir "$(find "${TMPDIR:-/tmp}" . -maxdepth 2 -name "low.theorem.cache" 2> /dev/null | head -n 1)/run-0"' \
  unchanged 'antt needed a second attempt' yes
AFTER="rm -rf '${state%/state}'" one 'the folder is deleted' yes
one 'and is made again' yes
mkdir "${state%/state}/lock"
unchanged 'another run holds the lock' yes
touch -d '11 hours ago' "${state%/state}/lock"
one 'that run was killed long ago' yes
[ ! -e "${state%/state}/lock" ] || wrong 'the lock is still there'
mkdir "$kept/unused"
touch -d '15 days ago' "$kept/unused"
one 'nobody used a folder for long' yes
[ ! -e "$kept/unused" ] || wrong 'the unused folder is still there'

echo '== a full disk'
mkdir full
cat > full/cp << 'END'
#!/bin/bash
/bin/cp "$@" && find "${!#}" -name '*.oantt' | head -n 1 | xargs truncate -s 100
echo "cp: No space left on device" >&2
exit 1
END
chmod +x full/cp
PATH=$PWD/full:$PATH unchanged 'no file can be copied' no
if unshare --user --map-root-user --mount true 2> /dev/null; then
  for size in 16k 1m; do
    # shellcheck disable=SC2016 # the inner shell expands it
    unshare --user --map-root-user --mount bash -c 'mount -t tmpfs -o mode=700,size="$1" full "$2" && shift 2 && "$@"' \
      - "$size" "$XDG_CACHE_HOME" release/rattle-run --output kept programs/low > kept.said 2>&1 || true
    cmp clean kept || { wrong "a disk of $size changed the result"; cat kept.said; }
  done
else
  echo 'this machine allows no file system of our own, so only the copy that fails was tried'
fi

echo '== several at once'
rm -rf "${state:?}"
for it in 1 2 3 4; do run "side$it" & done
wait
for it in 1 2 3 4; do cmp clean "side$it" && cmp clean.rest "side$it.rest" || wrong "run $it of four differs"; done
one 'after them' yes
[ "$(ls "${state%/state}")" = state ] || wrong "something else was left: $(ls "${state%/state}")"

echo '== other runs of the same text'
[ "$(uname -m)" != x86_64 ] || {
  release/rattle-run --from-nothing -O3 --output clean3 programs/low
  run kept -O3
  [ "$(< kept.took)" = no ] && cmp clean3 kept || wrong 'with -O3'
}
echo '# another one' >> release/build/rattle
one 'with another compiler' no
touch -r release/build/rattle as_it_was
printf 2 | dd of=release/build/rattle bs=1 seek=$(($(stat -c %s release/build/rattle) - 2)) conv=notrunc status=none
touch -r as_it_was release/build/rattle
one 'with one of the same size and date' no
echo > release/build/rattle.dylib
one 'with another second file of it, as on macOS' no
rm release/build/rattle.dylib
(failed=0 && ulimit -S -n 1000 && one 'with another limit' no && [ $failed = 0 ]) || wrong 'with another limit'
mkdir other
cp -R programs other
(failed=0 && cd other && ln -s ../release release && cp ../clean* . && one 'the same program in another folder' no && [ $failed = 0 ]) ||
  wrong 'in another folder'
for it in no yes; do
  release/rattle-run --only grow programs/low 2> said
  [ "$(grep -c "$takes" said)" = "$([ $it = yes ] && echo 1 || echo 0)" ] || wrong "--only, took files: not $it"
done
release/rattle-run --only grow --explain programs/low 2> said > /dev/null
[ ! -s said ] || wrong '--explain took something'

echo 'pub fn one() -> u8 { 1 }' > parts.rt
printf 'mod parts;\nfn main() -> u8 { parts::one() }\n' > several.rt
printf 'fn main() -> u8 { 1 }\n' > single.rt
for it in several single; do
  rm -rf "${kept:?}"
  for _ in 1 2; do release/rattle-run --output "$it" $it.rt 2> said || { wrong "$it"; cat said; }; done
  echo "$it: $(grep -c "$takes" said || true)"
done > takes
[ "$(< takes)" = $'several: 0\nsingle: 1' ] || wrong "a program of one file: $(< takes)"
exit $failed
