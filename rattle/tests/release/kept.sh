#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# ../../rattle-run keeps AnTT's files between two runs of one program. With them it has to say and make just what it does
# from nothing, and what isn't as it was left has to end in a proof from nothing.
#
# Each full run has the first part, with one case for each rule that keeps a stale proof out. With the last argument `all`
# there is more: all files that a step asks for, by strace, all edits of edits.sh, other kinds of damage and of rights, a copy
# of the script without a rule, to see that a case finds it, texts and libraries that change while a step reads and are put
# back, runs that are killed or go on at once, small disks, and programs of one file. Each entry of the key has a case there
# that is red without it: the program's path (another folder), --only, the steps' options (another number of threads), the
# limits of the shell, and the files of the compiler and of the release.
#
# The part with small disks is red on a machine that can't make them. `bazel test --test_env=WITHOUT_DISKS=1` leaves it out on any
# machine, and the last line then says how many cases that were.
set -euo pipefail

# The rule gives a folder, and each library's name and folder. What comes after those is the test's own.
folder=$1
shift $((1 + 2 * $(wc -l < "$LOGIC_HASHES")))
case "$# $*" in
  '0 ') all= ;;
  '1 all') all=1 ;;
  *) echo "error: the only argument that this test knows is all, and it got: $*"; exit 1 ;;
esac
if [ "${WITHOUT_DISKS-1}" != 1 ]; then
  echo "error: WITHOUT_DISKS must be 1 or not set at all, and it is '$WITHOUT_DISKS'"
  exit 1
fi

top=$PWD
[[ $RATTLE == /* ]] || RATTLE=$PWD/$RATTLE
export RATTLE
source "$top/tests/prover/edited/edits.sh"
mkdir -p "$folder"/{release/build,compiler,libraries/own/library,programs}
cd "$folder"
cp -L "$top/rattle-run" release
# As in a checkout, these two are links. So are the library's files here, for a case to put another one in the place of each.
ln -s "$PWD/compiler/rattle" release/build/rattle
ln -s "$PWD/libraries/own" release/build/release
ln -s "$top"/bazel/release/library/* libraries/own/library
for it in "$top"/bazel/release/*; do [ "${it##*/}" = library ] || ln -s "$it" libraries/own; done
export XDG_CACHE_HOME=$PWD/cache
kept=$XDG_CACHE_HOME/rattled/kept

# The compiler. After the step that proves the program's functions, it counts AnTT's files in $files that this step made
# anew, and does what a case has happen then, or, as $LATER, before the last step. A case can also $PUT other files there
# before the step, and have them go $BACK after $WAIT seconds, or when the step has ended. It lists its own path and the step's
# words in $WORDS, and what the step asks the system about files in $CALLS, where $ASKS can be a program that asks for more before it becomes the step.
cat > compiler/rattle << 'END'
#!/bin/bash
[ "$1" != verdict ] || eval "${LATER:-}"
[ "$1" = theorem ] || exec "$RATTLE" "$@"
[[ " $* " =~ \ --output\ ([^ ]+)\  ]]
files=${BASH_REMATCH[1]}.cache
touch "${files%.cache}.began"
eval "${PUT:-}"
[ -z "${WAIT:-}" ] || { sleep "$WAIT" && eval "$BACK"; } &
status=0
printf '%s\n' "$0" "$@" > "${WORDS:-/dev/null}"
${CALLS:+strace -f -qq -y -e trace=%file -e signal=none -o "$CALLS"} ${ASKS:+"$ASKS"} "$RATTLE" "$@" || status=$?
wait
[ -n "${WAIT:-}" ] || eval "${BACK:-}"
[ $status = 0 ] || exit $status
find "$files" -name '*.oantt' -newer "${files%.cache}.began" | wc -l > "${MADE:-/dev/null}"
eval "${AFTER:-}"
END
chmod +x compiler/rattle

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
# the run took kept ones. NAME.began is from before it.
takes='takes the proofs of an earlier run that still hold'
leaves='neither takes nor keeps proofs'
run() {
  local status=0 began=$EPOCHREALTIME
  : > "$1.began"
  echo - > "$1.made"
  MADE=$PWD/$1.made "${script:-release/rattle-run}" --output "$1" "${@:2}" "${program:-programs/low}" > "$1.said" 2>&1 || status=$?
  echo $status > "$1.status"
  echo "$(((${EPOCHREALTIME/./} - ${began/./}) / 1000)) ms" > "$1.time"
  [ "$(head -n 1 "$1.said" | grep -c "$takes")" = 1 ] && echo yes > "$1.took" || echo no > "$1.took"
  grep -v -e "$takes" -e "$leaves" "$1.said" > "$1.rest" || true
}

# alike ONE OTHER [refused]: both runs pass, and say and make the same. With `refused` both fail, say the same and make nothing.
alike() {
  local it
  for it in "$1" "$2"; do
    [ -e "$it.status" ] || { echo "$it has not ended"; return 1; } # and Bash 5.2 would end this script at $(< FILE)
    if [ "${3:-}" = refused ]; then
      [ "$(< "$it.status")" != 0 ] && [ ! -e "$it" ] || { echo "$it should be refused, and make no program"; return 1; }
    else
      [ "$(< "$it.status")" = 0 ] && [ "$it" -nt "$it.began" ] || { echo "$it should pass, and make a program"; return 1; }
    fi
  done
  cmp "$1.status" "$2.status" && cmp "$1.rest" "$2.rest" && { [ "${3:-}" = refused ] || cmp "$1" "$2"; }
}

# same TOOK [refused]: the runs `clean` and `kept` are alike, and the second took files or didn't.
same() {
  alike clean kept "${2:-}" || { wrong 'it is otherwise than from nothing'; head -c 3000 kept.said; }
  cat {clean,kept}.{took,time,made} > /dev/null || wrong "a run doesn't say what it took, how long that was, or what it made"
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
  same yes "$([ "$2" = - ] || echo refused)"
  if [ "$2" = - ]; then
    [ "$(< clean.status)" = 0 ] || { wrong refused; head -c 3000 clean.said; }
  elif [ "$(< clean.status)" = 0 ] || ! grep -qF -- "$2" clean.said; then
    wrong "not refused with $2"
    head -c 3000 clean.said
  fi
}

# What is kept, and in which folder, since the same files can be kept anew.
sum() { (cd "$state/.." && stat -c %i state && find . -type f -exec sha256sum {} + | LC_ALL=C sort); }
# one TITLE TOOK [OPTION...]: one more run that passes, of which AFTER may change something.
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
# changed TITLE TOOK [OPTION...]: one more run, during which the compiler or its library changes. It says so, makes no program
# and keeps nothing.
changes='error: the compiler, its library or a folder above them changed during this run. Run it again.'
changed() {
  sum > before
  echo "== $1"
  run kept "${@:3}"
  cat kept.rest
  [ "$(< kept.status)" = 1 ] && [ "$(< kept.rest)" = "$changes" ] && [ ! -e kept ] || wrong 'it should end with that error alone'
  [ "$(< kept.took)" = "$2" ] || wrong "whether it took files: $(< kept.took)"
  sum | cmp - before || wrong 'it kept something'
}
# without [TEXT NEW]...: a copy of the script with some of its rules taken out, to see that a case here depends on them.
without() {
  local text
  text=$(< release/rattle-run)
  while [ $# != 0 ]; do
    [[ $text == *"$1"* ]] || { wrong "rattle-run doesn't have: $1"; return; }
    text=${text/"$1"/"$2"}
    shift 2
  done
  printf '%s\n' "$text" > release/lax
  chmod +x release/lax
}

small_disks() {
  local size it refusal sizes=(16k 1m 100m)
  if [ -n "${WITHOUT_DISKS:-}" ]; then
    left_out=${#sizes[@]}
    return
  elif ! refusal=$(unshare --user --map-root-user --mount true 2>&1); then
    wrong "${#sizes[@]} cases can't run, since they need a file system of their own: $refusal
  Ubuntu: sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0
  Without them: bazel test --test_env=WITHOUT_DISKS=1"
    return
  fi
  for size in "${sizes[@]}"; do
    rm -f full_first full_first.* kept kept.*
    # Without a disk neither run starts, and then these say so. None from the size before may pass for it, and where one is
    # missing, this script would end: Bash 5.2 does that at $(< FILE) even in a condition.
    for it in {full_first,kept}.{said,status,rest,took,time,made}; do echo 'not started' > "$it"; done
    # Two runs, and what the folder has then. Only the largest of these disks has room for the files.
    # shellcheck disable=SC2016 # the inner shell expands it
    size=$size script=release/rattle-run unshare --user --map-root-user --mount bash -c "$(declare -f run); takes='$takes' leaves='$leaves'"'
      mount -t tmpfs -o mode=700,size=$size full "$XDG_CACHE_HOME" && run full_first && run kept && du -sk "$XDG_CACHE_HOME"' ||
      wrong "no disk of $size"
    echo "a disk of $size"
    alike clean full_first || { wrong 'the first run with it is otherwise than without'; head -c 3000 full_first.said; }
    same "$([ $size = 100m ] && echo yes || echo no)"
  done
}

left_out=0
finish() {
  echo "== the end, failed: $failed"
  [ $left_out = 0 ] || echo "$left_out cases left out, those with small disks, since WITHOUT_DISKS is set"
  exit $failed
}

again
run clean --disk-cache=off
[ ! -e "$kept" ] || wrong '--disk-cache=off kept something'
# Model a home whose default access list leaves a directory open to others despite the umask.
mkdir inherited
printf '%s\n' '#!/bin/bash' 'umask 002' 'exec /bin/mkdir "$@"' > inherited/mkdir
chmod +x inherited/mkdir
PATH=$PWD/inherited:$PATH run kept
echo '== the first run'
same no
[ "$(< clean.status)" = 0 ] || { cat clean.said; exit 1; }
state=$(echo "$kept"/*/state)
[ -d "$state" ] || { wrong "not one folder: $state"; exit 1; }

# Whatever the step reads has to be in the key, or a text of the program, which the step and AnTT compare: the edits show that
# for each kind. These stand before the system's own, and note which files and which whole folders rattle-run asks for. It asks
# with `stat -c` only whether a folder above them moved, which covers nothing in there.
mkdir lists
cat > lists/find << 'END'
#!/bin/bash
command=${0##*/} given=()
[ "$command $1" != 'stat -c' ] || exec /usr/bin/stat "$@"
for it in "$@"; do
  [[ $command != find || $it != -[^L]* ]] || break
  [ ! -e "$it" ] || given+=("$it")
done
if [ $command != find ]; then
  [ ${#given[@]} = 0 ] || realpath -- "${given[@]}" >> "$LISTS/files"
elif [[ $1 = -L && " $* " != *' -name '* ]]; then # a search by names covers nothing
  realpath -- "${given[@]}" >> "$LISTS/folders"
fi
exec "/usr/bin/$command" "$@"
END
chmod +x lists/find
cp lists/find lists/stat
cp lists/find lists/sha256sum
# asked CALLS: the paths in strace's lines. One of a form that isn't known here stays whole, and so isn't covered. A question
# about a file that is open names none.
asked() {
  sed -E -e '/"/!d' -e '/^[0-9]+ +(---|<\.\.\. .* resumed>)/d' -e '/AT_EMPTY_PATH/d' \
    -e 's/^[0-9]+ +[a-z0-9_]+\([^"]*"(\/[^"]*)"(.*)/\1\t\2/' \
    -e 's/^[0-9]+ +[a-z0-9_]+\((AT_FDCWD|[0-9]+)<([^>]*)>, "([^"]*)"(.*)/\2\/\3\t\4/' \
    -e 's/^[0-9]+ +[a-z0-9_]+\([^"<]*"([^"]*)"(.*)/\1\t\2/' -e 's/\t.*O_DIRECTORY.*/\/*/' -e 's/\t.*//' "$1"
}
# covered TITLE TOOK: one more run, and leaves in `missing` what the step reads and rattle-run doesn't cover: the files that its
# words name, all of the release, and with strace what it asks for. A file that isn't there and a list of a folder, as FOLDER/*,
# are covered if the nearest folder is, since its time changes with what comes there. A folder around one that is covered may
# be asked for itself, but not for a list. How much memory is left, and such things, only say whether a step gets to its end.
# The step reads its own program as /proc/self/exe, which is the compiler. AnTT calls an interface that it holds in memory
# `/interface N`, and only looks whether that or its `long` lies in its cache. While there is no such folder, nothing is read.
covered() {
  local it at folder folders own
  own=$(realpath .)
  rm -f lists/{files,folders} calls missing
  touch missing
  PATH=$PWD/lists:$PATH LISTS=$PWD/lists WORDS=$PWD/words CALLS=${all:+$PWD/calls} one "$1" "$2"
  {
    sed 's/^[^=]*=//' words | while IFS= read -r it; do [ ! -e "$it" ] || printf '%s\n' "$it"; done
    find -L release/build/release -type f
    [ -z "$all" ] || asked calls | sed "s|^/proc/self/exe\$|$(realpath "$RATTLE")|"
  } | xargs -d '\n' realpath -m -- | LC_ALL=C sort -u > paths
  declare -A files=() around=([/]=1)
  while IFS= read -r it; do
    files[$it]=1
    at=${it%/*}
    while [[ -n $at && -z ${around[$at]:-} ]]; do around[$at]=1 at=${at%/*}; done
  done < <(cat lists/files lists/folders)
  files[$(realpath "$RATTLE")]=1 # compiler/rattle stands for it
  mapfile -t folders < <(sort -u lists/folders)
  while IFS= read -r it; do
    [[ -z ${files[$it]:-} && $it != "$own"/.rattle-run.* && $it != /proc/* && $it != /sys/* ]] || continue
    if [ ! -f "$it" ]; then
      [[ -e $it || ! $it =~ ^/interface\ [0-9]+(/long)?$ ]] || continue
      [[ ! -d $it || -z ${around[$it]:-} ]] || continue
      at=$it
      while [ ! -d "$at/" ]; do at=${at%/*}; done # at the top it is empty
      [ -z "${files[${at:-/}]:-}" ] || continue
      for folder in "${folders[@]}"; do [[ $at/ != "$folder"/* ]] || continue 2; done
    fi
    printf '%s\n' "$it"
  done < paths > missing
  echo "of $(wc -l < paths) paths, $(wc -l < missing) are not covered${all:+, from $(wc -l < calls) calls}"
}
covered 'nothing edited, and what the step reads' yes
[ "$(< kept.made)" = 0 ] || wrong 'AnTT should have taken all of its files'
[ ! -s missing ] || { wrong 'the step reads what the key lacks'; head -n 40 missing; }
! grep -F release/build/ words || wrong 'the step goes by a link, which can point elsewhere before the next one reads it'
if [ -n "$all" ]; then
  rm -rf "${state:?}"
  covered 'what the step reads from nothing' no
  [ ! -s missing ] || { wrong 'the step reads what the key lacks'; head -n 40 missing; }
  for it in library/core.contracts library/std.contracts.below logic.checked/libraries; do
    grep -qF "\"$(realpath libraries/own)/$it\"" calls || wrong "strace should have seen the step read $it"
  done
  mkdir none # As in rattle-run, one of them has to be a folder, or its look at those above them ends in an error.
  without '"$rattle" "$release")' '"$rattle" "$PWD/none" "$release/logic.hashes" "$release/library"/*.{rti,rtc,contracts})'
  echo planted > planted
  printf '#!/bin/bash\ncat "%s" "/interface 0/x" "/interface x" /interfaces > /dev/null 2>&1\nexec "$@"\n' "$PWD/planted" > asks
  chmod +x asks
  ASKS=$PWD/asks script=release/lax covered 'with a key that lacks some, and a step that asks for more' no
  for it in "$(realpath libraries/own/library/std.contracts.below)" "$(realpath libraries/own/logic.checked/libraries)" \
    "$(realpath planted)" '/interface 0/x' '/interface x' /interfaces; do
    grep -qxF -- "$it" missing || wrong "it should have missed $it"
  done
  ! grep -xE '/interface [0-9]+(/long)?' missing || wrong 'these are only names'
  rm -rf "${kept:?}"
  run kept
  state=$(echo "$kept"/*/state)
fi

each_edit
edited 'a false contract' '`unused` has goals' - $source 'pub fn unused() -> u8 {' 'pub fn unused() -> u8 ensures { result ≡ 4 } {'
[ -n "$all" ] || [ "$seen" = 5 ] || wrong "$seen edits were tried, and not those of \$some"

# In the dialect a panic says its line. A proof that holds wherever its function lies is found again after an edit above it.
cat > programs/moved.rt << 'END'
#![dialect(Rust)]

fn low(x: u8) -> u8 {
    x + 1
}

fn high(x: u8) -> u8 {
    low(x) + 2
}

fn main() {
    assert!(high(1) == 4);
}
END
# moved TITLE COUNT: a line more at the top, and then AnTT takes the proofs of so many of the three functions. They are those
# with a proof in a file that this step didn't make.
moved() {
  local count=0 it
  echo "== $1"
  sed -i '1a // One more line.' programs/moved.rt
  AFTER='find "$files" -name "*-crate-needs*.oantt" ! -newer "${files%.cache}.began" -exec cat {} + > '"$PWD/taken" \
    program=programs/moved.rt run kept
  [ "$(< kept.status) $(< kept.took)" = '0 yes' ] || { wrong 'it should pass, with kept files'; head -c 3000 kept.said; }
  for it in low high main; do ! grep -qa "\b$it-" taken || count=$((count + 1)); done
  [ "$count" = "$2" ] || wrong "it took the proofs of $count functions, not of $2"
  echo "$(< kept.time), took the proofs of $count functions"
}
program=programs/moved.rt run kept
moved 'all lines have moved' 3
without 'prove ${keeps:+--keeps-proofs}' prove
program=programs/moved.rt script=release/lax run kept
script=release/lax moved 'the same, with proofs about their own lines' 0

# What is below goes by the program as it was, and by its last files.
again
run clean --disk-cache=off
one 'the program as it was' yes
# Read the whole list. With pipefail an early exit can give the writer a broken pipe.
file=$(find "$state/files" -name '*.oantt' | LC_ALL=C sort | sed -n '1p')
printf x | dd of="$file" bs=1 seek=100 conv=notrunc status=none
one 'a file has another byte' no
one 'and after it' yes
chmod 750 "${state%/state}"
sum > before
refused 'others have a right'
sum | cmp - before || wrong 'it kept something'
[ "$(stat -c %a "${state%/state}")" = 750 ] || wrong 'it changed the rights on an old folder'
chmod 700 "${state%/state}"
AFTER='mkdir "programs/low/proofs/New" && echo > programs/low/proofs/New/One.antt' unchanged 'a text is added meanwhile' yes
again
mkdir full
cat > full/cp << 'END'
#!/bin/bash
/bin/cp "$@" && find "${!#}" -name '*.oantt' -exec truncate -s 100 {} \; -quit
echo "cp: No space left on device" >&2
exit 1
END
chmod +x full/cp
PATH=$PWD/full:$PATH unchanged 'a full disk: no file can be copied' no

# A tool that fails has given no answer, and its silence must not pass for one. These fail where $FAILS has their folder and words,
# and where $STOPS has them, after they've said all. With $ONCE they do so only when that file is there.
mkdir fails
cat > fails/find << 'END'
#!/bin/bash
# shellcheck disable=SC2053 # patterns
is() { [[ "$PWD: $call" == $1 && ( -z ${ONCE:-} || -e $ONCE ) ]]; }
call="${0##*/} $*"
! is "${FAILS:-}" || exit 2
PATH=${PATH#*:}
"${0##*/}" "$@" || exit
! is "${STOPS:-}" || exit 2
END
chmod +x fails/find
for it in grep id realpath rm sha256sum; do cp fails/find fails/$it; done
# shellcheck disable=SC2016 # the wrapper expands it
AFTER='mkdir "$files/run-0"' FAILS='*: find * -name run-*' PATH=$PWD/fails:$PATH \
  unchanged 'antt needed a second attempt, and nothing can tell' yes
: > "$state/sum"
FAILS='*/.rattle-run.*/*: sha256sum*' PATH=$PWD/fails:$PATH one 'the sum is gone, and none can be made' no
echo damaged | tee "$state"/files/*.oantt > /dev/null
# shellcheck disable=SC2016 # the wrapper expands it
PUT='find "$files" -type f > seen 2> /dev/null || true' FAILS='*: rm -rf -- /*' PATH=$PWD/fails:$PATH \
  one 'the files are damaged, and nothing can remove the copies' no
[ ! -s seen ] || { wrong 'the step could read them'; cat seen; }
echo '== nothing can tell whether a program of one file names others'
printf 'pub fn one() -> u8 { 1 }\n' > programs/parts.rt
printf 'mod parts;\nfn main() -> u8 { parts::one() }\n' > programs/several.rt
for _ in 1 2; do FAILS='*: grep -qwE *' PATH=$PWD/fails:$PATH program=programs/several.rt run kept; done
[ "$(< kept.status) $(< kept.took)" = '0 no' ] || { wrong 'it should pass, and keep nothing'; cat kept.said; }
echo '== nothing can tell where the program lies'
rm -f words
FAILS='*: realpath -- programs/low' PATH=$PWD/fails:$PATH WORDS=$PWD/words run kept
[ -s kept.status ] && [ "$(< kept.status)" != 0 ] && [ ! -e words ] || wrong 'it went on without the name of the program'
echo '== a folder of its texts is closed'
mkdir programs/low/proofs/Closed
echo 'this is no proof' > programs/low/proofs/Closed/One.antt
chmod 000 programs/low/proofs/Closed
run kept
[ -s kept.status ] && [ "$(< kept.status)" != 0 ] && [ ! -e kept ] || { wrong 'it was proved without one of its texts'; cat kept.said; }
chmod 700 programs/low/proofs/Closed
again
# The next ones have a text that can't be read or is no proof. So each is refused, unless the runner goes on without it.
mkdir -p away/shut/lemmas
echo 'this is no proof' | tee away/One.antt > away/shut/lemmas/One.antt
# linked TITLE LINK TO [WORDS]
linked() {
  echo "== $1"
  ln -s "$PWD/$3" "programs/low/$2"
  rm -f kept
  run kept
  [ -s kept.status ] && [ "$(< kept.status)" != 0 ] && [ ! -e kept ] && grep -q "${4:-}" kept.said ||
    { wrong 'it was proved without what the link leads to'; cat kept.said; }
  again
}
chmod 000 away/shut
linked 'a folder of its texts is a link into a closed one' lemmas away/shut/lemmas "programs/low/lemmas is a link, and what it leads to isn't"
chmod 700 away/shut
linked 'the same, but nothing is there' lemmas away/none "programs/low/lemmas is a link, and what it leads to isn't"
for it in Nowhere ForTests.antt; do
  linked "a link in there leads nowhere: $it" proofs/$it away/none "programs/low/proofs/$it is a link, and what it leads to isn't"
done
linked 'a link in there leads to a folder with a text' proofs/Away away
echo '== a tool says all, and fails then'
run kept
AFTER='touch now' ONCE=$PWD/now STOPS='*: find -L * ( -type f -o -type d ) -print0' PATH=$PWD/fails:$PATH changed 'at its last look at the release' yes
rm now
STOPS='*: find .. . -prune*' PATH=$PWD/fails:$PATH refused 'at its look whose folder it is'
STOPS='*: id -u' PATH=$PWD/fails:$PATH refused 'at its look who asks'
echo '== at its last look at the texts, since a closed folder has come'
sum > before
AFTER='mkdir programs/low/proofs/New && echo > programs/low/proofs/New/One.antt && chmod 000 programs/low/proofs/New' run kept
[ "$(< kept.status) $(< kept.took)" = '0 yes' ] || { wrong 'it should pass, as the step never saw that folder'; cat kept.said; }
sum | cmp - before || wrong 'it kept something'
chmod 700 programs/low/proofs/New
again
echo '== the shell looks for folders elsewhere too'
mkdir there
for it in 1 2; do CDPATH=. run there/kept; done
[ "$(< there/kept.status) $(< there/kept.took)" = '0 yes' ] || { wrong 'it should find its own folder'; cat there/kept.said; }
rm -r there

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
sum > after
cmp -s after before && wrong 'it kept nothing'

echo '== with -O3, which the step for the theorem never gets'
[ "$(uname -m)" != x86_64 ] || {
  run clean3 --disk-cache=off -O3
  WORDS=$PWD/words run kept -O3
  alike clean3 kept || wrong 'with -O3 it is otherwise than from nothing'
  [ "$(< clean3.took) $(< kept.took) $(< kept.made)" = 'no yes 0' ] || wrong 'with -O3 it should take the files of a run without'
  ! grep -qe '^-O' words || wrong 'the step for the theorem got an option for the optimizer'
}
AFTER='touch libraries/own/library/new' changed 'the release has another file meanwhile' yes
rm libraries/own/library/new
run kept
state=$(ls -td "$kept"/*/state | sed -n '1p')
[ -z "$(find libraries -type f)" ] || wrong 'each file of this release should be a link to elsewhere'
AFTER='mv libraries aside && mv aside libraries' changed 'a folder above the release moves away and comes back' yes
if [ -n "$all" ]; then
  # The first form of `above` began with the release's files, and here none of their own places is below that folder.
  without '# enter FOLDER: goes there' 'above() {
  find -L "$@" -type f -print0 | xargs -0 realpath | awk '\''{ while (sub("/[^/]*$", "") && $0 != "" && !seen[$0]++) print }'\'' |
    LC_ALL=C sort | tr "\n" "\0" | xargs -0 "${times[@]}"
}
# enter FOLDER: goes there'
  AFTER='mv libraries aside && mv aside libraries' script=release/lax run kept
  [ "$(< kept.status) $(< kept.took)" = '0 yes' ] || { wrong 'with that form it should not see the folder move'; cat kept.said; }
fi
AFTER='touch libraries/new' one 'a folder above the release has another file' yes
rm libraries/new
echo '== a release below a folder whose name has a line break'
broken=$PWD/$'a\nb/own'
mkdir "${broken%/own}"
cp -R libraries/own "$broken"
ln -sfn "$broken" release/build/release
[ -f kept ] || wrong 'there should still be a program from the previous build'
run kept --disk-cache=off
[ "$(< kept.status) $(< kept.rest)" = "1 error: rattle-run can't prove with a release below a folder whose name has a line break: \
$broken" ] || { wrong 'it should say so'; cat kept.said; }
[ ! -e kept ] || wrong 'the old program stayed after the release check failed'
ln -sfn "$PWD/libraries/own" release/build/release
other_file() { cp -L --remove-destination "$(realpath "$1")" "$1"; }
other_file libraries/own/library/core.contracts
one "with another file of the library" no
echo '# another one' >> compiler/rattle
one 'with another compiler' no
[ -n "$all" ] || finish

for it in library/core.rti library/std.rtc library/alloc.contracts.below logic.hashes; do
  other_file "libraries/own/$it"
  one "with another $it" no
done
cp -RL libraries/own/logic.checked other_logic
chmod -R u+w other_logic
rm libraries/own/logic.checked
mv other_logic libraries/own/logic.checked
one 'with another folder of the checked logic' no
state=$(ls -td "$kept"/*/state | sed -n '1p')
file=$(find "$state/files" -name '*.oantt' | LC_ALL=C sort | sed -n '1p')
unchanged 'it is told to take nothing' no --disk-cache=off

for damage in 'printf x >> "$file"' ': > "$file"' 'rm "$file"' 'cp "$file" "$file.more"' 'rm "$state/sum"' \
  'chmod 000 "$file"' 'rm -rf "$state/files"' 'mkdir "$state/files/run-9"' 'mkfifo "$file.more"' \
  'mv "$file" moved.oantt && ln -s "$PWD/moved.oantt" "$file"'; do
  eval "$damage"
  one "damage: $damage" no
  one 'and after it' yes
done
printf x >> "$file"
without '[ "$sum" = "$(< state/sum)" ]' true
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
[ -s kept.status ] && [ "$(< kept.status)" != 0 ] && grep -q 'is out of date' kept.said || { wrong 'the compiler should refuse it'; cat kept.said; }
sum | cmp - before || wrong 'it kept something'
again
without '[ "$now" = "$before" ]' true
AFTER='sed -i "s/x + 3/3 + x/" programs/low/src/main.rt' script=release/lax run kept
sum > after
cmp -s after before && wrong 'without the comparison of the texts, it should have kept these files'
again
one 'the text is back' yes

# passes TITLE: the program as it lies there is proved from nothing. Without that, the cases that follow would show nothing.
passes() {
  rm -f clean
  run clean --disk-cache=off
  [ "$(< clean.status)" = 0 ] || { cat clean.said; echo "error: $1 has to pass before its cases begin"; exit 1; }
}
# back_again TITLE WORDS PUT BACK: the program is refused with these words. While the step reads, other files are there, with
# which it passes. They are gone before rattle-run compares its sums, so it keeps AnTT's files of the others. With those files
# it has to refuse the program all the same.
back_again() {
  local kept_some
  rm -f clean kept
  run clean --disk-cache=off
  [ -s clean.status ] && [ "$(< clean.status)" != 0 ] && grep -qF -- "$2" clean.said || { wrong "not refused with $2"; head -c 3000 clean.said; }
  for wait in '' 0.05 0.3 1; do
    rm -rf "${state:?}"
    PUT=$3 BACK=$4 WAIT=$wait run swapped
    kept_some=no
    [ ! -d "$state" ] || kept_some=yes
    [ -n "$wait" ] || [ $kept_some = yes ] || { wrong 'with the other files it should have passed'; head -c 3000 swapped.said; }
    echo "== $1 is another one ${wait:+for the first $wait s }while the step reads"
    run kept
    same $kept_some refused
  done
}
again
sed -i 's/^pub mod Extra$/&\npub mod Lemmas/' programs/low/specs/Lib.antt
printf 'pub mod Own\n' > programs/low/specs/Lemmas.antt
mkdir programs/low/lemmas
printf 'from Prim.Native.Nat use ◌+◌\nfrom std.Path use refl, ◌≡◌\n\npub three : 1 + 2 ≡ 3\nthree = refl\n' > programs/low/lemmas/Own.antt
cp -R programs/low right
passes 'the example whose texts are swapped'
swaps=('mv programs/low aside && mv right programs/low' 'mv programs/low right && mv aside programs/low')
wrongly() {
  edits=("${@:3}")
  rm -rf programs/low
  cp -R right programs/low
  (cd programs && apply)
  back_again "$1" "$2" "${swaps[@]}"
}
wrongly 'the source' '`one_more` has goals' $source 'x + 1' 'x + 2'
wrongly 'a text of specs/' '`one_more` has goals' $specs 'grown n = n + 1' 'grown n = n + 2' $specs 'grown n ≡ n + 1' 'grown n ≡ n + 2'
wrongly 'a text of proofs/' 'proofs/Lib.antt' $proofs 'weaker less = omega' 'weaker less = less'
wrongly 'a text of lemmas/' 'lemmas/Own.antt' low/lemmas/Own.antt '1 + 2 ≡ 3' '1 + 2 ≡ 4'

# Another library, with a contract that says something else. While the step reads, a link of the checkout points to it, as a
# build can have it.
own=libraries/own
cp -RL "$top/library/std" edited_std
chmod -R u+w edited_std
# shellcheck disable=SC2034 # apply reads it
edits=(edited_std/src/net/ipv4.rt $'to_bits(self) -> u32\n        ensures { result ≡ self }' $'to_bits(self) -> u32\n        ensures { result ≡ self + 1 }')
apply
read -ra crates < $own/crates
words=() contracts=(--max-type-depth 9 --logic-hashes "$own/logic.hashes" --checked-logic "$own/logic.checked")
for it in "${crates[@]}"; do
  [ "$it" != std ] || continue
  words+=(--interface "$own/library/$it.rti" --codegen-interface "$own/library/$it.rtc")
  contracts+=(--contracts "$own/library/$it.contracts")
done
while read -r it _; do contracts+=(--logic "$it=$own/logic/$it"); done < $own/logic.hashes
while read -r it; do contracts+=(--antt "$it=edited_std/specs/$it"); done < <(cd edited_std/specs && find ./* -name '*.antt' | sed 's,^\./,,' | LC_ALL=C sort)
while read -r it; do contracts+=(--antt "../$it=edited_std/$it"); done < <(cd edited_std && find proofs/Impls* -name '*.antt' | LC_ALL=C sort)
mkdir own_std other_std
"$RATTLE" interface --crate-name std --library-crates std --threads 1 --proved "${words[@]}" --output other_std/std.rti \
  --codegen-output other_std/std.rtc edited_std/src/lib.rt
"$RATTLE" contracts --crate-name std --library-crates "$(IFS=,; echo "${crates[*]}")" --threads "$(nproc)" "${words[@]}" "${contracts[@]}" \
  --output other_std/std.contracts edited_std/src/lib.rt
mv $own/library/std.{rti,rtc,contracts,contracts.below} own_std
ln -s "$PWD"/own_std/* $own/library
cp -R $own libraries/other
again
passes 'the program with the library as links'
to_other="ln -sfn '$PWD'/other_std/std.{rti,rtc,contracts,contracts.below}" to_own="ln -sfn '$PWD'/own_std/*"
eval "$to_other libraries/other/library"

echo '== the compiler or its library changes during a run that took files'
runs_on=('tools_same() {' $'tools_same() {\n    return 0')
warm() {
  run kept
  state=$(ls -td "$kept"/*/state | sed -n '1p')
}
warm
echo '== the release has another file before the last step'
LATER='touch libraries/own/library/new' run kept
# Only here the compiler has already generated the program before the runner notices the change.
last=$changes
case $(uname -m) in
  aarch64|arm64) last="note: the baseline generator compiled this program, and no optimization ran
$changes" ;;
esac
[ "$(< kept.took) $(< kept.status) $(< kept.rest)" = "yes 1 $last" ] && [ ! -e kept ] ||
  { wrong 'it should report the last change after taking proofs'; cat kept.said; }
rm libraries/own/library/new
warm
PUT="$to_other $own/library" changed 'the library is another one from then on' yes
rm -f clean kept
run clean --disk-cache=off
echo '== the next run, with that library' # with which the functions are proved, and the program is refused after that
run kept
same no refused
for it in clean kept; do
  [[ "$(< $it.status) $(< $it.made)" =~ ^1\ [1-9] ]] || { wrong "$it should be refused, and after its proofs"; head -c 3000 $it.said; }
done
eval "$to_own $own/library"
warm
PUT="$to_other $own/library" BACK="$to_own $own/library" changed 'the library is another one while the step reads' yes
warm
without "${runs_on[@]}"
sum > before
PUT="$to_other $own/library" BACK="$to_own $own/library" script=release/lax run kept
# The compiler's last step refuses this theorem by itself, since it read another library. But by then its files are kept.
[ "$(< kept.status) $(< kept.took)" = '1 yes' ] && grep -q 'low.theorem is out of date, since .*/library/std' kept.said && [ ! -e kept ] ||
  { wrong 'without that rule the last step should refuse the theorem'; cat kept.said; }
sum > after
cmp -s after before && wrong 'without that rule it should have kept these files'
again
printf '\npub fn eight() -> u32 ensures { result ≡ 8 } {\n    std::net::Ipv4Addr::from_bits(7).to_bits()\n}\n' >> programs/$source
rm -f clean kept
run clean --disk-cache=off
grep -qF '`eight` has goals' clean.said || { wrong 'not refused with the own library'; head -c 3000 clean.said; }
to_other+=" $own/library" to_own+=" $own/library"
move_there="ln -sfn '$PWD/libraries/other' release/build/release" move_back="ln -sfn '$PWD/$own' release/build/release"
# during TITLE PUT BACK: the program is refused with its own library, and passes with the other one.
during() {
  echo "== $1"
  rm -rf "${kept:?}" swapped
  PUT=$2 BACK=$3 run swapped
}
keeps_nothing() { ! ls -d "$kept"/*/state 2> /dev/null || wrong 'it kept the files of the other library'; }
for back in true "$move_back"; do
  during "the link to the release moves meanwhile, then: $back" "$move_there" "$back"
  alike clean swapped refused || wrong 'it went by the library to which the link moved'
  keeps_nothing
  eval "$move_back"
done
without 'release=$(realpath -- "$build/release")' 'release=$build/release' "${runs_on[@]}"
script=release/lax during 'the same without its real path, and the link stays' "$move_there" true
cmp -s clean.rest swapped.rest && wrong 'it should have gone by the library to which the link moved'
eval "$move_back"
script=release/lax during 'the same without its real path, and the link comes back' "$move_there" "$move_back"
ls -d "$kept"/*/state || wrong 'it should have kept the files of the other library'
echo '== and AnTT tells these files from those of the own library'
script=release/lax run kept
same yes refused
# Each of these brings in the library with which the program passes, and puts the own one back. Without the rule, the first run
# keeps the files of the other library under the key of the own one, and the next run takes them.
mkdir others
cp -R libraries/other others/own
for it in links folders targets; do
  rule=('&& now=$(above "${tools[@]}")' '&& now=$above_before') took=yes
  case $it in
    links) put=$to_other back=$to_own rule=("${runs_on[@]}") took=no ;; # new links have another key
    folders) put='mv libraries aside && mv others libraries' back='mv libraries others && mv aside libraries' ;;
    targets) put='mv own_std aside && cp -R other_std own_std' back='mv own_std gone.$RANDOM && mv aside own_std' ;;
  esac
  during "the library is another one, and comes back: $it" "$put" "$back"
  [ "$(< swapped.rest)" = "$changes" ] || { wrong 'it should end with that error'; head -c 3000 swapped.said; }
  keeps_nothing
  without "${rule[@]}"
  script=release/lax during 'the same without that rule' "$put" "$back"
  ls -d "$kept"/*/state || wrong 'without that rule it should have kept the files of the other library'
  echo '== and after it, AnTT tells these files from those of the own library'
  run kept
  same $took refused
done
again
run clean --disk-cache=off
run kept
state=$(ls -td "$kept"/*/state | sed -n '1p')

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
alike clean kept || wrong 'after runs that were killed at some moment'
rm -rf "${state%/state}"/new.* # which the next runs would delete after ten hours

echo '== small disks'
small_disks

echo '== several at once'
rm -rf "${state:?}"
for it in 1 2 3 4; do run "side$it" & done
wait
for it in 1 2 3 4; do alike clean "side$it" || wrong "run $it of four differs"; done
one 'after them' yes
[ "$(ls "${state%/state}")" = $'made-by-rattle-run\nstate' ] || wrong "something else was left: $(ls "${state%/state}")"
# Two programs of one name, in two folders. Each has a key of its own, so that neither takes or replaces the other's files.
mkdir -p pair/{1,2}
cp -R programs/low pair/1
cp -R programs/low pair/2
sed -i 's/x + 1/1 + x/' pair/2/low/src/main.rt
two() {
  local took made
  rm -f pair[12] pair[12].* # or one that is interrupted would pass with what it left the last time
  for it in 1 2; do program=pair/$it/low run "pair$it" & done
  wait
  for it in 1 2; do
    alike "clean$it" "pair$it" || wrong "run $it of two differs"
    made=''
    took=$(cat "pair$it.took") && made=$(cat "pair$it.made") || wrong "run $it of two doesn't say what it took and made"
    echo "took files: $took, made: $made"
  done > two
  cat two
}
for it in 1 2; do program=pair/$it/low run "clean$it" --disk-cache=off; done
rm -rf "${kept:?}"
two
[ "$(find "$kept" -mindepth 2 -maxdepth 2 -name state | wc -l)" = 2 ] || wrong 'two programs should have two keys'
two
[ "$(uniq two)" = 'took files: yes, made: 0' ] || wrong 'each should take all of its own files'
without '"$program_path" "${only' '"${only'
rm -rf "${kept:?}"
script=release/lax two
[ "$(find "$kept" -mindepth 2 -maxdepth 2 -name state | wc -l)" = 1 ] || wrong 'without the path of the program both should have one key'
rm -rf "${kept:?}"
run kept
state=$(echo "$kept"/*/state)

echo '== other runs of the same text'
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
touch -r compiler/rattle as_it_was
printf 2 | dd of=compiler/rattle bs=1 seek=$(($(stat -c %s compiler/rattle) - 2)) conv=notrunc status=none
touch -r as_it_was compiler/rattle
one 'with a compiler of the same size and date' no
echo > compiler/rattle.dylib
one 'with another second file of it, as on macOS' no
rm compiler/rattle.dylib
(failed=0 && ulimit -S -n 1000 && one 'with another limit' no && [ $failed = 0 ]) || wrong 'with another limit'
mkdir count
printf '#!/bin/bash\necho "$COUNT"\n' > count/nproc
chmod +x count/nproc
rm -rf "${kept:?}"
for it in '1 no' '2 no' '2 yes' '1 yes'; do COUNT=${it% *} PATH=$PWD/count:$PATH one "with a number of threads: ${it% *}" "${it#* }"; done
mkdir other
cp -R programs other
run kept
(failed=0 && cd other && ln -s ../release release && cp -p ../clean* . && one 'the same program in another folder' no && [ $failed = 0 ]) ||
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
cp parts.rt type.rt
printf 'mod r#type;\nfn main() -> u8 { r#type::one() }\n' > raw.rt
echo text > text
printf 'const TEXT: &str = include_str!("text");\nfn main() -> u8 { 1 }\n' > reads.rt
printf 'fn main() -> u8 { 1 }\n' > single.rt
for script in release/rattle-run release/lax; do
  without "grep -qwE 'mod|include_str|include_bytes'" "grep -Eq '(^|[^[:alnum:]_])mod[[:space:]]+[[:alnum:]_]+[[:space:]]*;'"
  for it in several raw reads single; do
    rm -rf "${kept:?}"
    for _ in 1 2; do $script --output "$it" $it.rt 2> said || { wrong "$it"; cat said; }; done
    echo "$it: $(grep -c "$takes" said || true)"
  done
done > took
echo '== programs of one file and of more, and without the rule for these'
cat took
[ "$(paste -sd' ' took)" = 'several: 0 raw: 0 reads: 0 single: 1 several: 0 raw: 1 reads: 1 single: 1' ] || wrong 'programs of one file'
finish
