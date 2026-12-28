#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Checks that a dev build gives each source the object that the single steps give it, so that no crate above
# changes it. Sources that can't be compiled one by one still make a program together.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
core=$(realpath -s "$(dirname "$0")/../../library/core/core")
mkdir -p "$1"
cd "$1"
for kind in rti rtc rtg rts; do cp "$core.$kind" "core.$kind"; done

# steps NAME DEPENDENCIES BELOW: writes a crate's files, given those that it names and all that are below it.
steps() {
    local options=(--crate-name "$1") exports=()
    for it in $2; do options+=(--interface "$it.rti" --codegen-interface "$it.rtc"); done
    for it in $3; do exports+=("$it.rtg"); done
    "$rattle" interface "${options[@]}" --output "$1.rti" --codegen-output "$1.rtc" "$1.rt"
    "$rattle" bodies "${options[@]}" --output "$1.rtb" --export-output "$1.rtg" "$1.rt"
    "$rattle" object --crate-name "$1" --output "$1.rts" "$1.rtb" "${exports[@]}"
}

# build OUTPUT WORD..: the words are those of the crates between `low` and `app`.
build() {
    "$rattle" build --unproved --crate-name app --output "$1" \
        core=core.rti low=low.rt,core "${@:2}" app=app.rt,core,low,mid 2> errors || { cat errors; exit 1; }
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
build built mid=mid.rt,core,low
cmp linked built

# Another crate uses the same ones.
build with_more mid=mid.rt,core,low above=above.rt,core,low,mid
cmp linked with_more

# A build has no image for foreign code, and the program doesn't use this.
echo 'unsafe extern "C" { fn getpid() -> i32; } pub fn foreign() -> i32 { unsafe { getpid() } }' >> low.rt
build together mid=mid.rt,core,low
