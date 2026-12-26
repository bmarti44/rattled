#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Checks that code which no theorem covers has checks, that each says where it failed, that `--unchecked`
# leaves both out, and that a program can't mix the two by accident.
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
# Where nothing checks it, x86-64's division stops the program, and ARM64's gives 0.
[[ $(uname -m) != aarch64 ]] || fpe=0
ends $fpe 'low::divide(1, 0)' --baseline --unchecked

# Each `@` is where the panic of its function points. It isn't in the file that is compiled.
cat > marked <<'END'
macro_rules! fail { ($why:literal) => { panic!($why) }; }
pub fn at(items: &[u8], index: usize) -> u8 { @items[index] }
pub fn upto(items: &[u8], end: usize) -> &[u8] { &@items[..end] }
pub fn add(a: u8, b: u8) -> u8 { a / 1 + (@a + b) }
pub fn negate(a: i8) -> i8 { @-a }
pub fn narrow(a: i32) -> u8 { @a as u8 }
pub fn grow(mut a: u8) -> u8 { @a *= 100; a }
pub fn present(a: Option<u8>) -> u8 { a.@unwrap() }
pub fn wanted(a: Option<u8>) -> u8 { a.@expect("it is there") }
pub fn full(count: u8) -> u8 { @panic!("no room for {count}, or {:?}\n{{}}", count) }
pub fn bare() -> u8 { @panic!() }
pub fn later() -> u8 { @todo!("one day") }
pub fn is_two(a: u8) -> u8 { @assert!(a == 2); a }
pub fn is_one(a: u8) -> u8 { @assert_eq!(a, 1, "{a} isn't one"); a }
pub fn by_macro() -> u8 { @fail!("a macro's") }
pub const fn constant(a: u8) -> u8 { if a > 3 { @panic!("too large") } a }
#[inline] pub fn inlined(a: u8) -> u8 { @a - 1 }
pub fn generic<T: Copy>(items: &[T], index: usize) -> T { @items[index] }
END
tr -d @ < marked > places.rt

# says TEXT EXPRESSION OPTION..: a program that returns this panics with the text, at the place in `places`.
says() {
    echo "fn main() -> u8 { places::$2 }" > app.rt
    "$rattle" build --unproved --crate-name app --output app "${@:3}" \
        "core=$core.rti" places=places.rt,core app=app.rt,core,places 2> notes || { cat notes; exit 1; }
    { ./app 2> said; } 2> /dev/null && status=0 || status=$?
    place=$(awk -v name="${2%%(*}" '$0 ~ "fn " name "[(<]" { print NR ":" index($0, "@") }' marked)
    printf 'panicked at places.rt:%s:\n%s\n' "$place" "$1" > expected
    [[ $status == $ill ]] && diff expected said || { echo "$* ended with $status"; exit 1; }
}

for level in --baseline --threads=1 -O3; do
    options=(${level/=/ })
    says 'index out of bounds: the len is 3 but the index is 4' 'at(&[1, 2, 3], 4)' "${options[@]}"
    says 'range out of bounds, or not on a char boundary' 'upto(&[1, 2, 3], 4)[0]' "${options[@]}"
    says 'attempt to add with overflow' 'add(255, 1)' "${options[@]}"
    says 'attempt to negate with overflow' 'negate(-128) as u8' "${options[@]}"
    says 'attempt to cast with loss' 'narrow(256)' "${options[@]}"
    says 'attempt to multiply with overflow' 'grow(3)' "${options[@]}"
    says 'called `Option::unwrap()` on a `None` value' 'present(None)' "${options[@]}"
    says 'it is there' 'wanted(None)' "${options[@]}"
    says $'no room for {count}, or {:?}\n{{}}' 'full(3)' "${options[@]}"
    says 'explicit panic' 'bare()' "${options[@]}"
    says 'one day' 'later()' "${options[@]}"
    says 'assertion failed' 'is_two(3)' "${options[@]}"
    says "{a} isn't one" 'is_one(3)' "${options[@]}"
    says "a macro's" 'by_macro()' "${options[@]}"
    says 'too large' 'constant(4)' "${options[@]}"
    says 'attempt to subtract with overflow' 'inlined(0)' "${options[@]}"
    says 'index out of bounds: the len is 1 but the index is 1' 'generic(&[7u8], 1)' "${options[@]}"
done

# The interpreter says the same.
core_code=(--interface "$core.rti" --codegen-interface "$core.rtc")
"$rattle" interface --crate-name places "${core_code[@]}" --output places.rti --codegen-output places.rtc places.rt
"$rattle" mir --crate-name places "${core_code[@]}" --output places.rtm places.rt
"$rattle" mir --crate-name app "${core_code[@]}" --interface places.rti --codegen-interface places.rtc \
    --output app.rtm app.rt
"$rattle" interpret --crate-name app --output outcome "$core.rtm" places.rtm app.rtm 2> said || true
diff expected said

# Without checks there is neither a message nor a place.
echo 'fn main() -> u8 { places::full(3) }' > app.rt
"$rattle" build --unproved --unchecked --crate-name app --output app \
    "core=$core.rti" places=places.rt,core app=app.rt,core,places
{ ./app 2> said; } 2> /dev/null && status=0 || status=$?
[[ $status == $ill && ! -s said ]] || { echo "the unchecked panic ended with $status"; cat said; exit 1; }

# A constant that panics gives the same error as without checks, but for the library's `abort`.
echo 'const fn small(a: u8) -> u8 { if a > 3 { panic!("{a}") } a } const FOUR: u8 = small(4); fn main() -> u8 { FOUR }' > app.rt
for option in --threads=1 --unchecked; do
    if "$rattle" mir --crate-name app ${option/=/ } "${core_code[@]}" --output app.rtm app.rt 2> "errors$option"; then
        echo 'a constant that panics has a value'
        exit 1
    fi
done
sed -i 's/ in `core::process::abort`, called from / in /' errors--unchecked
grep -q 'computing this constant aborts, .*, in `app::small`$' errors--unchecked || { cat errors--unchecked; exit 1; }
diff errors--unchecked errors--threads=1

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
