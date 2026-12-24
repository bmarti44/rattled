#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Checks that unsafe code and contracts need a proof or `#[allow(unproved_code)]`, in a fresh build and after
# each edit of an incremental one, and that this changes nothing else. It runs the programs, so it needs a
# sandbox.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
core=$(realpath -s "$(dirname "$0")/../../library/core/core")
mkdir -p "$1"
cd "$1"
crates=(--crate-name app "core=$core.rti" app=app.rt,core)

status() {
    [[ -f $1 ]] || { echo none; return; }
    "./$1" && echo 0 || echo $?
}

# Waits for the session's build, and compares it with a fresh one. Takes the program's status, or `none` if the
# build should ask for a permission.
expect() {
    read -r answer <&"${COPROC[0]}"
    "$rattle" build --unproved --output fresh "${crates[@]}" 2> fresh.errors && fresh=ok || fresh=failed
    diff fresh.errors errors
    found="$answer $(status app) $(status fresh)"
    [[ $found == "$fresh $1 $1" ]] || { echo "expected $fresh $1 $1, and found $found"; cat errors; exit 1; }
    [[ $1 != none ]] || grep -q 'nothing proves this crate' errors
    : > errors
}

# edit OLD NEW STATUS
edit() {
    text=$(< app.rt)
    echo "${text/"$1"/"$2"}" > app.rt
    echo >&"${COPROC[1]}"
    expect "$3"
}

cat > app.rt <<'END'
// crate
// module
mod inner {
    // item
    pub fn first(items: &[u8]) -> u8 /* clause */ { items[0] }
    pub fn at(items: &[u8], index: usize) -> u8 { items[index] }
}
fn main() -> u8 { inner::first(&[7, 8]) }
END

coproc "$rattle" build --unproved --incremental --output app "${crates[@]}" 2>> errors
server=$COPROC_PID
expect 7
edit '{ items[0] }' '{ items[1] }' 8

# The first unsafe code, and then the first contract. The permission comes and goes on the item, its module and
# the crate.
for change in '{ items[1] }=>{ unsafe { *items.as_ptr() } }=>7' '/* clause */=>ensures { 0 < 1 }=>8'; do
    old=${change%%=>*} status=${change##*=>} new=${change#*=>}
    new=${new%=>*}
    edit "$old" "$new" none
    edit '// item' '#[allow(unproved_code)]' "$status"
    edit '#[allow(unproved_code)]' '// item' none
    edit '// module' '#[allow(unproved_code)]' "$status"
    edit '#[allow(unproved_code)]' '// module' none
    edit '// crate' '#![allow(unproved_code)]' "$status"
    edit '#![allow(unproved_code)]' '// crate' none
    edit "$new" "$old" 8
done

# The checks stay, whatever is permitted.
edit '// crate' '#![allow(unproved_code)]' 8
edit 'inner::first(&[7, 8])' 'inner::at(&[7, 8], 2)' 132
edit 'items[index]' 'unsafe { *items.as_ptr().add(index - 1) }' 8

input=${COPROC[1]}
exec {input}>&-
wait "$server"

# Of a crate with a proof the compiler asks nothing, and it writes the same.
compile() {
    "$rattle" interface --crate-name app --interface "$core.rti" --codegen-interface "$core.rtc" \
        --output "$1.rti" --codegen-output "$1.rtc" "${@:2}" app.rt
    "$rattle" object --baseline --crate-name app --interface "$core.rti" --codegen-interface "$core.rtc" \
        --output "$1.rto" "${@:2}" app.rt
}
compile permitted
compile proved --proved
for file in rti rtc rto; do cmp permitted.$file proved.$file; done
sed -i 's/#!\[allow(unproved_code)\]//' app.rt
compile proved --proved
if compile unproved 2> errors; then
    echo 'unsafe code needs a permission'
    exit 1
fi
grep -q 'nothing proves this crate' errors

# A build proves nothing. Without any protection, it asks for no permission either.
if "$rattle" build --unproved --proved --output app "${crates[@]}" 2> errors; then
    echo 'a build has no proof'
    exit 1
fi
grep -q -- '--proved' errors
"$rattle" build --unproved --unchecked --output app "${crates[@]}"
