#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# `theorem --incremental --holds-library` answers each step as a process of its own would: the same theorem, byte for byte, or
# the same errors. After a refused step no result is there, and once a file of the library has changed there is no answer.
source "$(dirname "$0")/steps.sh"
made=$(dirname "$0")/../made/core
failed=0

# As in a release that Bazel made, links lead to the files.
mkdir "$work/one" "$work/two"
cp "$made"/core.{interface,contracts,contracts.below} "$work/one"
cp "$made"/core.{interface,contracts,contracts.below} "$work/two"
# Bazel may have made its outputs read-only. One check rewrites this copy.
chmod u+w "$work/one/core.contracts"
ln -s one "$work/release"
ln -s one/core.interface "$work/interface"

app=$work/app.rt
theorem=(theorem --crate-name app --proved --library-crates core --threads 2 "${logic[@]}"
  --checked-logic "$CHECKED_LOGIC" --interface "$work/interface" --contracts "$work/release/core.contracts" "$app")
result=$work/session/app.theorem

wrong() {
  echo "WRONG: $edit: $*"
  tail -20 "$work/session.errors"
  failed=1
}

begin() {
  rm -rf "$work/session" && mkdir "$work/session"
  # At startup the command clears the previous output, including lists a verdict could have left.
  touch "$result.axioms" "$result.left_out"
  : > "$work/session.errors"
  heard=0
  coproc "$RATTLE" "${theorem[@]}" --incremental --holds-library "$@" --output "$result" 2> "$work/session.errors"
  session=$COPROC_PID
  # There must be only one writer. Closing it below ends the session's input before we wait.
  ask=${COPROC[1]}
  exec {hear}<&"${COPROC[0]}"
}

# answered ok|failed
answered() {
  local said=''
  read -r -t 300 said <&"$hear" || true
  echo "$edit: ${said:-no answer}"
  [ "$said" = "$1" ] || wrong "expected $1"
  rm -rf "$work/clean" && mkdir "$work/clean"
  if "$RATTLE" "${theorem[@]}" --output "$work/clean/app.theorem" 2> "$work/errors"; then
    [ "$1" = ok ] || wrong "a process of its own accepts it"
    cmp "$result" "$work/clean/app.theorem" || wrong "another theorem"
  else
    [ "$1" = failed ] || wrong "a process of its own refuses it"
    tail -c "+$((heard + 1))" "$work/session.errors" | diff - "$work/errors" || wrong "other errors"
    [ ! -e "$result" ] && [ ! -e "$result.cache" ] || wrong "a refused step left a result"
  fi
  heard=$(stat -c %s "$work/session.errors")
}

# edited WHAT OLD NEW ok|failed
edited() {
  edit=$1
  local text
  text=$(< "$app")
  if [[ "$text" != *"$2"* ]]; then
    echo "$edit: the source lacks \`$2\`"
    exit 1
  fi
  printf '%s\n' "${text/"$2"/"$3"}" > "$app"
  echo >&"$ask"
  answered "$4"
}

# ends WHY: there is no answer, nothing is left of a result, and the process has failed.
ends() {
  local said='' status=0
  echo >&"$ask" || true
  exec {ask}>&-
  read -r -t 300 said <&"$hear" || true
  wait "$session" || status=$?
  echo "$edit: ${said:-no answer}, status $status: $(tail -1 "$work/session.errors")"
  [ -z "$said" ] || wrong "it answered"
  [ "$status" != 0 ] || wrong "it ended as if all were well"
  grep -q "$1" "$work/session.errors" || wrong "it doesn't say \`$1\`"
  [ ! -e "$result" ] && [ ! -e "$result.cache" ] || wrong "a result is there"
  [ -z "$(find "$work/session" -name '*.session-*')" ] || wrong "its own folder is left"
  exec {hear}<&-
}

cat > "$app" <<'END'
#![dialect(Rust)]
// top
pub fn low(x: u8) -> u8 requires { x < 100 } ensures { x < result } { x + 1 }
pub fn high(x: u8) -> u8 requires { x < 100 } ensures { x < result } { low(x) }
pub fn alone(x: u8) -> u8 { x / 2 }
// end
END

begin
edit='the first step'
answered ok
[ ! -e "$result.axioms" ] && [ ! -e "$result.left_out" ] || wrong 'a list survived startup'
edited 'nothing' '// top' '// top' ok
edited 'a body' 'x + 1' 'x + 2' ok
# A refused step, right after one that passed, then mended, and refused for another reason.
edited 'a wrong body' 'x + 2' 'x + 0' failed
edited 'nothing, still wrong' '// top' '// top' failed
edited 'mended' 'x + 0' 'x + 3' ok
edited 'a syntax error' 'pub fn high' 'pub fnn high' failed
edited 'a wrong body in place of it' 'pub fnn high(x: u8) -> u8 requires { x < 100 } ensures { x < result } { low(x) }' \
  'pub fn high(x: u8) -> u8 requires { x < 100 } ensures { x < result } { x }' failed
edited 'mended again' 'ensures { x < result } { x }' 'ensures { x < result } { low(x) }' ok
edited 'a line at the top' '// top' $'// top\n// more' ok
edited 'a contract' 'ensures { x < result } { x + 3 }' 'ensures { x + 1 < result } { x + 3 }' ok
edited 'a function that uses more of the library' '// end' \
  $'pub fn least(x: Option<u8>) -> u8 { match x { Some(it) => it.min(7), None => 0 } }\n// end' ok
edited 'a function less' 'pub fn alone(x: u8) -> u8 { x / 2 }' '' ok
edited 'a future' '// end' $'pub async fn later(x: u8) -> u8 { x + 3 }\n// end' ok

# The same bytes again, but nobody can tell that from the file's times.
edit="a file of the library, written anew"
cat "$made/core.contracts" > "$work/one/core.contracts"
ends 'has changed since this process read the library'

begin
edit='another process after it'
answered ok
edit="a file of the library in another's place"
cp "$made/core.contracts" "$work/same" && mv "$work/same" "$work/one/core.contracts"
ends 'has changed since this process read the library'

begin
edit='the parts that core passes on'
answered ok
edit='those parts in another file'
cp "$made/core.contracts.below" "$work/same" && mv "$work/same" "$work/one/core.contracts.below"
ends 'has changed since this process read the library'

begin
edit='one more process'
answered ok
edit="a link above the library's files that leads to another release"
ln -sfn two "$work/release"
ends 'has changed since this process read the library'

begin
edit='and one more'
answered ok
edit="a given link that leads to another release's file"
ln -sf two/core.interface "$work/interface"
ends 'has changed since this process read the library'

begin
edit='a last process'
answered ok
exec {ask}>&-
wait "$session" || { edit='the end of its input'; wrong "it failed"; }
exec {hear}<&-
[ -e "$result" ] || { edit='the end of its input'; wrong "the last result is gone"; }

# An answer that can't be written takes its theorem away again, but not a file that has come in its place. The answer waits in a
# full pipe meanwhile.
mkfifo "$work/full"
for came in '' 'another writer'; do
  edit="an answer that nobody hears, ${came:-nothing} in the theorem's place"
  rm -rf "$work/session" && mkdir "$work/session"
  exec {full}<>"$work/full"
  dd if=/dev/zero of="$work/full" bs=1 oflag=nonblock 2> /dev/null || true
  (trap '' PIPE && exec "$RATTLE" "${theorem[@]}" --incremental --holds-library --output "$result" \
    < /dev/null > "$work/full" 2> "$work/session.errors" {full}>&-) &
  session=$!
  until [ -s "$result" ]; do
    kill -0 "$session"
    sleep 0.1
  done
  if [ -n "$came" ]; then
    printf '%s' "$came" > "$work/newer"
    mv "$work/newer" "$result"
  fi
  exec {full}>&-
  if wait "$session"; then wrong 'the step passed'; fi
  grep -qF "can't use a standard stream" "$work/session.errors" || wrong "it doesn't say why"
  left=$([ ! -e "$result" ] || cat "$result")
  [ "$left" = "$came" ] || wrong 'the wrong file is gone'
done
rm "$work/full"

# A new proof that gives the wrong place has to be made again in the same copy. The next copy takes
# the files of the successful attempt and has to do the same, even if only a line has moved.
cat > "$app" <<'END'
#![dialect(Rust)]
// top
pub fn sure(x: u8) -> u8 { x + 3 }
END
begin --misplace new:sure
edit='a retry in the first copy'
answered ok
edited 'a retry over the library that is held' '// top' $'// top\n// more' ok
exec {ask}>&-
wait "$session" || wrong "it failed"
exec {hear}<&-
diff - "$work/session.errors" <<'END' || wrong "the copies did not both retry"
note: antt refused the first proofs of these, so the step ran again with others: sure
note: --misplace changed new:sure
note: antt refused the first proofs of these, so the step ran again with others: sure
note: --misplace changed new:sure
END

# refused WHY WORDS...
refused() {
  local why=$1
  shift
  edit="$*"
  echo "the last one" > "$work/old.theorem"
  if "$RATTLE" "${theorem[@]}" "$@" --output "$work/old.theorem" < /dev/null > "$work/said" 2> "$work/errors"; then
    wrong "it was accepted"
  fi
  grep -qF "$why" "$work/errors" || { cat "$work/errors"; wrong "it doesn't say \`$why\`"; }
  [ ! -s "$work/said" ] || wrong "it answered"
  [ "$(< "$work/old.theorem")" = "the last one" ] || wrong "it removed the last result"
}
refused '`--holds-library` takes no value' --incremental --holds-library=x
refused 'only `theorem --incremental` takes `--holds-library`' --holds-library
refused '`--holds-library` or `--tests`, and not both' --incremental --holds-library --tests
refused '`--holds-library` or `--if-io-tests`, and not both' --incremental --holds-library --if-io-tests "$work/interface"
refused '`--misplace` takes only `new:NAME`' --incremental --holds-library --misplace kept:sure

echo previous > "$work/old.theorem.cache"
refused "can't check the published cache at $work/old.theorem.cache" --incremental --holds-library
[[ $(< "$work/old.theorem.cache") == previous ]] || wrong "removed a file in the way of the cache"
rm "$work/old.theorem.cache"

# Let the lists fit, but leave no room for the session's own folder. The limit counts bytes.
long_output() {
  local LC_ALL=C limit spaces suffix
  limit=$(getconf PATH_MAX "$work")
  # /old.theorem.cache/.rattled-files fits in 40 bytes, including its terminating zero.
  printf -v spaces '%*s' "$((limit - 40 - ${#work}))" ''
  mkdir "$work/old.theorem.cache"
  for suffix in .axioms .left_out .cache/entry; do echo previous > "$work/old.theorem$suffix"; done
  work="$work${spaces// /\/}" refused "can't check the session folder" --incremental --holds-library
  for suffix in .axioms .left_out .cache/entry; do
    [[ $(< "$work/old.theorem$suffix") == previous ]] || wrong "removed the previous $suffix"
  done
}
long_output

# It must compare the directories the checker actually watches. Either side may name one through a link.
mkdir -p "$work/logic/part" "$work/beside"
ln -s logic/part "$work/alias"
ln -s ../beside "$work/logic/away"
for place in alias beside; do
  edit="an output under a library, through $place"
  old="$work/$place/result"
  for extra in '' .axioms .left_out; do echo previous > "$old$extra"; done
  if "$RATTLE" "${theorem[@]}" --logic "Other=$work/logic" --incremental --holds-library \
      --output "$old" < /dev/null > "$work/said" 2> "$work/errors"; then
    wrong 'accepted a result inside a library'
  fi
  grep -Fq 'give an output outside the library folders' "$work/errors" || { cat "$work/errors"; wrong 'wrong reason'; }
  for extra in '' .axioms .left_out; do
    [[ $(< "$old$extra") == previous ]] || wrong "removed the previous result$extra"
  done
done

edit='an output that would overwrite the list beside the contracts'
old="$work/release/core.contracts.below"
if "$RATTLE" "${theorem[@]}" --incremental --holds-library --output "$old" < /dev/null > "$work/said" 2> "$work/errors"; then
  wrong 'accepted a result in place of a library input'
fi
grep -Fq 'would overwrite an input' "$work/errors" || { cat "$work/errors"; wrong 'wrong reason'; }
cmp "$old" "$made/core.contracts.below" || wrong 'the list is gone'

edit='a report that cannot be written'
command=("$RATTLE" "${theorem[@]}" --incremental --holds-library --output "$work/unsaid")
fails "${command[@]}" < /dev/null > /dev/full || wrong 'it passed'
grep -q "can't use a standard stream" "$work/errors" || wrong 'no stream error'
[ ! -e "$work/unsaid" ] || wrong 'an unreported theorem remains'

edit='an error reading the next request'
fails "${command[@]}" < "$work" > "$work/said" || wrong 'it passed'
grep -q "can't use a standard stream" "$work/errors" || wrong 'no stream error'
[ "$(< "$work/said")" = ok ] && [ -s "$work/unsaid" ] || wrong 'the first answer is gone'

edit='a source in a folder that already had this name'
mkdir "$work/unrelated.cache"
cp "$app" "$work/unrelated.cache/source.rt"
other=("${theorem[@]}")
other[${#other[@]}-1]="$work/unrelated.cache/source.rt"
fails "$RATTLE" "${other[@]}" --incremental --holds-library --output "$work/unrelated" < /dev/null > "$work/said" ||
  wrong 'it passed'
[ ! -s "$work/said" ] && cmp "$app" "$work/unrelated.cache/source.rt" || wrong 'it answered or removed a source'
grep -q "not an unchanged cache" "$work/errors" || wrong 'no explanation of the conflict'

library=core
echo 'pub fn value() -> u8 { 1 }' > "$work/part.rt"
echo 'pub mod part;' > "$work/low.rt"
step interface low --interface "$work/interface" "$work/low.rt"
step contracts low "${logic[@]}" --checked-logic "$CHECKED_LOGIC" --interface "$work/interface" \
  --contracts "$work/release/core.contracts" "$work/low.rt"
theorem+=(--interface "$work/low.interface" --contracts "$work/low.contracts")
echo 'pub fn value() -> u8 { 2 }' > "$work/part.rt"
sed -i 's/pub fn sure/pub fnn sure/' "$app"
begin
edit='a syntax error over stale contracts at startup'
answered failed
edited 'only the stale contracts remain' 'pub fnn sure' 'pub fn sure' failed
grep -q "low.contracts is out of date" "$work/errors" || wrong 'no stale contract'
edit='tracked contracts of a crate below'
echo 'pub fn value() -> u8 { 1 }' > "$work/part.rt"
echo >&"$ask"
answered ok
edit='a changed source behind unchanged contracts'
echo 'pub fn value() -> u8 { 2 }' > "$work/part.rt"
echo >&"$ask"
answered failed
grep -q "low.contracts is out of date" "$work/errors" || wrong 'no stale contract'
echo 'other work' > "$result.axioms"
echo 'another list' > "$result.left_out"
edited 'a syntax error over stale contracts' 'pub fn sure' 'pub fnn sure' failed
[[ $(< "$result.axioms") == 'other work' && $(< "$result.left_out") == 'another list' ]] ||
  wrong 'the step removed a verdict list'
rm "$result.axioms" "$result.left_out"
edited 'restored syntax over stale contracts' 'pub fnn sure' 'pub fn sure' failed
edit='the original source again'
echo 'pub fn value() -> u8 { 1 }' > "$work/part.rt"
echo >&"$ask"
answered ok
edit='a new rival for the same module'
mkdir "$work/part"
cp "$work/part.rt" "$work/part/mod.rs"
echo >&"$ask"
answered failed
grep -q "a second file for its module" "$work/errors" || wrong 'no rival module'
exec {ask}>&-
if wait "$session"; then wrong 'it passed after refusing the last step'; fi
exec {hear}<&-

exit $failed
