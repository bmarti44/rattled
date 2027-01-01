#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Counts the functions whose proofs one process makes again after each edit. A check runs again only if antt refuses
# something that was kept, and `again` says of which functions.
source "$(dirname "$0")/session.sh"

# The absence of tests is an answer to one request. The same process sees the first test come and go.
ordinary=("${theorem[@]}")
theorem+=(--tests)
echo '// no tests' > "$app"
begins ''
[ ! -s "$work/session/app.theorem" ]
one='#[cfg(test)] pub fn half(n: u8) -> u8 { n / 2 }'
edited 'the first test helper' '// no tests' "$one" half
[ -s "$work/session/app.theorem" ]
# A theorem writes no list of axioms. A link there must neither keep the old theorem nor change the source.
ln "$app" "$work/session/app.theorem.axioms"
edited 'the last test helper removed' "$one" '// no tests' ''
[ ! -s "$work/session/app.theorem" ]
[ "$app" -ef "$work/session/app.theorem.axioms" ]
stops

# An empty IO harness must also answer. The next request has to read its interfaces anew.
cp "$made/core.interface" "$work/which.interface"
theorem=("${ordinary[@]}" --if-io-tests "$work/which.interface")
begins ''
[ ! -s "$work/session/app.theorem" ]
rm "$work/which.interface"
edited 'a missing list of IO tests' '// no tests' '// no tests' '' '' failed
cp "$made/core.interface" "$work/which.interface"
edited 'the list restored' '// no tests' '// no tests' ''
stops
theorem=("${ordinary[@]}")

# A retry can't empty a cache through a link. The next edit is a new check, even if it fails before any proof.
# Only the Rust dialect records the place of an arithmetic panic in this example.
cat > "$app" <<'END'
#![dialect(Rust)]
pub fn sure(x: u8) -> u8 { x + 3 }
END
mkdir -p "$work/session/saved"
ln -s saved "$work/session/app.theorem.cache"
coproc "$RATTLE" "${theorem[@]}" --incremental --misplace new:sure --output "$work/session/app.theorem" 2> "$work/session.errors"
interrupted 'sure' '' ', and --misplace changed new:sure'
rm "$work/session/app.theorem.cache"
misplaced=', and --misplace changed nothing'
edited 'another edit after an interrupted retry' 'x + 3' 'x +' '' '' failed
# Its meaning hasn't changed, so the refusal tells the next check to use fixed places at once.
fixed=sure
edited 'that edit repaired' 'x +' 'x + 3' 'sure'
# Another meaning has no refusal yet. It must retry successfully and agree with a fresh check.
again=sure
misplaced=', and --misplace changed new:sure'
edited 'a new arithmetic expression after recovery' 'x + 3' 'x + 4' 'sure'

# A name checked at startup may now refer to the input. The session must stop without touching either name.
result=$work/session/app.theorem
cp "$app" "$work/unchanged"
ln -f "$app" "$result"
input=${COPROC[1]} process=$COPROC_PID
exec {hear}<&"${COPROC[0]}"
echo >&"$input"
exec {input}>&-
cat <&"$hear" > "$work/no-answer"
exec {hear}<&-
if wait "$process"; then echo 'the session accepted an input as output'; exit 1; fi
[ ! -s "$work/no-answer" ]
grep -F "writing $result would overwrite an input" "$work/session.errors"
[ "$result" -ef "$app" ]
cmp "$app" "$work/unchanged"
rm -rf "$work/session"

# Nor may it remove a file of somebody's own that came there after its answer, or begin over one in the first place.
# Beside its output it uses nothing but the cache.
echo mine > "$work/note"
mkdir "$work/session"
# The name that a session of another step moves its program to is nothing to this one, whatever lies there.
ln -s "$work/note" "$result.partial"
coproc "$RATTLE" "${theorem[@]}" --incremental --output "$result" 2> "$work/session.errors"
input=${COPROC[1]} process=$COPROC_PID
exec {hear}<&"${COPROC[0]}"
while read -r -t 300 said <&"$hear" && [ "$said" != ok ]; do :; done
[ "$said" = ok ] && [ -s "$result" ]
[ "$(readlink "$result.partial")" = "$work/note" ]
cp "$result" "$work/newer"
cp "$work/note" "$result"
echo >&"$input"
exec {input}>&-
cat <&"$hear" > "$work/no-answer"
exec {hear}<&-
if wait "$process"; then echo "the session removed somebody's own file"; exit 1; fi
[ ! -s "$work/no-answer" ]
grep -F "writing $result would overwrite a file that isn't an earlier output" "$work/session.errors"
cmp "$result" "$work/note"
if "$RATTLE" "${theorem[@]}" --output "$result" 2> "$work/errors"; then echo "a step removed somebody's own file"; exit 1; fi
grep -F "writing $result would overwrite a file that isn't an earlier output" "$work/errors"
cmp "$result" "$work/note"
[ "$(readlink "$result.partial")" = "$work/note" ]
rm -rf "$work/session"

# An answer that can't be written takes its theorem away again, but not a newer one. This one waits in a full pipe meanwhile.
mkdir "$work/session"
mkfifo "$work/full"
exec {full}<>"$work/full"
dd if=/dev/zero of="$work/full" bs=1 oflag=nonblock 2> /dev/null || true
(trap '' PIPE && exec "$RATTLE" "${theorem[@]}" --incremental --output "$result" < /dev/null > "$work/full" 2> "$work/errors" {full}>&-) &
process=$!
until [ -s "$result" ]; do
  kill -0 "$process"
  sleep 0.1
done
echo 'a later line' >> "$work/newer"
cp "$work/newer" "$result.new"
mv "$result.new" "$result"
exec {full}>&-
if wait "$process"; then echo 'nobody heard the answer, but the step passed'; exit 1; fi
grep -F "can't use a standard stream" "$work/errors"
cmp "$result" "$work/newer"
rm -rf "$work/session"
heard=0
again='' fixed='' misplaced=''

cat > "$app" <<'END'
// top
pub fn low(x: u8) -> u8 requires { x < 100 } ensures { x < result } { x + 1 }
pub fn high(x: u8) -> u8 requires { x < 100 } ensures { x < result } { low(x) }
pub fn alone(x: u8) -> u8 {
    // first
    x / 2
}
pub fn asks(x: u8) -> u8 { let half = |it: u8| it / 2; half(x) }
pub fn sure(x: u8) -> u8 { assert!(x < 10); x }
// end
END

all='low high alone asks sure'
begins "$all"
edited 'nothing' '// top' '// top' ''
edited 'a body' 'x + 1' 'x + 2' 'low'
edited 'a longer body' 'x + 2' 'x + 2 + 0' 'low'
# Another function's proof takes the ids of a division too.
edited 'a body that needs less' 'x / 2' 'x' 'alone'
edited 'the body as it was' $'first\n    x' $'first\n    x / 2' 'alone'
edited 'a comment' '// first' '// other' ''
edited 'a contract that a caller uses' 'ensures { x < result } { x + 2 + 0 }' 'ensures { x + 1 < result } { x + 2 }' "$all"
# What a closure promises is read off its body.
edited "a closure's contract" 'it / 2' 'it / 3' "$all"
# A confined crate's panics don't say where they are, so nothing depends on a line.
edited 'a line at the top' '// top' $'// top\n// more' ''
edited 'a line in a function' '// other' $'// other\n    // more' ''
edited 'a new function' '// end' 'pub fn last(x: u8) -> u8 { x % 3 } // end' "$all last"
edited 'a function less' 'pub fn last(x: u8) -> u8 { x % 3 } // end' '// end' "$all"
edited 'a new function at the top' '// top' 'pub fn start(x: u8) -> u8 { x % 5 } // top' "start $all"
edited 'a function less at the top' 'pub fn start(x: u8) -> u8 { x % 5 } // top' '// top' "$all"

# A check that fails leaves the proofs of the last good one in place.
edited 'a body that is wrong' 'x + 2 }' 'x + 1 }' 'low' '' failed
edited 'the same, mended' 'x + 1 }' 'x + 3 }' 'low'
edited 'nothing after that' '// top' '// top' ''
# This one ends before there are any functions to prove.
edited 'a syntax error' 'pub fn high' 'pub fnn high' '' '' failed
edited 'that mended' 'pub fnn high' 'pub fn high' ''

# A function with a claim of its own is always proved anew.
told='pub fn told(x: u8) -> u8 requires { x < 9 } { prove! { x < 9 }; x }'
edited 'a function with a claim' '// end' "$told // end" "$all told"
edited 'nothing but the claim' '// top' '// top' 'told'
edited 'a claim that is wrong' 'prove! { x < 9 }' 'prove! { x < 5 }' 'told' '' failed
edited 'the claim, mended' 'prove! { x < 5 }' 'prove! { x < 9 }' 'told'

# Proofs over types whose fields stay hidden, one of this crate's and one of the library's, are kept as well.
# So is that of a function which borrows a static that nobody named.
hidden='pub struct Even { n: u8, ghost even: { n % 2 ≡ 0 } }
impl core::marker::Model for Even { ghost Value = { ℕ }; ghost Even = { λ n. n }; }
pub fn half(it: &Even) -> u8 ensures { result ≡ it.now } { it.n }
pub fn text(it: &str) -> bool { it.is_empty() }
pub fn size(x: &[u8]) -> usize { x.len() }
pub fn listed() -> usize { size(&[5, 6, 7]) }'
edited 'types with hidden fields' '// end' "$hidden"$'\n// end' "$all told half text size listed"
edited 'a body beside them' 'x + 3 }' 'x + 2 }' 'low told'
edited 'a body that reads a hidden field' 'it.n }' 'it.n + 0 }' 'told half'
edited 'that body as it was' 'it.n + 0 }' 'it.n }' 'told half'
# What a function has without a name, such as a string, is of no other function's concern.
edited 'a static without a name' '[5, 6, 7]' '[5, 6, 8]' 'told listed'
edited 'nothing after that static' '// top' '// top' 'told'
edited 'a string' 'text(it: &str) -> bool { it.is_empty() }' 'text(it: &str) -> bool { it.is_empty() || "yes".is_empty() }' 'told text'
edited 'another string' '"yes"' '"no"' 'told text'
edited 'no string' ' || "no".is_empty()' '' 'told text'
edited 'the static as it was' '[5, 6, 8]' '[5, 6, 7]' 'told listed'
# A proof names a constant and doesn't have its value, so another value costs only the constant's own. But antt checks
# the kept proofs of those that read it, or speak of it, against the new one: here `reads` and `stated` turn false. A
# static without a name is its function's own, so that one is made again. If a kept proof is refused, the function is
# made anew before anyone is told.
constants='const TABLE: [u8; 3] = [1, 2, 3];
pub fn reads() -> u8 ensures { result ≡ 2 } { TABLE[1] }
pub fn stated() -> u8 ensures { types.TABLE ≡ [ 1, 2, 3 ] } { 0 }
pub fn second() -> u8 ensures { result ≡ 6 } { let it: &[u8; 3] = &[5, 6, 7]; it[1] }'
with="TABLE $all told half text size listed reads stated second"
edited 'constants' '// end' "$constants"$'\n// end' "$with"
again='reads stated'
edited 'a value that a function reads' '= [1, 2, 3]' '= [1, 3, 3]' 'TABLE told reads stated' '' failed
again=''
edited 'that value as it was' '= [1, 3, 3]' '= [1, 2, 3]' 'told reads stated'
again='stated'
edited 'a value that a contract speaks of' '= [1, 2, 3]' '= [1, 2, 4]' 'TABLE told stated' '' failed
again=''
edited 'that one as it was' '= [1, 2, 4]' '= [1, 2, 3]' 'told stated'
edited 'a value in a function' '&[5, 6, 7]; it' '&[5, 9, 7]; it' 'told second' '' failed
edited 'that one too' '&[5, 9, 7]; it' '&[5, 6, 7]; it' 'told'
edited 'a value that nothing says' '&[5, 6, 7]; it' '&[5, 6, 9]; it' 'told second'
edited 'the constants gone' "${constants/7]; it/9]; it}"$'\n' '' "$all told half text size listed"
# What another function borrows can be read through a static: here that of a constant and that of a `const fn`. The array
# of `named` lies in its frame, so its proof only names the constant. That of `joined` has to be a static.
borrows=$(cat <<'END'
const NAME: &[u8; 3] = &[21, 22, 23];
const fn word() -> &'static [u8; 3] { &[31, 32, 33] }
fn count(it: &[&[u8; 3]]) -> usize { it.len() }
pub fn named() -> usize { count(&[NAME, &[7, 8, 9]]) }
pub fn joined() -> usize { let it: &'static [&'static [u8; 3]] = &[NAME, &[7, 8, 9]]; count(it) }
pub fn given() -> usize { count(&[const { word() }]) }
pub fn borrowed() -> u8 ensures { result ≡ 22 } { let it: &'static &'static [u8; 3] = &NAME; it[1] }
END
)
edited 'statics that lead to others' '// end' "$borrows"$'\n// end' \
  "NAME word $all told half text size listed count named joined given borrowed"
edited 'what a constant borrows' '21, 22, 23' '21, 22, 24' 'NAME told joined borrowed'
edited 'what a `const fn` borrows' '31, 32, 33' '31, 32, 34' 'word told given'
edited 'a value that the borrower says' '21, 22, 24' '21, 25, 24' 'NAME told joined borrowed' '' failed
edited 'that one as it was' '21, 25, 24' '21, 22, 24' 'told'
borrows=${borrows/22, 23/22, 24}
edited 'all of these gone' "${borrows/32, 33/32, 34}"$'\n' '' "$all told half text size listed"
more=${hidden/n: u8/n: u8, m: u8}
edited 'a hidden field more' "$hidden" "${more/λ n./λ n _.}" "$all told half text size listed"

# The body of an `async fn` runs in its future. Another function's edit can begin a cycle with it, which needs a size
# then. These have none, so that check fails, as a new process's does.
cycle='pub async fn turns(n: u8) -> u8 total_if { ⊤ } { if n == 0 { 0 } else { again(n / 2) } }
pub fn again(n: u8) -> u8 total_if { ⊤ } { n }'
polls='{
    let mut future = turns(n);
    let mut context = core::task::Context::from_waker(core::task::Waker::noop());
    match core::future::Future::poll(&pin mut future, &mut context) {
        core::task::Poll::Ready(it) => it,
        core::task::Poll::Pending => 0,
    }
}'
all_of_them="turns $all told half text size listed again"
edited 'futures' '// end' "$cycle"$'\n// end' "$all_of_them"
edited 'a cycle through a future' 'fn again(n: u8) -> u8 total_if { ⊤ } { n }' "fn again(n: u8) -> u8 total_if { ⊤ } $polls" \
  'turns told again' '' failed
edited 'the cycle ends' "$polls" '{ n }' 'told'
# Whoever polls a future names what it hides. So beside a kept one, a mistake is told only once nothing is kept.
again='turns high alone asks sure half text size listed again'
edited 'a body that is wrong beside a future' 'x + 2 }' 'x + 1 }' "$all_of_them" '' failed
again=''
edited 'that one, mended' 'x + 1 }' 'x + 2 }' 'told'
edited 'nothing after that, beside a future' '// top' '// top' 'told'

# In the dialect, a crate's panics say where they are. A proof holds for any places, so it is kept when they move.
# `moved` compares with the check that made the proof.
dialect='#![dialect(Rust)]
// top
pub fn low(x: u8) -> u8 requires { x < 100 } ensures { x < result } { x + 1 }
pub fn high(x: u8) -> u8 requires { x < 100 } ensures { x < result } { low(x) }
pub fn alone(x: u8) -> u8 {
    // first
    x
}
pub fn sure(x: u8) -> u8 { x + 3 }
// end'
edited 'a crate with places' "$(< "$app")" "$dialect" 'low high alone sure'
edited 'nothing, with places' '// top' '// top' ''

# Two processes share only the files beside the output. After the edit, each moved function has to have a proof
# in a file the second process didn't write. Each theorem has to match the fresh one that `edited` just made.
out=$work/over.theorem
over_cache() {
  rm -f "$out"
  "$RATTLE" "${theorem[@]}" --keeps-proofs --output "$out" "$@"
  cmp "$out" "$work/clean/app.theorem"
}
over_cache
touch "$work/before"
edited 'a line at the top, with places' '// top' $'// top\n// more' '' 'low sure'
over_cache
find "$out.cache" -name '*-crate-needs*.oantt' ! -newer "$work/before" -exec cat {} + > "$work/taken"
for name in low sure; do
  grep -qa "\b$name-" "$work/taken" || { echo "no kept proof of $name after its lines moved"; failed=1; }
done

# A wrong place in a new proof over those files forces a retry. Only the proof for `sure` needs its own places.
over_cache --incremental --misplace new:sure </dev/null > "$work/retried"
diff - "$work/retried" <<'END' || failed=1
made: low high alone sure
moved:
fixed: sure
again: sure
ok, and --misplace changed new:sure
END

# The same in a folder with a file that no check left, such as the source itself. antt takes the folder `carried` away before it
# checks anything, and a retry empties the whole. So nothing begins, and all of it stays.
taken=$work/taken.theorem
for name in source.rt notes carried/notes; do
  mkdir -p "$taken.cache/carried"
  cp "$app" "$taken.cache/$name"
  given=("${theorem[@]}")
  [ "$name" != source.rt ] || given[${#given[@]}-1]=$taken.cache/$name
  if "$RATTLE" "${given[@]}" --incremental --misplace new:sure --output "$taken" </dev/null > "$work/said" 2> "$work/errors"; then
    echo "$name: it took a folder with a file of somebody's own"
    failed=1
  fi
  grep -qF "no check left $taken.cache/$name there" "$work/errors" || { cat "$work/errors"; failed=1; }
  cmp "$app" "$taken.cache/$name" && [ ! -e "$taken" ] || { echo "$name: it removed that file, or left a theorem"; failed=1; }
  rm -rf "$taken.cache"
done

edited 'a line in a function, with places' '// first' $'// first\n    // more' '' 'low sure'
edited 'a line below, with places' '// end' $'// more\n// end' '' 'low sure'
edited 'a body, with places' 'x + 1' 'x + 2' 'low' 'sure'
edited 'the lines as they were' $'// top\n// more' '// top' '' 'low sure'
edited 'the other line too' $'// first\n    // more' '// first' '' 'low'

# A future's proof is about the places that it has now, so it is made again.
fixed='later'
edited 'a future' '// end' $'pub async fn later(x: u8) -> u8 { x + 3 }\n// end' 'later low high alone sure'
edited 'a line above a future' '// top' $'// top\n// more' 'later' 'later low sure'

# EOF leaves the last successful theorem in place and makes no further request.
input=${COPROC[1]} process=$COPROC_PID
exec {input}>&-
wait "$process"
cmp "$work/session/app.theorem" "$work/clean/app.theorem"
exit "$failed"
