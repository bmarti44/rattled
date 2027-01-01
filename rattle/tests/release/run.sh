#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Checks ../../rattle-run in a folder that has only what a release has, so neither Bazel nor a network helps it.
set -euo pipefail

top=$PWD
[[ $RATTLE == /* ]] || RATTLE=$PWD/$RATTLE
mkdir -p "$1/release/build" "$1/programs"
cd "$1"
cp -L "$top/rattle-run" release
ln -s "$RATTLE" release/build/rattle
ln -s "$top/bazel/release" release/build/release
cp -RL "$top/tests/programs/cat" programs/cat
export PATH=$PWD/release:$PATH
export XDG_CACHE_HOME=none # which isn't a whole path, so it keeps no proofs. kept.sh tests those.

# A watch that should be refused must not leave the test waiting. The native Mac job has no GNU timeout.
if ! command -v timeout > /dev/null; then
  mkdir limits
  cat > limits/timeout <<'END'
#!/usr/bin/env python3
import os, signal, subprocess, sys

with subprocess.Popen(sys.argv[2:], start_new_session=True) as child:
    try:
        status = child.wait(timeout=int(sys.argv[1]))
        sys.exit(status if status >= 0 else 128 - status)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        sys.exit(124)
END
  chmod +x limits/timeout
  export PATH=$PWD/limits:$PATH
fi

# Each check says what went wrong, and the others still run.
failed=
fails() {
  echo "$*"
  cat out err
  failed=1
}

# runs STATUS OUT ERR COMMAND...: it ends with this status, and prints just these texts.
runs() {
  local status=0
  "${@:4}" > out 2> err || status=$?
  if [ "$status" != "$1" ] || [ "$(cat out)" != "$2" ] || [ "$(cat err)" != "$3" ]; then
    fails "$*: status $status"
  fi
}

# refuses WORDS COMMAND...: it gives no program, and says why.
refuses() {
  if "${@:2}" > out 2> err; then
    fails "$*: it should have failed"
  elif [ -s out ] || ! grep -qF -- "$1" err; then
    fails "$*: it failed with other words"
  fi
}

# proved NAME: what it says of a program that it proved. On ARM64, macOS too, the compiler notes one thing first.
all="note: this target has no optimizing generator yet, so \`-O3\` optimizes only the intermediate code"
proved() {
  if [ "$(uname -m)" != x86_64 ]; then
    echo "note: the baseline generator compiled this program, and no optimization ran"
  fi
  echo "rattle-run: proved that each function of $1 is safe and keeps its contract, in a development build. Only verdict.sh gives a verdict that counts."
}

cat > hello.rt << 'END'
#[unconfined]
fn main() {
    println!("hello");
}
END
runs 0 hello "$(proved hello)" rattle-run hello.rt
note="note: this build checks no proof, so no theorem covers it"
runs 0 hello "$note" rattle-run --unproved hello.rt
long=$(printf '%0255d' 0)
mkdir ".rattle-run.claim.$$.ABC123"
echo 'rattle-run --output' > ".rattle-run.claim.$$.ABC123/$long"
refuses "is a build that writes" rattle-run --unproved --output "$long" hello.rt
mv ".rattle-run.claim.$$.ABC123" .rattle-run.claim.2147483647.ABC123
rattle-run --unproved --output "$long" hello.rt > out 2> err || fails "it refused the long name after the build ended"
[ ! -e .rattle-run.claim.2147483647.ABC123 ] || fails "it left a stale claim for the long name"
runs 0 hello "" "./$long"
refuses "--watch needs room for" timeout 60 rattle-run --unproved --watch --output "${long:0:246}" hello.rt
refuses "--watch needs room for" timeout 60 rattle-run --unproved --watch --output "$long" hello.rt
runs 0 hello "" "./$long"
short=${long:0:245}
echo old > "$short"
for i in {0..9}; do echo busy > "$short.$i.partial"; done
refuses "--watch needs room for $short.10.partial" timeout 60 rattle-run --unproved --watch --output "$short" hello.rt
[[ $(cat "$short") == old ]] || fails "it removed the old program before checking the first free name"
for i in {0..9}; do
  [[ $(cat "$short.$i.partial") == busy ]] || fails "it changed a file it doesn't own"
  rm "$short.$i.partial"
done
rm "$short"
rm "$long"

# It gives the program that Bazel's rules give, with specs/ and proofs/.
rattle-run --output copy programs/cat
cmp copy "$top/tests/programs/cat/cat" || failed=1
runs 0 "two words" "$(proved cat)" rattle-run programs/cat <<< "two words"
runs 0 "" "$(proved cat)" rattle-run programs/cat <&-

cat > double.rt << 'END'
fn main() -> u8 {
    let mut n: u8 = 1;
    for _ in 0..9 {
        n += n;
    }
    n
}
END
refuses "goal overflow_add-n, line 4" rattle-run double.rt
refuses "goal overflow_add-n, line 4" rattle-run --output double double.rt
if [ -e double ]; then fails "double: it was written without a proof"; fi
cp copy double
refuses "goal overflow_add-n, line 4" rattle-run --output double double.rt
if [ -e double ]; then fails "double: the program before is still there after an error"; fi
runs 132 "" "$note
panicked at double.rt:4:9:
attempt to add with overflow" rattle-run --unproved double.rt

# One missing theorem leaves the crate's own proof intact, but no program may be written.
mkdir -p lacks/build/release/library
cp release/rattle-run lacks
ln -s "$RATTLE" lacks/build/rattle
for it in "$top"/bazel/release/{*,library/*}; do
  case $it in */library | */std.theorem) ;; *) ln -s "$it" "lacks/build/release/${it#"$top/bazel/release/"}" ;; esac
done
refuses "each function of hello is safe and keeps its contract, if the library does" lacks/rattle-run --output missing hello.rt
if [ -e missing ] || ! grep -qF '/library/std.theorem' err; then fails "missing: it should name the missing proof and stop"; fi
rm lacks/build/release/library/*.theorem
refuses "each function of hello is safe and keeps its contract, if the library does" lacks/rattle-run hello.rt
refuses "goal overflow_add-n, line 4" lacks/rattle-run double.rt
runs 0 hello "$note" lacks/rattle-run --unproved hello.rt

# A folder with the file `crates` has several, without a proof. A cache on the disk changes nothing but the time.
mkdir -p several/{low,src}
echo 'pub fn one() -> u8 { 1 }' > several/low/lib.rt
echo 'pub fn two() -> u8 { low::one() + 1 }' > several/middle.rt
echo 'fn main() -> u8 { middle::two() + low::one() }' > several/src/main.rt
printf '# Those below first.\nlow=low/lib.rt\n\nmiddle=middle.rt,low\nas_named=src/main.rt,low,middle' > several/crates
runs 3 "" "$note" rattle-run --unproved several
cp several/crates automatic
printf 'low=low/lib.rt,core\nmiddle=middle.rt,low,std\nas_named=src/main.rt,core,low,middle,std\n' > several/crates
runs 3 "" "$note" rattle-run --unproved several
echo 'pub fn one() -> u8 { 2 }' > several/low/lib=debug.rt
printf 'low=low/lib=debug.rt\nmiddle=middle.rt,low\nas_named=src/main.rt,low,middle\n' > several/crates
runs 5 "" "$note" rattle-run --unproved several
printf 'low=low/lib.rt \n' > several/crates
refuses 'there is no file several/low/lib.rt ' rattle-run --unproved several
mv automatic several/crates
runs 3 "" "$note" env XDG_CACHE_HOME= HOME="$PWD/home" "$(command -v rattle-run)" --unproved several
if [ -e home/.cache ]; then fails "without the option, it keeps finished code"; fi
cached() { env -u XDG_STATE_HOME XDG_CACHE_HOME= HOME="$PWD/home" "$(command -v rattle-run)" --unproved --disk-cache=on several; }
mkdir -p home
runs 3 "" "$note" cached
[ "$(find home/.cache/rattled/crates -name list -type f | wc -l)" -eq 3 ] || fails "--disk-cache=on: it keeps no finished code"
inode=(-c %i)
stat --version > /dev/null 2>&1 || inode=(-f %i)
inodes() { stat "${inode[@]}" home/.cache/rattled/crates/*/list | sort; }
before=$(inodes)
runs 3 "" "$note" cached
[ "$(inodes)" = "$before" ] || fails "--disk-cache=on: it made what it had"
echo 'pub fn one() -> u8 { 2 }' > several/low/lib.rt
runs 5 "" "$note" cached
[ "$(comm -13 <(echo "$before") <(inodes) | wc -l)" -eq 1 ] || fails "--disk-cache=on: an edited body made more than its own crate"
echo 'pub fn one() -> u8 { 255 }' > several/low/lib.rt
runs 132 "" "$note
panicked at several/middle.rt:1:22:
attempt to add with overflow" rattle-run --unproved several
refuses "several/crates names several crates, and this proves only one" rattle-run several
echo "middle" > several/crates
refuses "several/crates has the line \`middle\`, which isn't NAME=FILE,CRATE..." rattle-run --unproved several
echo "# none" > several/crates
refuses "several/crates names no crate" rattle-run --unproved several
echo "low=src/lib.rt" > several/crates
refuses "there is no file several/src/lib.rt" rattle-run --unproved several

# With --watch it builds after each edit, and says so in one line. After a mistake there is no program. No other run may
# write over a session's, by whatever path.
printf 'low=low/lib.rt\nmiddle=middle.rt,low\nas_named=src/main.rt,low,middle' > several/crates
cp several/crates listed
ln several/low/lib.rt also_low
ln several/middle.rt middle.partial
for it in several/crates also_low; do
  refuses "$it isn't an ordinary file, or has the name of a source" rattle-run --unproved --output "$it" several
done
refuses "middle.partial isn't an ordinary file, or has the name of a source" timeout 60 rattle-run --unproved --watch --output middle several
if ! cmp listed several/crates || ! cmp also_low several/low/lib.rt || ! cmp middle.partial several/middle.rt; then
  fails "it wrote over a source"
fi
rm also_low middle.partial
for suffix in axioms left_out; do
  ln several/middle.rt "middle.$suffix"
  refuses "middle.$suffix isn't an ordinary file, or has the name of a source" timeout 60 rattle-run --unproved --watch --output middle several
  cmp "middle.$suffix" several/middle.rt || fails "a watch removed a source beside the output"
  rm "middle.$suffix"
done
echo old > blocked
mkdir blocked.partial
refuses "blocked.partial isn't an ordinary file" timeout 60 rattle-run --unproved --watch --output blocked several
[ "$(cat blocked)" = old ] || fails "a watch removed the prior program before checking its partial file"
saves() { echo "pub fn one() -> u8 { $1 }" > saved && mv saved several/low/lib.rt; }
# session OPTION...: starts one, whose program is `built`.
session() {
  : > answers
  # Bash ignores interrupts for background commands. Reset that signal and keep the same PID on both systems.
  env -u XDG_STATE_HOME XDG_CACHE_HOME= HOME="$PWD/home" python3 -c '
import os, signal, sys
os.setsid()
signal.signal(signal.SIGINT, signal.SIG_DFL)
os.execv(sys.argv[1], sys.argv[1:])' "$(command -v rattle-run)" \
    --unproved --watch --output built "$@" several > "${reply_file:-answers}" 2> said &
  session=$!
  trap 'kill -KILL -- "-$session" 2> /dev/null || kill -KILL "$session" 2> /dev/null || true; wait "$session" || true' EXIT
}
# answers NUMBER TEXT: its answer with this number comes, and is this one.
answers() {
  local it
  for ((it = 0; it < 1200; it++)); do
    [ "$(wc -l < answers)" -lt "$1" ] || break
    sleep 0.05
  done
  [ "$(sed -n "$1p" answers)" = "$2" ] || { cp answers out && cp said err && fails "--watch: its answer $1 isn't '$2'"; }
}
# ends SIGNAL STATUS: it ends so, and leaves no file but its program.
ends() {
  local status=0 it
  if [ "${3:-}" = group ]; then kill -s "$1" -- "-$session"; else kill -s "$1" "$session"; fi
  for ((it = 0; it < 200; it++)); do
    kill -0 "$session" 2> /dev/null || compgen -G ".rattle-run.claim.$session.*" > /dev/null || break
    sleep 0.05
  done
  if [ "$it" = 200 ]; then kill -KILL -- "-$session" || true; fi
  wait "$session" || status=$?
  trap - EXIT
  if [ $status != "$2" ] || [ "$it" = 200 ]; then cp answers out && cp said err && fails "--watch: it ends with $status"; fi
}
saves 3
session
answers 1 "built, not proved"
runs 7 "" "" ./built
refuses "is a session with --watch that writes" rattle-run --output ./built hello.rt
if [[ Built -ef built ]]; then
  refuses "is a session with --watch that writes" rattle-run --output Built hello.rt
  refuses "is a session with --watch that writes" rattle-run --output BUILT.PARTIAL hello.rt
fi
refuses "is a session with --watch that writes" rattle-run --output built.partial hello.rt
refuses "is a session with --watch that writes" rattle-run --output built.axioms hello.rt
refuses "is a session with --watch that writes" rattle-run --output built.left_out hello.rt
echo old > built.17.partial
refuses "is a session with --watch that writes" rattle-run --output built.17.partial hello.rt
refuses "is a session with --watch that writes $PWD/built," rattle-run --output "$PWD/built.17.partial" hello.rt
refuses "is a session with --watch that writes" rattle-run --unproved --output built.0.partial hello.rt
refuses "is a session with --watch that writes" rattle-run --unproved --output built.4294967294.partial hello.rt
refuses "is a session with --watch that writes" timeout 60 rattle-run --unproved --watch --output built.17 several
[[ $(< built.17.partial) == old ]] || fails "the other build took the session's numbered name"
rm built.17.partial
# None of these can be a temporary file for this session.
other_names=(built.01.partial built.4294967295.partial built.partial.0.partial)
if [[ Built -ef built ]]; then
  refuses "is a session with --watch that writes" rattle-run --unproved --output built.2.PARTIAL hello.rt
else
  other_names+=(built.2.PARTIAL)
fi
for available in "${other_names[@]}"; do
  rattle-run --unproved --output "$available" hello.rt > out 2> err || fails "the session never needs $available"
  runs 0 hello "" "./$available"
  rm "$available"
done
runs 7 "" "" ./built
saves '""'
answers 2 failed
if [ -e built ] || ! grep -q "several/low/lib.rt:1" said; then fails "--watch: there is a program after a mistake, or no error"; fi
ln -s . here
for it in "--watch --output built several" "--watch --output here/built several" "--output ./built hello.rt"; do
  # shellcheck disable=SC2086 # several words
  refuses "is a session with --watch that writes" timeout 60 rattle-run --unproved $it
done
saves 4
answers 3 "built, not proved"
runs 9 "" "" ./built
if [ "$(uname -s)" = Darwin ]; then
  # A Mac session writes a new file. Check the signature after an edit and a repair, and that
  # it hasn't signed megabytes of unused code and room for patches. Allow for different layouts.
  /usr/bin/codesign --verify --strict built > out 2> err || fails "--watch: the signature after an edit"
  if rattle-run --unproved --disk-cache=off --output fresh several > out 2> err && [ -x fresh ]; then
    runs 9 "" "" ./fresh
    bytes=$(wc -c < fresh)
    built_bytes=$(wc -c < built)
    if [ "$built_bytes" -gt "$((2 * bytes))" ]; then
      fails "--watch: $((built_bytes)) bytes, though a fresh build needs only $((bytes))"
    fi
  else
    fails "a fresh build beside the session"
  fi
  rm -f fresh
fi
ends INT 130 group
runs 9 "" "" ./built
[ "$(wc -l < answers)" -eq 3 ] || fails "--watch: it answers more than once"
# The last new process kept the three crates when one() returned 2. Only that body has changed since then. The file
# names in the cache must show that a process has already answered, before the first pause in this session.
before=$(inodes)
session --disk-cache=on
answers 1 "built, not proved"
runs 9 "" "" ./built
[ "$(comm -13 <(echo "$before") <(inodes) | wc -l)" -eq 1 ] || fails "--watch: the first answer did not use the cache"
ends TERM 143
[ "$(wc -l < answers)" -eq 1 ] || fails "--watch: it answered again when the session took over"
session --disk-cache=off --session-memory 1
answers 1 "built, not proved"
grep -q "a new process makes each build, from nothing, since the disk cache is off" said || fails "--watch: it takes no option"
ends TERM 143
# A reader that takes only one line must not free a live session's program for another build.
mkfifo replies
timeout 90 head -n 1 replies > answers &
reader=$!
reply_file=replies session --disk-cache=off
answers 1 "built, not proved"
wait "$reader" || fails "--watch: the reader did not get the first line"
rm replies
saves '""'
for ((turn = 0; turn < 1200; turn++)); do
  [ -e built ] || break
  sleep 0.05
done
[ ! -e built ] || fails "--watch: it stopped reading edits when the pipe closed"
saves 4
for ((turn = 0; turn < 1200; turn++)); do
  [ ! -x built ] || break
  sleep 0.05
done
runs 9 "" "" ./built
refuses "is a session with --watch that writes" rattle-run --output built hello.rt
ends TERM 143
# What a killed one leaves is in nobody's way.
mkdir ".rattle-run.claim.$session.ABC123" .rattle-run.claim.2147483647.XYZ123
echo 'rattle-run --watch' > ".rattle-run.claim.$session.ABC123/built"
echo 'another file' > .rattle-run.claim.2147483647.XYZ123/built
rattle-run --unproved --output built hello.rt 2> err > out || fails "after a session that was killed"
[ ! -e ".rattle-run.claim.$session.ABC123" ] && [ -f .rattle-run.claim.2147483647.XYZ123/built ] || fails "it removed the wrong file"
rm .rattle-run.claim.2147483647.XYZ123/built
rmdir .rattle-run.claim.2147483647.XYZ123
runs 0 hello "" ./built
for it in "several" "--output built -O3 several" "--output built several argument" "--output built --only low several"; do
  # shellcheck disable=SC2086 # several words
  refuses "error: --" timeout 60 rattle-run --unproved --watch $it
done
refuses "--watch can't prove yet" timeout 60 rattle-run --watch --output built hello.rt
refuses "--session-memory needs --watch" rattle-run --unproved --session-memory 1 hello.rt
refuses "usage: rattle-run" timeout 60 rattle-run --unproved --watch --output built --session-memory

if [ "$(uname -s)" = Darwin ]; then
  # The Mac links only what the program reaches. A change of caller can make a definition necessary.
  cat > several/low/lib.rt << 'END'
#![allow(unproved_code)]
pub fn one() -> u8 { 4 }
unsafe extern "Rattle" { pub safe fn missing() -> u8; }
#[inline(never)] pub fn calls_missing() -> u8 { missing() }
END
  session --disk-cache=off
  answers 1 "built, not proved"
  runs 9 "" "" ./built
  cp several/src/main.rt original.rt
  echo 'fn main() -> u8 { middle::two() + low::calls_missing() }' > saved && mv saved several/src/main.rt
  answers 2 failed
  if [ -e built ] || ! grep -q 'no object defines .*missing' said; then
    cp answers out
    cp said err
    fails "--watch: expected a missing definition"
  fi
  mv original.rt several/src/main.rt
  answers 3 "built, not proved"
  ends TERM 143
  count=$(wc -l < answers)
  if [ "$count" -ne 3 ]; then
    cp answers out
    cp said err
    fails "--watch: expected 3 answers through the link repair, got $count"
  fi
  runs 9 "" "" ./built
  /usr/bin/codesign --verify --strict built > out 2> err || fails "--watch: the signature after repairing a link"
fi

# A proved program says nothing itself when it ends so.
cat > deep.rt << 'END'
fn descend(above: &u8) -> u8 {
    let here = above.wrapping_add(1);
    descend(&here) ^ *above
}
fn main() -> u8 { descend(&0) }
END
runs 133 "" "$(proved deep)
rattle-run: deep ended with status 133, as a proved program does if it runs out of stack or memory" rattle-run deep.rt

# The shell adds no line of its own to the message.
echo 'fn main() { panic!("on purpose") }' > panics.rs
status=0
rattle-run panics.rs > out 2> err || status=$?
said=$(tail -n 2 err | cut -c 1-12 | paste -sd'|' -)
if [ "$status $said" != "132 panicked at |on purpose" ] || [ "$(sed '$d' err | sed '$d')" != "$(proved panics)" ]; then
  fails "panics.rs: status $status"
fi

# An optimized program does the same, with and without a proof. On ARM64 no proof covers an optimized one.
if [ "$(uname -m)" != x86_64 ]; then
  refuses "on this target a verdict goes only with the baseline generator" rattle-run -O3 programs/cat
  optimized="$all"$'\n'$note
else
  runs 0 "two words" "$(proved cat)" rattle-run -O3 programs/cat <<< "two words"
  optimized=$note
fi
runs 0 hello "$optimized" rattle-run --unproved -O3 hello.rt

# It can try some of the functions, and says what their clauses mean.
mkdir -p halves/{src,specs,proofs}
cat > halves/src/main.rt << 'END'
mod parts;
fn main() { parts::half(3); }
END
cat > halves/src/parts.rt << 'END'
pub fn half(n: u8) -> u8
    ensures { result ≡ specs.halved n }
{
    n / 2
}
pub fn wrong(n: u8) -> u8 { n + 1 }
END
cat > halves/specs/Lib.antt << 'END'
from RattleGenerated.Prelude use ℕ, ◌/◌
abbrev pub halved : ℕ → ℕ
halved n = n / 2
END
cat > halves/proofs/Lib.antt << 'END'
from RattleGenerated.Prelude use ThisTarget
mod proofs ⦃this_target : ThisTarget⦄ where
from Rattle.halves.specs use halved
END
passes="halves passes its trial, given --only parts-half. Only a run without --only checks the rest."
runs 0 "" "rattle-run: $passes" rattle-run --only parts-half halves
refuses "goal overflow_add-result, line 6" rattle-run --only parts-half --only parts-wrong halves
refuses "goal overflow_add-result, line 6" rattle-run halves
refuses "no function's name starts with" rattle-run --only none halves
if ! rattle-run --only parts-half --explain halves > out 2> err || ! grep -q halved out || [ -s err ]; then
  fails "--explain: it should print the clause"
fi
refuses "--explain needs --only" rattle-run --explain halves
for it in --unproved -O3 "--output half"; do
  # shellcheck disable=SC2086 # the option and its value
  refuses "--only makes no program" rattle-run --only parts-half $it halves
done
refuses "--only makes no program" rattle-run --only parts-half halves argument

# The folder's name is the crate's, so a copy under another name can't find its own modules.
cp -R halves copied
refuses "this crate's name is copied, after its folder, but its files name Rattle.halves" rattle-run copied
if rattle-run --only parts-wrong halves 2> err > out || grep -q "after its folder" err; then
  fails "halves: its name isn't what is wrong"
fi

# The example does what docs/RELEASE_ALONE.md says of it, and without its proofs it asks for the permission first.
cp -RL "$top/examples/store" store
runs 0 "$(< store/expected.txt)" "$(proved store)" rattle-run store
passes="store passes its trial, given --only command-parse --only store-impl-Store-set. Only a run without --only checks the rest."
runs 0 "" "rattle-run: $passes" rattle-run --only command-parse --only store-impl-Store-set store
refuses "its unsafe code and contracts need \`#[allow(unproved_code)]\`" rattle-run --unproved store
{ echo '#![allow(unproved_code)]' && cat store/src/main.rt; } > allowed.rt
mv -f allowed.rt store/src/main.rt
runs 0 "$(< store/expected.txt)" "$note" rattle-run --unproved store

cat > sleeps.rt << 'END'
#[unconfined]
fn main() { rest(); }
#[unconfined]
#[never_panics]
fn rest() { std::thread::sleep(std::time::Duration::from_millis(1)); }
END
refuses "call \`try_sleep\` instead, which never panics" rattle-run sleeps.rt

refuses "there is no file none.rt" rattle-run none.rt
# The compiler has this option for a test of its own, and here it is none.
refuses "usage: rattle-run" rattle-run --misplace new:main hello.rt
# It writes over no source, also one that the program doesn't name.
echo kept | tee other.rt other.rs other.antt > /dev/null
cp hello.rt linked.rt
ln linked.rt same
for it in ./hello.rt other.rt other.rs other.antt programs /dev/null; do
  refuses "$it isn't an ordinary file, or has the name of a source" rattle-run --output "$it" hello.rt
done
refuses "same isn't an ordinary file, or has the name of a source" rattle-run --output same linked.rt
# A Mac's file system usually takes each of these for a source above, and the program doesn't name it.
for it in other.RT other.rS other.Antt new.Rt ./other.ANTT $'other.r\305\277'; do
  refuses "$it isn't an ordinary file, or has the name of a source" rattle-run --output "$it" hello.rt
  refuses "$it isn't an ordinary file, or has the name of a source" timeout 60 rattle-run --unproved --watch --output "$it" hello.rt
done
# Nor over what isn't a program. A source may include it or have a module there, which only the compiler could tell.
echo kept | tee notes.txt > taken.partial
echo 'pub const TEXT: &str = include_str!("notes.txt");' > part.inc
cp part.inc part.before
printf '#[path = "part.inc"]\nmod part;\nfn main() -> u8 { part::TEXT.len() as u8 }\n' > includes.rs
runs 5 "" "$note" rattle-run --unproved includes.rs
ln other.rs also_other
named=(notes.txt ./part.inc also_other)
if [ -e NOTES.txt ]; then named+=(NOTES.txt); fi
for it in "${named[@]}"; do
  refuses "$it is there and isn't a program" rattle-run --output "$it" includes.rs
  refuses "$it is there and isn't a program" rattle-run --unproved --output "$it" includes.rs
  refuses "$it is there and isn't a program" timeout 60 rattle-run --unproved --watch --output "$it" includes.rs
done
refuses "taken.partial is there and isn't a program" timeout 60 rattle-run --unproved --watch --output taken includes.rs
if [ "$(cat notes.txt taken.partial)" != "$(printf 'kept\nkept')" ] || ! cmp part.inc part.before || ! cmp other.rs also_other; then
  fails "it removed a file that isn't a program"
fi
if compgen -G '.rattle-run.*'; then fails "a refused output left a claim"; fi
# An empty file has nothing to lose, such as one that mktemp made. Then it's a program, which may go.
: > replaced
for it in 1 2; do rattle-run --unproved --output replaced includes.rs > out 2> err || fails "replaced: build $it"; done
runs 5 "" "" ./replaced
# On a Mac, an empty one can have a second fork with something in it.
if [ "$(uname -s)" = Darwin ]; then
  : > forked
  echo kept > forked/..namedfork/rsrc
  refuses "forked is there and isn't a program" rattle-run --unproved --output forked includes.rs
  # Such a path can be too long for a look at the fork, though not for the file.
  refuses "forked is there and isn't a program" rattle-run --unproved --output "$(printf './%.0s' {1..505})forked" includes.rs
  [ "$(cat forked/..namedfork/rsrc)" = kept ] || fails "forked: its second fork is gone"
  rm -f forked
  # So can the one that a short path leads to. This one has 1000 bytes before the file's name.
  first=$(printf 'd%.0s' {1..100}) deep=$PWD
  while [ ${#deep} -lt 880 ]; do deep+=/$first; done
  deep+=/$first$first
  mkdir -p "${deep:0:1000}"
  ln -s "${deep:0:1000}" short
  (cd short && : > forked && echo kept > forked/..namedfork/rsrc)
  refuses "short/forked is there and isn't a program" rattle-run --unproved --output short/forked includes.rs
  [ "$(cd short && cat forked/..namedfork/rsrc)" = kept ] || fails "short/forked: its second fork is gone"
  rm -r short "$first"
  # Nobody can look at this one, so it must not pass for none.
  echo kept > hidden
  /bin/chmod +a 'everyone deny readattr' hidden
  refuses "hidden is there and isn't a program" rattle-run --unproved --output hidden includes.rs
  /bin/chmod -N hidden || true
  [ "$(cat hidden)" = kept ] || fails "hidden: a file that can't be looked at is gone"
  rm -f hidden
else
  : > plain
  rattle-run --unproved --output "$(printf './%.0s' {1..505})plain" includes.rs > out 2> err || fails "plain: its path is too long"
  runs 5 "" "" ./plain
fi
# Without `stat`, nothing tells what lies there. `env` has the same words for that as `stat` for a missing file.
mkdir without
IFS=: read -ra folders <<< "$PATH"
for it in "${folders[@]}"; do ln -s "$it"/* without/ 2> /dev/null || true; done
rm -f without/stat
refuses ": No such file or directory" env PATH="$PWD/without" rattle-run --unproved --output notes.txt includes.rs
[ "$(cat notes.txt)" = kept ] || fails "notes.txt: it went, as nothing could look at it"
echo kept > notes.txt
# It can also go while the compiler runs, and somebody's file can come. On a Mac, the shell can't see every file either. A Mac can
# have two kinds of `stat`, and only its own `mv` goes over such a file.
rm without/link
ln -sf /bin/mv without/mv
cat > without/link << END
#!/bin/bash
rm without/stat
echo mine > late
[ "\$(uname -s)" != Darwin ] || /bin/chmod +a 'everyone deny readattr' late
exec $(printf %q "$(command -v link)") "\$@"
END
chmod +x without/link
for it in "$(command -v stat)" /usr/bin/stat; do
  ln -s "$it" without/stat
  refuses "something else has come to lie at late, so it stays" env PATH="$PWD/without" rattle-run --unproved --output late includes.rs
  if [ -L without/stat ]; then fails "late: $it was there to the end"; fi
  if [ "$(uname -s)" = Darwin ]; then
    if [ -e late ]; then fails "late: the shell sees it, so this is no test of a file that it can't see"; fi
    /bin/chmod -N late || true
  fi
  [ "$(cat late)" = mine ] || fails "late: it went, as $it had gone"
  rm -f late without/stat
done
rm -r without
# A link goes, and what it leads to stays.
ln -s notes.txt lead
rattle-run --unproved --output lead includes.rs > out 2> err || fails "lead: a link is in the way"
if [ -L lead ] || [ "$(cat notes.txt)" != kept ]; then fails "lead: it wrote where the link leads"; fi
runs 5 "" "" ./lead
# For some tools, this name is their standard input, which is a program here.
echo kept > ./-
refuses "- is there and isn't a program" rattle-run --unproved --output - includes.rs < replaced
[ "$(cat ./-)" = kept ] || fails "-: it took its input for the file"
rm ./- lead also_other
rattle-run --unproved --output - includes.rs > out 2> err < replaced || fails "-: it took its input for a file that is there"
runs 5 "" "" ./-
# What comes there during the build stays, unless it is a program too. So this puts one there right before the program gets its
# name. Some file systems have no links.
mkdir swaps
printf '#!/bin/bash\n[ ! -e swap ] || mv swap "$TO"\n[ ! -e no-links ] || exit 1\nexec %q "$@"\n' "$(command -v link)" > swaps/link
# The same right after a look inside what lies there. The first look finds nothing there, or a program to remove.
printf '#!/bin/bash\n%q "$@"\n[ ! -e late ] || mv late "$TO"\n' "$(command -v head)" > swaps/head
chmod +x swaps/{link,head}
swapped() { env TO="./${1:-raced}" PATH="$PWD/swaps:$PATH" rattle-run --unproved --output "${1:-raced}" includes.rs; }
for it in links no-links; do
  : > "$it"
  for before in none old; do
    [ $before = none ] || cp copy swap
    swapped > out 2> err || fails "raced, $it: it couldn't name its program over $before"
    runs 5 "" "" ./raced
  done
  echo mine > swap
  refuses "something else has come to lie at raced, so it stays" swapped
  if [ -e swap ] || [ "$(cat raced)" != mine ]; then fails "raced, $it: it wrote over what came during the build"; fi
  rm raced
  cp copy swap
  echo mine > late
  refuses "something else has come to lie at raced, so it stays" swapped
  if [ -e late ] || [ "$(cat raced)" != mine ]; then fails "raced, $it: it wrote over what came after its last look"; fi
  rm "$it" raced
done
cp copy raced
echo mine > late
refuses "raced is there and isn't a program" swapped
if [ -e late ] || [ "$(cat raced)" != mine ]; then fails "raced: it removed what came after its first look"; fi
cp copy ./-
echo mine > late
refuses "- is there and isn't a program" swapped - < replaced
if [ -e late ] || [ "$(cat ./-)" != mine ]; then fails "-: it removed what came after its first look"; fi
rm raced ./-
if compgen -G '.rattle-run.*'; then fails "a file that came meanwhile left a claim"; fi
ln -s "$PWD/release/build/release/library" installed
for it in release/rattle-run release/build/rattle release/build/release/new release/build/release/library/new installed/new; do
  refuses "choose an output outside the installed compiler and library" rattle-run --output "$it" hello.rt
  refuses "choose an output outside the installed compiler and library" timeout 60 rattle-run --unproved --watch --output "$it" hello.rt
done
# If nothing can tell where the output lies, it may well be there. This library can be written, so only the runner keeps it whole.
mkdir -p lost spare/build/release/library
cat > lost/realpath << END
#!/bin/bash
[[ "\${!#}" != \$LOST ]] || { echo "realpath: no answer" >&2; exit 1; }
exec $(printf %q "$(command -v realpath)") "\$@"
END
chmod +x lost/realpath
cp release/rattle-run spare
ln -s "$RATTLE" spare/build/rattle
ln -s "$top"/bazel/release/library/* spare/build/release/library
for it in "$top"/bazel/release/*; do [ "${it##*/}" = library ] || ln -s "$it" spare/build/release; done
rm installed
ln -s "$PWD/spare/build/release/library" installed
ls -A spare/build/release/library > whole
runs 1 "" "realpath: no answer" env LOST=installed PATH="$PWD/lost:$PATH" spare/rattle-run --unproved --output installed/new hello.rt
ls -A spare/build/release/library | cmp - whole || fails "installed/new: it wrote into the library"
rm -r installed spare whole
echo earlier > previous
ln release/rattle-run previous.partial
refuses "choose an output outside the installed compiler and library" timeout 60 rattle-run --unproved --watch --output previous hello.rt
if [ "$(< previous)" != earlier ] || ! cmp previous.partial release/rattle-run; then fails "a session replaced the runner"; fi
rm previous previous.partial
# In a checkout the compiler can have another name and a library of its own beside it.
mkdir -p checkout/build other/bin
cp release/rattle-run checkout
touch other/bin/compiler
echo kept > other/bin/rattle.dylib
ln -s "$PWD/other/bin/compiler" checkout/build/rattle
ln -s "$PWD/release/build/release" checkout/build/release
refuses "choose an output outside the installed compiler and library" checkout/rattle-run --output other/bin/rattle.dylib hello.rt
[ "$(cat other/bin/rattle.dylib)" = kept ] || failed=1
echo earlier > previous
ln other/bin/rattle.dylib previous.partial
for it in other/bin/rattle.dylib previous; do
  refuses "choose an output outside the installed compiler and library" timeout 60 checkout/rattle-run --unproved --watch --output "$it" hello.rt
done
if [ "$(< previous)" != earlier ] || [ "$(< other/bin/rattle.dylib)" != kept ] || ! cmp previous.partial other/bin/rattle.dylib; then
  fails "a session replaced the compiler's library"
fi
rm previous previous.partial
rm other/bin/rattle.dylib
ln -s "$PWD/absent" other/bin/rattle.dylib
if [ -L other/bin/RATTLE.DYLIB ]; then
  refuses "choose an output outside the installed compiler and library" checkout/rattle-run --output other/bin/RATTLE.DYLIB hello.rt
fi
refuses "choose an output outside the installed compiler and library" checkout/rattle-run --output other/bin/rattle.dylib hello.rt
refuses "choose an output outside the installed compiler and library" timeout 60 checkout/rattle-run --unproved --watch --output other/bin/rattle.dylib hello.rt
[ -L other/bin/rattle.dylib ] || fails "a build removed the broken link beside the compiler"
mv other/bin other/gone
cp copy previous
refuses "there is no compiler at" checkout/rattle-run --output previous hello.rt
[ ! -e previous ] || fails "a missing compiler left a previous program"
cp copy previous
refuses "there is no compiler at" timeout 60 checkout/rattle-run --unproved --watch --output previous hello.rt
[ ! -e previous ] || fails "a missing compiler left a previous session's program"
refuses "choose an output outside the installed compiler and library" checkout/rattle-run --output checkout/build/rattle hello.rt
refuses "choose an output outside the installed compiler and library" timeout 60 checkout/rattle-run --unproved --watch --output checkout/build/rattle hello.rt
[ -L checkout/build/rattle ] || fails "a session removed the broken compiler link"
if [ -L checkout/build/Rattle ]; then
  refuses "choose an output outside the installed compiler and library" checkout/rattle-run --output checkout/build/Rattle hello.rt
  [ -L checkout/build/rattle ] || fails "a build removed the broken compiler link under another spelling"
fi
ln -sfn "$PWD/absent" checkout/build/release
if [ -L checkout/build/RELEASE ]; then
  refuses "choose an output outside the installed compiler and library" checkout/rattle-run --output checkout/build/RELEASE hello.rt
fi
refuses "choose an output outside the installed compiler and library" checkout/rattle-run --output checkout/build/release hello.rt
refuses "choose an output outside the installed compiler and library" timeout 60 checkout/rattle-run --unproved --watch --output checkout/build/release hello.rt
refuses "isn't an ordinary file" checkout/rattle-run --output checkout/build/release/ hello.rt
refuses "isn't an ordinary file" timeout 60 checkout/rattle-run --unproved --watch --output checkout/build/release/ hello.rt
[ -L checkout/build/release ] || fails "a build removed the broken library link"
# A link whose end can't be found isn't the same as no file.
mkdir -p linked/src
cp includes.rs linked/src/main.rs
ln -s "$PWD/absent" linked/crates
refuses "linked/crates is a link, and what it leads to isn't there" rattle-run --unproved --output previous linked
mv linked/crates linked/src/main.rt
refuses "linked/src/main.rt is a link, and what it leads to isn't there" rattle-run --unproved --output previous linked
rm -r linked
grep -q println hello.rt || failed=1
[ "$(cat other.*)" = "$(printf 'kept\nkept\nkept')" ] || failed=1
rattle-run --output -named hello.rt
runs 0 hello "" ./-named
# From another file system, `mv` would copy it, and if that is killed, half of it stays. On Linux put TMPDIR on
# another file system. A Mac has no /dev/shm, so also check directly where the program gets its last name.
mkdir moves
cat > moves/link << 'END'
#!/bin/bash
from=${@: -2:1} to=${@: -1}
to=${to#./}
if [ "$to" = moved ]; then
  [ "$(dirname "$from")/.." -ef . ] || { echo "it wasn't made beside its destination"; exit 1; }
  # A session must also stay away from the output while the build of a proved program is about to publish it.
  if timeout 60 rattle-run --unproved --watch --output moved hello.rt > other.out 2> other.err ||
      ! grep -qF 'is a build that writes moved' other.err; then
    echo "a session could take the place of a proved program"
    exit 1
  fi
elif [ "$to" = moved.7.partial ]; then
  if timeout 60 rattle-run --unproved --watch --output moved hello.rt > other.out 2> other.err ||
      ! grep -qF 'using a numbered file for moved,' other.err; then
    echo "a session could use the other build's output as a temporary file"
    exit 1
  fi
fi
if [ "$(uname -s)" = Linux ]; then
  [ "$(stat -c %d -- "$from")" = "$(stat -c %d -- "$(dirname -- "$to")")" ] || { echo "it is copied"; exit 1; }
fi
PATH=${PATH#*:} link "$@" && echo "$to" >> named
END
chmod +x moves/link
if [ "$(uname -s)" = Darwin ]; then other=$(mktemp -d); else other=$(mktemp -d -p /dev/shm); fi
trap 'rm -rf "${other:?}"' EXIT
if [ "$(uname -s)" = Linux ] && [ "$(stat -c %d "$other")" = "$(stat -c %d .)" ]; then fails "there is only one file system"; fi
if ! TMPDIR=$other PATH=$PWD/moves:$PATH rattle-run --output moved hello.rt > out 2> err; then fails "--output, from elsewhere"; fi
if ! PATH=$PWD/moves:$PATH rattle-run --unproved --output moved.7.partial hello.rt > out 2> err; then fails "--output, a numbered name"; fi
[ "$(cat named)" = $'moved\nmoved.7.partial' ] || fails "the programs got their names in another way"
runs 0 hello "" ./moved.7.partial
runs 0 hello "" ./moved
if compgen -G ".rattle-run.*"; then fails "its folder is still there"; fi
refuses "usage: rattle-run" rattle-run
refuses "usage: rattle-run" rattle-run --output
refuses "usage: rattle-run" rattle-run --output "" hello.rt
refuses "usage: rattle-run" rattle-run --other hello.rt
refuses "usage: rattle-run" rattle-run --only
refuses "usage: rattle-run" rattle-run -O2 hello.rt
[ -z "$failed" ]
echo passed
