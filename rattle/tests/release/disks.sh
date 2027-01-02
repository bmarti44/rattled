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
  local size refusal sizes=(16k 1m 100m)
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
[ "$(< clean.status)" = 0 ] || { cat clean.said; exit 1; }
mkdir -p "$XDG_CACHE_HOME" # which the cases before the disks make otherwise
mv release/rattle-run release/real
cat > release/rattle-run << 'END'
#!/bin/bash
[ "${FAULT:-}" != "$2 $size before" ] || exit 7
"${0%/*}/real" "$@" || exit
[ "${FAULT:-}" != "$2 $size after" ] || exit 7
END
chmod +x release/rattle-run

[ -n "$all" ] || finish

echo '== small disks'
small_disks

finish
