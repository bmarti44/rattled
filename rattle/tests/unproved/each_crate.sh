#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Checks that a dev build with `--disk-cache=on` gives each source the object that the single steps give it, so that no
# crate above changes it, and that it refuses what they refuse. Without that word a build stays as it was.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
core=$(realpath -s "$(dirname "$0")/../../library/core/core")
mkdir -p "$1"
cd "$1"
for kind in rti rtc rtg rts; do cp "$core.$kind" "core.$kind"; done
unset XDG_CACHE_HOME XDG_STATE_HOME
export HOME=$PWD

# steps NAME DEPENDENCIES BELOW: writes a crate's files, given those that it names and all that are below it.
steps() {
    local options=(--crate-name "$1") exports=()
    for it in $2; do options+=(--interface "$it.rti" --codegen-interface "$it.rtc"); done
    for it in $3; do exports+=("$it.rtg"); done
    "$rattle" interface "${options[@]}" --output "$1.rti" --codegen-output "$1.rtc" "$1.rt"
    "$rattle" bodies "${options[@]}" --output "$1.rtb" --export-output "$1.rtg" "$1.rt"
    "$rattle" object --crate-name "$1" --output "$1.rts" "$1.rtb" "${exports[@]}"
}

# build OUTPUT WORD..: the words are options, and those of the crates between `low` and `app`.
build() {
    local options=() crates=()
    for it in "${@:2}"; do case $it in --*) options+=("$it") ;; *) crates+=("$it") ;; esac; done
    "$rattle" build --unproved "${options[@]}" --crate-name app --output "$1" \
        core=core.rti low=low.rt,core "${crates[@]}" app=app.rt,core,low,mid 2> errors || { cat errors; exit 1; }
}

cat > low.rt <<'END'
#![allow(unproved_code)]
pub trait Shape { fn area(&self) -> u8; }
pub static SIDES: [u8; 3] = [2, 3, 4];
fn private(n: u8) -> u8 { n / 2 }
pub fn plain(n: u8) -> u8 { private(n) + SIDES[1] }
#[inline]
pub fn small(n: u8) -> u8 { plain(n) + 1 }
pub fn twice<T: Copy, F: Fn(T) -> T + Drop>(f: F, it: T) -> T { f(f(it)) }
pub fn measured(it: &dyn Shape) -> u8 { it.area() }
pub fn unused(n: u8) -> u8 { twice(plain, n) }
END
cat > mid.rt <<'END'
pub struct Square(pub u8);
impl low::Shape for Square { fn area(&self) -> u8 { self.0 * self.0 } }
pub fn both(n: u8) -> u8 { low::twice(low::small, n) + low::measured(&Square(2)) }
pub fn mapped<T: Copy>(it: T) -> T { low::twice(|it| it, it) }
END
cat > app.rt <<'END'
struct Line;
impl low::Shape for Line { fn area(&self) -> u8 { 1 } }
fn main() -> u8 { mid::mapped(mid::both(6)) + low::twice(low::small, 2) + low::measured(&Line) }
END
echo 'pub fn more(n: u16) -> u16 { low::twice(mid::mapped, n) + low::small(3) as u16 }' > above.rt

steps low core core
steps mid 'core low' 'core low'
steps app 'core low mid' 'core low mid'
"$rattle" link --unproved --crate-name app --output linked {core,low,mid,app}.rts
build built --disk-cache=on mid=mid.rt,core,low
cmp linked built

# The order in which a crate names the others changes nothing, and nor does another crate that uses the same ones.
build other_order --disk-cache=on mid=mid.rt,low,core
cmp linked other_order
build with_more --disk-cache=on mid=mid.rt,core,low above=above.rt,core,low,mid
cmp linked with_more

# All others compile the crates together.
build together mid=mid.rt,core,low
if cmp -s linked together; then echo 'a build without the word compiled each by itself'; exit 1; fi
for option in --disk-cache=auto --disk-cache=off; do
    build without $option mid=mid.rt,core,low
    cmp together without
done
# answers PROGRAM..
answers() {
    local program status
    for program in "$@"; do
        "./$program" && status=0 || status=$?
        [[ $status == 18 ]] || { echo "$program ends with $status"; exit 1; }
    done
}
answers linked together

# So does one with the word where a crate names less of the library than one below it.
echo 'pub fn through(n: u8) -> u8 { low::plain(n) }' > bare.rt
build bare mid=mid.rt,core,low bare=bare.rt,low
build bare_on --disk-cache=on mid=mid.rt,core,low bare=bare.rt,low
cmp bare bare_on

# No code uses these functions, and only the backend refuses them. Both have to name the same one, but only the single
# step fails. A build goes on with all crates together, where nobody needs them.
for name in first second; do
    echo "pub fn $name(n: usize) -> u8 { let all = [[1u8; 1 << 40]; 1 << 30]; all[n][n] }" >> low.rt
done
if steps low core core 2> refused; then echo 'the single step took it'; exit 1; fi
grep -qE '^error: `low::(first|second)` ' refused || { cat refused; exit 1; }
build with_them --disk-cache=on mid=mid.rt,core,low
grep -qF "after this error: $(head -n 1 refused | sed 's/^error: //')" errors || { cat refused errors; exit 1; }
build without_them mid=mid.rt,core,low
cmp with_them without_them
answers with_them
