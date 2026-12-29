#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# A dev build links prebuilt crates as the single steps do. It specializes source crates together, with or without
# the disk cache. Compare the bytes in each case, including after another crate uses the same dependencies.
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
    local it options=(--crate-name "$1") exports=()
    for it in $2; do options+=(--interface "$it.rti" --codegen-interface "$it.rtc"); done
    for it in $3; do exports+=("$it.rtg"); done
    "$rattle" interface "${options[@]}" --output "$1.rti" --codegen-output "$1.rtc" "$1.rt" || return
    "$rattle" bodies "${options[@]}" --output "$1.rtb" --export-output "$1.rtg" "$1.rt" || return
    "$rattle" object --crate-name "$1" --output "$1.rts" "$1.rtb" "${exports[@]}"
}

# build OUTPUT WORD..: the words are options, and those of the crates between `low` and `app`.
# On a Mac the name of the output is part of the program. Use the same one for every build and link.
build() {
    local it status options=() crates=()
    for it in "${@:2}"; do case $it in --*) options+=("$it") ;; *) crates+=("$it") ;; esac; done
    "$rattle" build --unproved "${options[@]}" --crate-name app --output program \
        core=core.rti low=low.rt,core "${crates[@]}" app=app.rt,core,low,mid 2> "$1.said" \
        || { status=$?; cat "$1.said"; return "$status"; }
    mv program "$1"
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
"$rattle" link --unproved --crate-name app --output program {core,low,mid,app}.rts
mv program linked
"$rattle" build --unproved --crate-name app --output program \
    core=core.rti low=low.rti,core mid=mid.rti,core,low app=app.rti,core,low,mid
cmp linked program
steps above 'core low mid' 'core low mid'
"$rattle" link --unproved --crate-name app --output program {core,low,mid,above,app}.rts
cmp linked program

# These sources exercise inlining across crates, so we can tell the two ways of compiling apart.
build together mid=mid.rt,core,low
if cmp -s linked together; then echo 'a source build compiled each crate by itself'; exit 1; fi
for option in --disk-cache=auto --disk-cache=off --disk-cache=on; do
    build built "$option" mid=mid.rt,core,low
    cmp together built
    cmp together.said built.said
done
cache=.cache/rattled/crates
[[ $(find "$cache" -name list | wc -l) -eq 3 ]] || { echo 'expected three cached crates'; exit 1; }
cp -R "$cache" before

# Neither edit should rewrite any of the three cached crates.
build other_order --disk-cache=on mid=mid.rt,low,core
cmp together other_order
cmp together.said other_order.said
diff -r before "$cache"
build with_more --disk-cache=on mid=mid.rt,core,low above=above.rt,core,low,mid
cmp together with_more
cmp together.said with_more.said
[[ $(find "$cache" -name list | wc -l) -eq 4 ]] || { echo 'expected four cached crates'; exit 1; }
for dir in before/*/; do diff -r "$dir" "$cache/${dir#before/}"; done

# answers PROGRAM..
answers() {
    local program status
    for program in "$@"; do
        "./$program" && status=0 || status=$?
        [[ $status == 18 ]] || { echo "$program ends with $status"; exit 1; }
    done
}
answers linked together built other_order with_more

# The build still joins sources when a crate names less of the library than one below it.
echo 'pub fn through(n: u8) -> u8 { low::plain(n) }' > bare.rt
build bare mid=mid.rt,core,low bare=bare.rt,low
build bare_on --disk-cache=on mid=mid.rt,core,low bare=bare.rt,low
cmp bare bare_on

# The single step compiles both functions. Neither joined build reaches them, so neither should fail or retry.
for name in first second; do
    echo "#[inline(never)] pub fn $name(n: usize) -> u8 { let all = [[1u8; 1 << 40]; 1 << 30]; all[n][n] }" >> low.rt
done
status=0
steps low core core 2> refused || status=$?
[[ $status == 1 ]] || { echo "the single step ended with $status"; exit 1; }
grep -qE '^error: `low::(first|second)` ' refused || { cat refused; exit 1; }
build with_them --disk-cache=on mid=mid.rt,core,low
build without_them mid=mid.rt,core,low
cmp with_them without_them
cmp with_them.said without_them.said
answers with_them

# Make the one that the single step refused reachable through a cached dependency. Both builds must now
# refuse it with exactly the same error. The one using the cache checks that error again without the cache.
echo "fn main() -> u8 { $(head -n 1 refused | cut -d '`' -f 2)(0) }" > app.rt
for mode in off on; do
    result=0
    build rejected "--disk-cache=$mode" mid=mid.rt,core,low || result=$?
    [[ $result == "$status" && ! -e program ]] || { echo "$mode ended with $result"; exit 1; }
    {
        if [[ $mode == on ]]; then
            echo 'note: this build ran twice, the second time without the disk cache, with the same error'
        fi
        cat refused
    } > expected
    cmp expected rejected.said
done
