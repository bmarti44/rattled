#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Checks that code which no theorem covers has checks, that `--unchecked` leaves them out, and that a
# program can't mix the two by accident.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
core=$(realpath -s "$(dirname "$0")/../../library/core/core")
mkdir -p "$1"
cd "$1"

cat > low.rt <<'END'
pub fn at(items: &[u8], index: usize) -> u8 { items[index] }
pub fn add(a: u8, b: u8) -> u8 { a + b }
pub fn divide(a: u8, b: u8) -> u8 { a / b }
pub fn shift(a: u8, by: u32) -> u8 { a << by }
pub fn narrow(a: i32) -> u8 { a as u8 }
pub fn whole(a: f64) -> u8 { a as u8 }
END

# ends STATUS EXPRESSION OPTION..: builds a program that returns this, and runs it.
ends() {
    echo "fn main() -> u8 { $2 }" > app.rt
    "$rattle" build --unproved --crate-name app --output app "${@:3}" \
        "core=$core.rti" low=low.rt,core app=app.rt,core,low
    ./app && status=0 || status=$?
    [[ $status == "$1" ]] || { echo "$2 should end with $1, and not with $status"; exit 1; }
}

ill=132 fpe=136
for level in --baseline --threads=1; do
    options=(${level/=/ })
    ends 3 'low::at(&[1, 2, 3], 2)' "${options[@]}"
    ends 255 'low::add(254, 1)' "${options[@]}"
    ends 128 'low::shift(1, 7)' "${options[@]}"
    ends 255 'low::narrow(255)' "${options[@]}"
    ends 255 'low::whole(255.0)' "${options[@]}"
    ends $ill 'low::at(&[1, 2, 3], 3)' "${options[@]}"
    ends $ill 'low::add(255, 1)' "${options[@]}"
    ends $ill 'low::divide(1, 0)' "${options[@]}"
    ends $ill 'low::shift(1, 8)' "${options[@]}"
    ends $ill 'low::narrow(256)' "${options[@]}"
    ends $ill 'low::whole(0.5)' "${options[@]}"
done
ends $fpe 'low::divide(1, 0)' --baseline --unchecked

# compile OPTION..: writes each file of `low`.
compile() {
    local below=(--crate-name low --interface "$core.rti" --codegen-interface "$core.rtc")
    "$rattle" interface "${below[@]}" "$@" --output low.rti --codegen-output low.rtc low.rt
    "$rattle" bodies "${below[@]}" "$@" --output low.rtb --export-output low.rtg low.rt
    "$rattle" object --crate-name low "$@" --output low.rts low.rtb "$core.rtg"
}

# join OPTION..: builds a program with that.
join() {
    "$rattle" build --unproved --crate-name app --output app "$@" \
        "core=$core.rti" low=low.rti,core app=app.rt,core,low
}

echo 'fn main() -> u8 { low::add(1, 2) }' > app.rt
compile
join
compile --unchecked
join --unchecked
if join 2> errors; then
    echo 'a program took a crate that lacks the checks'
    exit 1
fi
grep -q '`low` was compiled with `--unchecked`' errors

# An object with every crate in it says so too.
"$rattle" bodies --crate-name app --unchecked --interface "$core.rti" --codegen-interface "$core.rtc" \
    --interface low.rti --codegen-interface low.rtc --output app.rtb --export-output app.rtg app.rt
"$rattle" object --crate-name app --unchecked -O3 --whole-program --output app.rts app.rtb low.rtb "$core.rtb"
"$rattle" link --unproved --crate-name app --unchecked --output app app.rts
./app && status=0 || status=$?
[[ $status == 3 ]] || { echo "the whole program should end with 3, and not with $status"; exit 1; }
if "$rattle" link --unproved --crate-name app --output app app.rts 2> errors; then
    echo 'a program took an object that lacks the checks'
    exit 1
fi
grep -q '`app` was compiled with `--unchecked`' errors
