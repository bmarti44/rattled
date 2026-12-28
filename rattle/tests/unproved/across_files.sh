#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Edits a file so that something in another one has to be refused, or no longer has to be: a macro, a trait, a
# function, the level of a lint, what `main` claims, or a mistake. An incremental build has to say each time what a
# fresh one says, and their programs have to exit alike. It runs those programs, so it needs a sandbox.
set -euo pipefail
if [[ -z ${VERSION:-} ]]; then
    mkdir -p "$1"
    for version in none 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16; do
        began=$(date +%s%N)
        VERSION=$version bash "$0" "$1/v$version" > "$1/log-$version" 2>&1 || echo "THE SCRIPT ENDED EARLY: $version"
        echo "== version $version: $(tail -n 1 "$1/log-$version"), in $((($(date +%s%N) - began) / 1000000)) ms"
        head -n -1 "$1/log-$version" | head -n 80
    done
    exit 1
fi
count=0 reds=0 what=

rattle=$(realpath -s "$RATTLE")
core=$(realpath -s "$(dirname "$0")/../../library/core/core")
mkdir -p "$1/edited"
cd "$1"

status() {
    [[ -f $1 ]] || { echo none; return; }
    "./$1" && echo 0 || echo $?
}

open() {
    coproc "$rattle" build --unproved --incremental --output app "${options[@]}" 2>> errors
    server=$COPROC_PID
}

start() {
    options=("${@:2}")
    for it in ./*.rt edited/*.rt; do sed -i "1i // too quick: $VERSION;" "$it"; done
    open
    expect "$1"
}

stop() {
    local input=${COPROC[1]}
    exec {input}>&-
    wait "$server" || echo "the session ended with $?"
}

expect() {
    read -r -t 60 answer <&"${COPROC[0]}" || answer=silent
    "$rattle" build --unproved --output fresh "${options[@]}" 2> fresh.errors && fresh=ok || fresh=failed
    session="$answer $(status app)" truth="$fresh $(status fresh)"
    count=$((count + 1))
    if [[ $session != "$truth" ]] || ! cmp -s fresh.errors errors; then
        reds=$((reds + 1))
        echo "RED $VERSION line $(lines): $what: fresh says $truth, and the session $session"
        if [[ $session == "$truth" ]]; then
            diff fresh.errors errors > other || true
            head -6 other
        fi
        [[ $VERSION != none ]] || cat errors
        stop
        : > errors
        open
        read -r -t 60 answer <&"${COPROC[0]}" || echo "no new session"
    elif [[ $VERSION == none && ${truth#* } != "$1" ]]; then
        echo "HOPED line $(lines): $what: for $1, and both say $truth"
        head -12 fresh.errors
    fi
    : > errors
}

lines() {
    local it numbers=
    for it in "${BASH_LINENO[@]}"; do [[ $it == 0 ]] || numbers=$it; done
    echo "$numbers"
}

# change FILE OLD NEW: builds nothing yet.
change() {
    text=$(< "$1") what="$1: $2 => $3"
    [[ $text == *"$2"* ]] || { echo "$1 has no $2"; exit 1; }
    echo "${text/"$2"/"$3"}" > "$1"
}

rebuild() {
    echo >&"${COPROC[1]}"
    expect "$1"
}

# edit FILE OLD NEW STATUS
edit() {
    change "$1" "$2" "$3"
    rebuild "$4"
}

# The same, and then back to `usual`, which is the status without the edit.
try() {
    edit "$1" "$2" "$3" "$4"
    edit "$1" "$3" "$2" "$usual"
}

cat > low.rt <<'END'
// crate
pub trait Below { fn below(&self) -> u8 /* promise */; }
END
cat > app.rt <<'END'
// crate
// on macros
mod macros;
// on edited
mod edited;
// on user
mod user;
fn main() -> u8 /* clause */ { user::all() }
END
cat > macros.rt <<'END'
// on give
macro_rules! give { () => { 1u8 } }
pub(crate) use give;
END
cat > edited.rt <<'END'
// file
pub mod child;
// import
// on Read
pub trait Read {
    fn read(&self) -> u8 /* promise */;
    fn more(&self) -> u8 { 1 }
}
// on plain
pub fn plain(x: u8) -> u8 /* clause */ { x }
// on inner
pub mod inner {
    // in inner
    pub fn get() -> u8 { 1 }
}
// on calls
pub fn calls() -> u8 { crate::macros::give!() }
END
echo 'pub fn get() -> u8 { 1 }' > edited/child.rt
cat > user.rt <<'END'
use crate::edited::{Read, calls, child, inner, plain};
use crate::macros::give;

#[derive(Clone, Copy)]
struct Bytes(u8);
impl Read for Bytes { fn read(&self) -> u8 { self.0 } }
impl low::Below for Bytes { fn below(&self) -> u8 { self.0 } }

// on all
pub fn all() -> u8 { traits() + functions() + give!() }
fn traits() -> u8 { Bytes(1).read() + Bytes(1).more() + low::Below::below(&Bytes(1)) }
fn functions() -> u8 { calls() + plain(1) + child::get() + inner::get() }
END

usual=8
start 8 --crate-name app "core=$core.rti" low=low.rt,core app=app.rt,core,low

unsafe='{ let it = 2u8; unsafe { *(&raw const it) } }'
permit='#![allow(unproved_code)]'
deny='#[deny(unsafe_code)]'
clause='requires { 0 < 1 }'

# 1. A macro comes to write unsafe code. Two other files call it.
try macros.rt '{ 1u8 }' "{ $unsafe }" none
edit app.rt '// crate' "$permit" 8
try macros.rt '{ 1u8 }' "{ $unsafe }" 10
for place in 'app.rt // on user' 'app.rt // on edited' 'user.rt // on all' 'edited.rt // on plain'; do
    file=${place%% *} mark=${place#* }
    edit "$file" "$mark" "$deny" 8
    try macros.rt '{ 1u8 }' "{ $unsafe }" none
    edit "$file" "$deny" "$mark" 8
done

# 2. A trait promises something, asks for something, or becomes unsafe. Its impl and its call are in another file, and
# the last trait is in another crate.
edit low.rt '// crate' "$permit" 8
try edited.rt '/* promise */' "$clause" none
try edited.rt '/* promise */' 'ensures { 0 < 1 }' 8
try edited.rt 'fn read' 'unsafe fn read' none
try edited.rt 'pub trait Read' 'pub unsafe trait Read' none
try edited.rt '(&self) -> u8 { 1 }' "(&self) -> u8 $unsafe" 9
try low.rt '/* promise */' "$clause" none
try low.rt '/* promise */' 'ensures { 0 < 1 }' none
try low.rt 'fn below' 'unsafe fn below' none
try low.rt 'pub trait' 'pub unsafe trait' none

# 3. A function asks for something, or becomes unsafe. Then its caller is ready for that, and it becomes safe again.
try edited.rt '/* clause */' "$clause" 8
try edited.rt '/* clause */ { x }' "$clause $unsafe" none
try edited.rt 'pub fn plain' 'pub unsafe fn plain' none
edit user.rt 'plain(1)' 'unsafe { plain(1) }' 8
try edited.rt 'pub fn plain' 'pub unsafe fn plain' 8
edit user.rt 'unsafe { plain(1) }' '{ let it: fn(u8) -> u8 = plain; it(1) }' 8
try edited.rt 'pub fn plain' 'pub unsafe fn plain' none
edit user.rt '{ let it: fn(u8) -> u8 = plain; it(1) }' 'plain(1)' 8

# 4. A lint's level stands around the unsafe code: in the parent's file, on the item, on its module, and in a body, where
# it has no effect.
for file in edited.rt edited/child.rt; do
    body='{ 1 }'
    [[ $file != edited.rt ]] || body='{ x }'
    try "$file" "$body" "$unsafe" 9
    edit app.rt '// on edited' "$deny" 8
    try "$file" "$body" "$unsafe" none
    edit app.rt "$deny" '// on edited' 8
done
edit edited.rt '// file' '#![deny(unsafe_code)]' 8
try edited/child.rt '{ 1 }' "$unsafe" none
edit edited.rt '#![deny(unsafe_code)]' '// file' 8
edit edited.rt '// on plain' "$deny" 8
try edited.rt '{ x }' "$unsafe" none
try edited.rt '(&self) -> u8 { 1 }' "(&self) -> u8 $unsafe" 9
edit edited.rt "$deny" '// on plain' 8
edit edited.rt '// on inner' "$deny" 8
try edited.rt 'get() -> u8 { 1 }' "get() -> u8 $unsafe" none
try edited.rt '{ x }' "$unsafe" 9
edit edited.rt "$deny" '// on inner' 8
try edited.rt '{ x }' "{ $deny { x } }" none
try edited.rt '{ x }' '{ #[allow(unsafe_code)] { x } }' 8

# 5. A level goes, or comes, that counts for unsafe code somewhere else. At first the crate has no permission of its own.
edit app.rt "$permit" '// crate' 8
edit edited.rt '// file' "$permit" 8
edit edited/child.rt '{ 1 }' "$unsafe" 9
edit edited.rt '{ x }' "$unsafe" 10
edit edited.rt "$permit" '// file' none
edit edited.rt '// file' "$permit" 10
change edited.rt "$permit" '// file'
edit edited.rt '// import' 'use child::get;' none
edit edited.rt '// file' "$permit" 10
change edited.rt 'use child::get;' '// import'
edit edited.rt "$unsafe" '{ x }' 9
edit edited.rt "$permit" '// file' none
edit edited.rt 'pub mod child' '#[allow(unproved_code)] pub mod child' 9
edit edited.rt '#[allow(unproved_code)] pub mod child' 'pub mod child' none
edit edited/child.rt "$unsafe" '{ 1 }' 8
edit app.rt '// crate' "$permit" 8
edit macros.rt '{ 1u8 }' "{ $unsafe }" 10
usual=10
try edited.rt '// on plain' "$deny" none
try edited.rt '// on calls' "$deny" none
try edited.rt '// on calls' "$deny fn added() {}" none
try edited.rt '// on calls' "$deny fn added() -> u8 $unsafe" none
try edited.rt 'pub fn plain(x: u8)' "$deny pub fn plain(y: u8, x: u8)" none
change edited.rt '// import' 'use child::get;'
edit edited.rt '// on plain' "$deny" none
change edited.rt 'use child::get;' '// import'
edit edited.rt "$deny" '// on plain' 10
edit macros.rt "{ $unsafe }" '{ 1u8 }' 8
usual=8

# 6. The crate claims that it's total, which needs a permission. An edit elsewhere leaves the claim alone.
for claim in '#![total]' '#![never_panics]'; do
    edit app.rt "$permit" '// crate' 8
    try app.rt '// crate' "$claim" none
    edit app.rt '// crate' "$permit $claim" 8
    try edited.rt '{ x }' '{ x + 1 }' 9
    try edited.rt '{ x }' "$unsafe" 9
    edit app.rt "$permit $claim" "$permit" 8
done

# 7. A mistake, and its mend. Another file changes with the mistake, and must not be forgotten.
for mistake in '{ x' '{ missing }' '{ true }' "$deny { x }"; do
    try edited.rt '{ x }' "$mistake" none
    change edited/child.rt '{ 1 }' '{ 2 }'
    edit edited.rt '{ x }' "$mistake" none
    edit edited.rt "$mistake" '{ x }' 9
    edit edited/child.rt '{ 2 }' '{ 1 }' 8
done
edit app.rt "$permit" '// crate' 8
try edited.rt '{ x }' "$unsafe" none
try edited.rt '/* clause */' "$clause" none
edit edited.rt '{ x }' '{ x + 1 }' 9

stop

# 8. With `--unchecked` no code needs a permission. But an item, its module or its crate can still refuse it.
change edited.rt '{ x + 1 }' '{ x }'
start 8 --unchecked --crate-name app "core=$core.rti" low=low.rt,core app=app.rt,core,low
try edited.rt '{ x }' "$unsafe" 9
for level in '#[deny(unproved_code)]' '#[forbid(unproved_code)]' "$deny"; do
    edit edited.rt '// on plain' "$level" 8
    try edited.rt '{ x }' "$unsafe" none
    try edited.rt '{ x }' '{ x + 1 }' 9
    try edited/child.rt '{ 1 }' "$unsafe" 9
    edit edited.rt "$level" '// on plain' 8
    edit user.rt 'impl Read' "$level impl Read" 8
    try user.rt '{ self.0 }' '{ unsafe { *(&raw const self.0) } }' none
    edit user.rt "$level impl Read" 'impl Read' 8
    edit app.rt '// on edited' "$level" 8
    try edited.rt '{ x }' "$unsafe" none
    try edited/child.rt '{ 1 }' "$unsafe" none
    edit app.rt "$level" '// on edited' 8
done
edit edited.rt '// on plain' '#[deny(unproved_code)]' 8
try edited.rt '/* clause */' "$clause" none
stop

# What `main` claims also decides which names of the library every file has, and what runs around `main`. The library
# here gives `free` only to a crate whose `main` claims nothing, and then adds 10 to its status.
cat > std.rt <<'END'
pub mod prelude {
    pub mod unconfined { pub fn free() -> u8 { 1 } }
}
#[lang = "enter_main"]
pub fn enter(_: ()) {}
#[lang = "leave_main"]
pub fn leave(status: u8) -> u8 { status + 10 }
END
cat > claims.rt <<'END'
#![allow(unproved_code)]
#![dialect(Rust)]
// crate
mod other;
// on main
fn main() -> u8 /* clause */ { other::get() }
END
echo 'pub fn get() -> u8 { 1 }' > other.rt
usual=11
start 11 --crate-name app --library-crates core,std "core=$core.rti" std=std.rt,core app=claims.rt,core,std
marks() {
    for mark in '#![total]' '#![never_panics]'; do
        edit claims.rt '// crate' "$mark" 1
        edit other.rt '{ 1 }' '{ 2 }' 2
        edit other.rt '{ 2 }' '{ 1 }' 1
        edit claims.rt "$mark" '// crate' 11
    done
}
marks
edit claims.rt '(Rust)' '(Rattle)' 1
edit claims.rt '// on main' '#[unconfined]' 11
marks
edit claims.rt '#[unconfined]' '// on main' 1
edit claims.rt '(Rattle)' '(Rust)' 11
try claims.rt '// on main' '#[never_panics]' 1
try claims.rt '/* clause */' 'ensures { 0 < 1 }' 1
try claims.rt '(Rust)' '(Rattle)' 1
edit other.rt '{ 1 }' '{ free() }' 11
try claims.rt '// on main' '#[never_panics]' 1
try claims.rt '/* clause */' 'ensures { 0 < 1 }' none
try claims.rt '(Rust)' '(Rattle)' none
stop
echo "$reds of $count differ"
