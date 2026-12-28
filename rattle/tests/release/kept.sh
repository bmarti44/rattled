#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# ../../rattle-run keeps AnTT's files between two runs of one program. With them it has to say and make just what it does
# from nothing, and what isn't as it was left has to end in a proof from nothing.
#
# Each full run has the first part, with one case for each rule that keeps a stale proof out. With the last argument `all`
# there is more: all edits of edits.sh, other kinds of damage and of rights, a copy of the script without a rule, to see that
# a case finds it, runs that are killed or go on at once, small disks, other limits and folders, --only, and programs of one file.
set -euo pipefail

top=$PWD
[[ $RATTLE == /* ]] || RATTLE=$PWD/$RATTLE
export RATTLE
source "$top/tests/prover/edited/edits.sh"
all=
[ "${!#}" != all ] || all=1
mkdir -p "$1/release/build/release/library" "$1/programs"
cd "$1"
cp -L "$top/rattle-run" release
# Links, so that a case can put another file in the place of one.
ln -s "$top"/bazel/release/library/* release/build/release/library
for it in "$top"/bazel/release/*; do [ "${it##*/}" = library ] || ln -s "$it" release/build/release; done
export XDG_CACHE_HOME=$PWD/cache
kept=$XDG_CACHE_HOME/rattled/kept

# The compiler. After the step that proves the program's functions, it counts AnTT's files in $files that this step made
# anew, and does what a case has happen then.
cat > release/build/rattle << 'END'
#!/bin/bash
[ "$1" = theorem ] || exec "$RATTLE" "$@"
[[ " $* " =~ \ --output\ ([^ ]+)\  ]]
files=${BASH_REMATCH[1]}.cache
touch "${files%.cache}.began"
"$RATTLE" "$@" || exit
find "$files" -name '*.oantt' -newer "${files%.cache}.began" | wc -l > "${MADE:-/dev/null}"
eval "${AFTER:-}"
END
chmod +x release/build/rattle

failed=0
wrong() {
  echo "WRONG: $1"
  failed=1
}

cp -RL "$top/tests/prover/edited/low" first
chmod -R u+w first
rm -f first/BUILD.bazel
mv first/src/lib.rt first/src/main.rt
cat >> first/src/main.rt << 'END'

#[unconfined]
fn main() -> u8 {
    let sum = larger(coded(1), count(3));
    if sum > 100 {
        panic!("too large");
    }
    sum
}
END
# shellcheck disable=SC2034 # each_edit reads them
source=low/src/main.rt specs=low/specs/Lib.antt proofs=low/proofs/Lib.antt
again() { rm -rf programs/low && cp -R first programs/low; }

# run NAME OPTION...: proves the program, and leaves NAME, NAME.status, what it said, how many files AnTT made and whether
# the run took kept ones.
takes='takes the proofs of an earlier run that still hold'
leaves='neither takes nor keeps proofs'
run() {
  local status=0 began=$EPOCHREALTIME
  echo - > "$1.made"
  MADE=$PWD/$1.made "${script:-release/rattle-run}" --output "$1" "${@:2}" "${program:-programs/low}" > "$1.said" 2>&1 || status=$?
  echo $status > "$1.status"
  echo "$(((${EPOCHREALTIME/./} - ${began/./}) / 1000)) ms" > "$1.time"
  [ "$(head -n 1 "$1.said" | grep -c "$takes")" = 1 ] && echo yes > "$1.took" || echo no > "$1.took"
  grep -v -e "$takes" -e "$leaves" "$1.said" > "$1.rest" || true
}

# same TOOK: the runs `clean` and `kept` say and make the same, and the second took files or didn't.
same() {
  cmp clean.status kept.status && cmp clean.rest kept.rest || { wrong 'it ends otherwise than from nothing'; head -c 3000 kept.said; }
  [ ! -e clean ] || cmp clean kept || wrong 'it makes another program than from nothing'
  [ "$(< clean.took)" = no ] || wrong '--disk-cache=off took something'
  [ "$(< kept.took)" = "$1" ] || wrong "whether it took files: $(< kept.took)"
  echo "$(< clean.time) from nothing, $(< kept.time) now, took files: $(< kept.took), made: $(< kept.made) of $(< clean.made)," \
    "status $(< kept.status)"
}

# edited TITLE LOW ABOVE [FILE OLD NEW]...: as in ../prover/edited. Each run has the files of the last edit that passed.
some='|another private body|a wrong private body|a wrong proof|a false contract|another meaning of it|'
edited() {
  [ -n "$all" ] || [[ $some == *"|$1|"* ]] || return 0
  echo "== $1"
  seen=$((${seen:-0} + 1))
  # shellcheck disable=SC2034 # apply reads it
  edits=("${@:4}")
  again
  (cd programs && apply)
  rm -f clean kept
  run clean --disk-cache=off
  run kept
  same yes
  if [ "$2" = - ]; then
    [ "$(< clean.status)" = 0 ] || { wrong refused; head -c 3000 clean.said; }
  elif [ "$(< clean.status)" = 0 ] || ! grep -qF -- "$2" clean.said; then
    wrong "not refused with $2"
    head -c 3000 clean.said
  fi
}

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
# refused TITLE: one more run, which leaves the folder alone and says so.
refused() {
  one "$1" no
  grep -q "$leaves" kept.said || wrong "it doesn't say so"
}
# without TEXT NEW: a copy of the script with one of its rules taken out, to see that a case here depends on it.
without() {
  local text
  text=$(< release/rattle-run)
  [[ $text == *"$1"* ]] || { wrong "rattle-run doesn't have: $1"; return; }
  printf '%s\n' "${text/"$1"/"$2"}" > release/lax
  chmod +x release/lax
}
finish() {
  echo "== the end, failed: $failed"
  exit $failed
}

again
run clean --disk-cache=off
[ ! -e "$kept" ] || wrong '--disk-cache=off kept something'
run kept
echo '== the first run'
same no
[ "$(< clean.status)" = 0 ] || { cat clean.said; exit 1; }
state=$(echo "$kept"/*/state)
[ -d "$state" ] || { wrong "not one folder: $state"; exit 1; }
one 'nothing edited' yes
[ "$(< kept.made)" = 0 ] || wrong 'AnTT should have taken all of its files'

each_edit
edited 'a false contract' '`unused` has goals' - $source 'pub fn unused() -> u8 {' 'pub fn unused() -> u8 ensures { result ≡ 4 } {'
[ -n "$all" ] || [ "$seen" = 5 ] || wrong "$seen edits were tried, and not those of \$some"

# What is below goes by the program as it was, and by its last files.
again
run clean --disk-cache=off
one 'the program as it was' yes
file=$(find "$state/files" -name '*.oantt' | LC_ALL=C sort | head -n 1)
printf x | dd of="$file" bs=1 seek=100 conv=notrunc status=none
one 'a file has another byte' no
one 'and after it' yes
chmod 750 "${state%/state}"
sum > before
refused 'others have a right'
sum | cmp - before || wrong 'it kept something'
chmod 700 "${state%/state}"
AFTER='mkdir "programs/low/proofs/New" && echo > programs/low/proofs/New/One.antt' unchanged 'a text is added meanwhile' yes
again
mkdir full
cat > full/cp << 'END'
#!/bin/bash
/bin/cp "$@" && find "${!#}" -name '*.oantt' | head -n 1 | xargs truncate -s 100
echo "cp: No space left on device" >&2
exit 1
END
chmod +x full/cp
PATH=$PWD/full:$PATH unchanged 'a full disk: no file can be copied' no

# What isn't its own stays, however old: old_things FOLDER, all_there FOLDER.
name=$(printf 'a%.0s' {1..64})
old_things() {
  mkdir "$1/notes" "$1/$name"
  echo text | tee "$1/notes/text" "$1/$name/text" > "$1/text"
  ln -s "$PWD/marked" "$1/${name//a/b}"
  touch -h -d '15 days ago' "$1/notes" "$1/$name" "$1/text" "$1/${name//a/b}"
}
all_there() {
  for it in notes/text "$name/text" text "${name//a/b}/text"; do [ -e "$1/$it" ] || wrong "it deleted $it, which isn't its own"; done
}
mkdir marked
touch marked/{text,made-by-rattle-run}
touch -d '15 days ago' marked
mkdir -m 700 private
old_things private
mv "$kept" elsewhere
ln -s "$PWD/private" "$kept"
refused 'its folder is a link'
all_there private
[ "$(ls private | wc -l)" = 4 ] || wrong 'it left something there'
rm "$kept"
mv elsewhere "$kept"
old_things "$kept"
cp -R marked "$kept/${name//a/c}"
touch -d '15 days ago' "$kept/${name//a/c}" "${state%/state}"
sum > before
one 'after a pause of more than two weeks' yes
all_there "$kept"
[ ! -e "$kept/${name//a/c}" ] || wrong 'an old folder of its own is still there'
[ -d "$state" ] || wrong 'it deleted the files that it had just taken'
sum | cmp -s - before && wrong 'it kept nothing'

echo '== with -O3'
[ "$(uname -m)" != x86_64 ] || {
  run kept -O3
  [ "$(< kept.took)" = no ] || wrong 'with -O3 it took files of a run without'
}
other_file() { cp -L --remove-destination "$(realpath "$1")" "$1"; }
other_file release/build/release/library/core.contracts
one "with another file of the library" no
echo '# another one' >> release/build/rattle
one 'with another compiler' no
[ -n "$all" ] || finish

for it in library/core.rti library/std.rtc logic.hashes; do
  other_file "release/build/release/$it"
  one "with another $it" no
done
state=$(ls -td "$kept"/*/state | head -n 1)
file=$(find "$state/files" -name '*.oantt' | LC_ALL=C sort | head -n 1)
unchanged 'it is told to take nothing' no --disk-cache=off

for damage in 'printf x >> "$file"' ': > "$file"' 'rm "$file"' 'cp "$file" "$file.more"' 'rm "$state/sum"' \
  'chmod 000 "$file"' 'rm -rf "$state/files"'; do
  eval "$damage"
  one "damage: $damage" no
  one 'and after it' yes
done
printf x >> "$file"
without '[ "$(cd "$2" && sum_of .)" = "$(< state/sum)" ]' true
script=release/lax run kept
[ "$(< kept.took)" = yes ] || wrong 'without the comparison of the sums, damage should pass for a kept file'
rm -rf "${state:?}"
one 'its files are gone' no

for folder in "$kept" "${state%/state}"; do
  for mode in 755 770 701; do
    chmod $mode "$folder"
    sum > before
    refused "others have rights: $mode"
    sum | cmp - before || wrong 'it kept something'
    chmod 700 "$folder"
  done
done
mv "$kept" elsewhere
echo text > "$kept"
refused 'a file has the name of its folder'
rm "$kept"
mv elsewhere "$kept"
one 'the folder is back' yes
mv "${state%/state}" elsewhere
ln -s "$PWD/elsewhere" "${state%/state}"
refused 'the folder of this program is a link'
rm "${state%/state}"
mv elsewhere "${state%/state}"

echo '== a text is saved while it is proved'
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

echo '== what else can happen meanwhile'
# shellcheck disable=SC2016 # the wrapper expands it
AFTER='mkdir "$files/run-0"' unchanged 'antt needed a second attempt' yes
AFTER="rm -rf '${state%/state}'" one 'the folder is deleted' yes
one 'and is made again' yes
mkdir "${state%/state}/lock"
unchanged 'another run holds the lock' yes
touch -d '11 hours ago' "${state%/state}/lock"
one 'that run was killed long ago' yes
[ ! -e "${state%/state}/lock" ] || wrong 'the lock is still there'

# Each of these kills the run, with all that it started, just before that command: before the old files go away, between
# that and the new ones in their place, and before the lock goes.
mkdir dies
cat > dies/mv << 'END'
#!/bin/bash
# shellcheck disable=SC2053 # a pattern
[[ ${!#} != $DIES ]] || kill -KILL 0
exec "/bin/${0##*/}" "$@"
END
chmod +x dies/mv
cp dies/mv dies/rmdir
for it in 'new.*.old yes' 'state no' 'lock yes'; do
  status=0
  DIES=${it% *} PATH=$PWD/dies:$PATH timeout -s KILL 600 release/rattle-run --output kept programs/low > said 2>&1 || status=$?
  [ $status = 137 ] || { wrong "it should have been killed, and has status $status"; cat said; }
  one "killed before the step for ${it% *}" "${it#* }"
  rmdir "${state%/state}/lock"
  run kept
done
for it in {1..9}; do
  timeout -s KILL "$(awk -v n="$it" '{ print $1 * n / 10000 }' clean.time)" release/rattle-run --output kept programs/low > said 2>&1 || true
  rm -rf "${state%/state}/lock"
done
run kept
cmp clean kept && cmp clean.rest kept.rest || wrong 'after runs that were killed at some moment'
rm -rf "${state%/state}"/new.* # which the next runs would delete after ten hours

echo '== small disks'
if unshare --user --map-root-user --mount true 2> /dev/null; then
  for size in 16k 1m 100m; do
    rm -f kept kept.*
    # Two runs, and what the folder has then. Only the largest of these disks has room for the files.
    # shellcheck disable=SC2016 # the inner shell expands it
    size=$size script=release/rattle-run unshare --user --map-root-user --mount bash -c "$(declare -f run); takes='$takes' leaves='$leaves'"'
      mount -t tmpfs -o mode=700,size=$size full "$XDG_CACHE_HOME" && run full_first && run kept && du -sk "$XDG_CACHE_HOME"' ||
      wrong "no disk of $size"
    cmp clean full_first || wrong "the first run with a disk of $size makes another program"
    echo "a disk of $size"
    same "$([ $size = 100m ] && echo yes || echo no)"
  done
else
  echo 'this machine allows no file system of our own'
fi

echo '== several at once'
rm -rf "${state:?}"
for it in 1 2 3 4; do run "side$it" & done
wait
for it in 1 2 3 4; do cmp clean "side$it" && cmp clean.rest "side$it.rest" || wrong "run $it of four differs"; done
one 'after them' yes
[ "$(ls "${state%/state}")" = $'made-by-rattle-run\nstate' ] || wrong "something else was left: $(ls "${state%/state}")"

echo '== other runs of the same text'
[ "$(uname -m)" != x86_64 ] || {
  release/rattle-run --disk-cache=off -O3 --output clean3 programs/low
  run kept -O3
  cmp clean3 kept || wrong 'with -O3'
}
one 'with the cache asked for' yes --disk-cache=on
one 'with the choice left to it' yes --disk-cache=auto
for it in --disk-cache --disk-cache= --disk-cache=no; do
  status=0
  release/rattle-run $it programs/low > said 2>&1 || status=$?
  [ $status = 2 ] && grep -q '^usage: ' said || wrong "$it: status $status"
done
# The folder goes by the real path, and an error has to have it as it is written, also with files of another spelling.
for program in ./programs/low "$PWD/programs/low" programs/low; do
  edited "refused as $program" '`one_more` has goals' - $source 'x + 1' 'x + 2'
  grep -qF -- " --> $program/src/main.rt:" kept.said || { wrong "no error has the path $program"; head -c 3000 kept.said; }
  again
  run clean --disk-cache=off
  one "proved as $program" yes
done
unset program
touch -r release/build/rattle as_it_was
printf 2 | dd of=release/build/rattle bs=1 seek=$(($(stat -c %s release/build/rattle) - 2)) conv=notrunc status=none
touch -r as_it_was release/build/rattle
one 'with a compiler of the same size and date' no
echo > release/build/rattle.dylib
one 'with another second file of it, as on macOS' no
rm release/build/rattle.dylib
(failed=0 && ulimit -S -n 1000 && one 'with another limit' no && [ $failed = 0 ]) || wrong 'with another limit'
mkdir other
cp -R programs other
(failed=0 && cd other && ln -s ../release release && cp ../clean* . && one 'the same program in another folder' no && [ $failed = 0 ]) ||
  wrong 'in another folder'
echo '== with --only'
for it in no yes; do
  release/rattle-run --only grow programs/low 2> said || { wrong '--only'; cat said; }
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
done > took
echo '== programs of one file and of two'
cat took
[ "$(< took)" = $'several: 0\nsingle: 1' ] || wrong "a program of one file: $(< took)"
finish
