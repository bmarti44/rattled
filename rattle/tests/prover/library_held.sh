#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# `theorem --incremental --holds-library` answers each step as a process of its own would: the same theorem, byte for byte, or
# the same errors. After a refused step no result is there, and once a file of the library has changed there is no answer.
source "$(dirname "$0")/steps.sh"
library=core
failed=0

proving_step() {
  step "$@" "${logic[@]}" --checked-logic "$work/core.logic"
}

core=$(dirname "$0")/../../library/core
step logic core "${logic[@]}"
step interface core "$core/src/lib.rt"
proving_step contracts core "$core/src/lib.rt" $(find -L "$core/specs" -name '*.antt' -printf '--antt %P=%p\n') \
  $(find -L "$core/proofs" -path '*/proofs/Impls*.antt' -printf '--antt ../proofs/%P=%p\n')

# As in a release that Bazel made, links lead to the files.
mkdir "$work/one" "$work/two"
cp "$work"/core.{interface,contracts*} "$work/one"
cp "$work"/core.{interface,contracts*} "$work/two"
ln -s one "$work/release"
ln -s one/core.interface "$work/interface"

app=$work/app.rt
theorem=(theorem --crate-name app --proved --library-crates core --threads 2 "${logic[@]}"
  --checked-logic "$work/core.logic" --interface "$work/interface" --contracts "$work/release/core.contracts" "$app")
result=$work/session/app.theorem

wrong() {
  echo "WRONG: $edit: $*"
  tail -20 "$work/session.errors"
  failed=1
}

begin() {
  rm -rf "$work/session" && mkdir "$work/session"
  : > "$work/session.errors"
  heard=0
  coproc "$RATTLE" "${theorem[@]}" --incremental --holds-library --output "$result" 2> "$work/session.errors"
  session=$COPROC_PID
  exec {ask}>&"${COPROC[1]}" {hear}<&"${COPROC[0]}"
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
  read -r -t 300 said <&"$hear" || true
  wait "$session" || status=$?
  echo "$edit: ${said:-no answer}, status $status: $(tail -1 "$work/session.errors")"
  [ -z "$said" ] || wrong "it answered"
  [ "$status" != 0 ] || wrong "it ended as if all were well"
  grep -q "$1" "$work/session.errors" || wrong "it doesn't say \`$1\`"
  [ ! -e "$result" ] && [ ! -e "$result.cache" ] || wrong "a result is there"
  [ -z "$(find "$work/session" -name '*.session-*')" ] || wrong "its own folder is left"
  exec {ask}>&- {hear}<&-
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
cat "$work/core.contracts" > "$work/one/core.contracts"
ends 'has changed since this process read the library'

begin
edit='another process after it'
answered ok
edit="a file of the library in another's place"
cp "$work/core.contracts" "$work/same" && mv "$work/same" "$work/one/core.contracts"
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
[ -e "$result" ] || { edit='the end of its input'; wrong "the last result is gone"; }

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
refused 'only `theorem --incremental` takes `--holds-library`' --holds-library
refused '`--holds-library` or `--tests`, and not both' --incremental --holds-library --tests
refused '`--holds-library` or `--if-io-tests`, and not both' --incremental --holds-library --if-io-tests "$work/core.interface"

exit $failed
