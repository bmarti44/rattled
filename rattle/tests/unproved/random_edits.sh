#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Only for a trial: random edits to five files, one or two at a time. After each a session has to say what a fresh build
# says, and their programs have to exit alike. random_edits.sh FOLDER [SEED] [EDITS] [VERSION] [OPTION] [MORE]
set -euo pipefail

# Bazel's test passes the libraries' folders after its own.
if [[ ! ${2:-} =~ ^[0-9]+$ ]]; then
    mkdir -p "$1"
    # `none` is the mend as it is. The others leave something out, and the edits should notice it. `as-before` are the
    # edits of the run 52375998407, and in `more` an item can also refuse code that needs a proof.
    for how in 16:with-checks:as-before 4:with-checks:as-before 14:--unchecked:as-before 15:--unchecked:as-before \
        14:--unchecked:more 15:--unchecked:more 16:with-checks:more 4:--unchecked:more \
        none:--unchecked:more none:with-checks:more none:with-checks:as-before; do
        IFS=: read -r version option slots <<< "$how"
        for seed in 1 2 3 4; do
            bash "$0" "$1/${how//:/_}-$seed" "$seed" 2500 "$version" "$option" "$slots" > "$1/log-${how//:/_}-$seed" 2>&1 &
        done
        wait
        for seed in 1 2 3 4; do
            log=$1/log-${how//:/_}-$seed
            echo "== version $version, $option, $slots, seed $seed: $(tail -n 1 "$log")"
            grep -m 3 '^RED' "$log" | cut -c1-400 || true
        done
    done
    exit 1
fi

rattle=$(realpath -s "$RATTLE")
core=$(realpath -s "$(dirname "$0")/../../library/core/core")
RANDOM=$2 edits=$3 version=$4 option=${5#with-checks} more=$6
mkdir -p "$1/edited"
cd "$1"
crates=(${option:+"$option"} --crate-name app "core=$core.rti" low=low.rt,core app=app.rt,core,low)

raw='{ let it = 2u8; unsafe { *(&raw const it) } }'

# Each slot has a file, a mark, and what may stand there. The first is what stands there most of the time.
slots=(
    'low.rt~crate~#![allow(unproved_code)]~'
    'low.rt~promise~~requires { 0 < 1 }~ensures { 0 < 1 }'
    'low.rt~below~~unsafe'
    'low.rt~trait~~unsafe'
    'low.rt~more~1~2~'"$raw"
    'app.rt~crate~#![allow(unproved_code)]~~#![allow(unproved_code)] #![total]~#![allow(unproved_code)] #![deny(unsafe_code)]~#![allow(unproved_code)] #![dialect(Rust)]~#![forbid(unsafe_code)]'
    'app.rt~edited~~#[deny(unsafe_code)]~#[allow(unproved_code)]~#[deny(unproved_code)]'
    'app.rt~user~~#[deny(unsafe_code)]~#[allow(unproved_code)]~#[allow(unsafe_code)]'
    'app.rt~main~~ensures { 0 < 1 }'
    'app.rt~onmain~~#[unconfined]~#[total]~#[deny(unsafe_code)]'
    'macros.rt~ongive~~#[allow(unproved_code)]'
    'macros.rt~give~1u8~2u8~'"$raw"'~crate::edited::plain(1)~crate::edited::missing()'
    'macros.rt~onmake~~#[allow(unproved_code)]'
    'macros.rt~make~1u8~'"$raw"'~crate::macros::give!()'
    'macros.rt~mark~~unsafe~#[deny(unsafe_code)]'
    'edited.rt~file~~#![deny(unsafe_code)]~#![allow(unproved_code)]~#![allow(unsafe_code)]~#![dialect(Rust)]'
    'edited.rt~import~~use child::get as other;~use crate::macros::give;'
    'edited.rt~onread~~#[deny(unsafe_code)]~#[allow(unproved_code)]'
    'edited.rt~trait~~unsafe'
    'edited.rt~read~~unsafe'
    'edited.rt~promise~~requires { 0 < 1 }~ensures { 0 < 1 }'
    'edited.rt~more~1~2~'"$raw"'~crate::macros::give!()~missing'
    'edited.rt~onplain~~#[deny(unsafe_code)]~#[allow(unproved_code)]~#[inline(never)]'
    'edited.rt~plainfn~~unsafe'
    'edited.rt~plainty~u8~u16'
    'edited.rt~clause~~requires { 0 < 1 }~ensures { 0 < 1 }'
    'edited.rt~plain~x~x + 1~'"$raw"'~crate::macros::give!()~crate::macros::hand!('"$raw"')~missing~true~#[deny(unsafe_code)] { x }~#[allow(unsafe_code)] { x }~{ x'
    'edited.rt~oninner~~#[deny(unsafe_code)]~#[allow(unproved_code)]'
    'edited.rt~ininner~~#![deny(unsafe_code)]~#![allow(unproved_code)]'
    'edited.rt~inner~1~2~'"$raw"'~crate::macros::give!()'
    'edited.rt~oncalls~~#[deny(unsafe_code)]~#[allow(unproved_code)]'
    'edited.rt~calls~crate::macros::give!()~1~{ fn nested() -> u8 { 1 } nested() }~{ fn nested() -> u8 '"$raw"' nested() }'
    'edited.rt~fields~pub a: u8~pub a: u8, pub b: u8~pub b: u8, pub a: u8'
    'edited.rt~pair~Pair { a: 1 }~Pair { a: 1, b: 2 }~Pair { b: 1, a: 2 }'
    'edited.rt~sum~self.a~self.a + 1~'"$raw"
    'edited.rt~added~~pub fn added() -> u8 { 1 }~#[deny(unsafe_code)] pub fn strict() -> u8 { 1 }~pub fn raw() -> u8 '"$raw"'~#[allow(unproved_code)] pub fn permitted() -> u8 '"$raw"'~pub struct New;~impl Read for u8 { fn read(&self) -> u8 { 1 } }'
    'edited/child.rt~file~~#![deny(unsafe_code)]~#![allow(unproved_code)]'
    'edited/child.rt~get~1~2~'"$raw"'~crate::macros::give!()~super::plain(1)'
    'user.rt~file~~#![deny(unsafe_code)]~#![allow(unproved_code)]'
    'user.rt~implread~~unsafe'
    'user.rt~fnread~~unsafe'
    'user.rt~selfread~self.0~self.0 + 1~'"$raw"
    'user.rt~implbelow~~unsafe'
    'user.rt~fnbelow~~unsafe'
    'user.rt~onall~~#[deny(unsafe_code)]~#[allow(unproved_code)]'
    'user.rt~callread~Bytes(1).read()~unsafe { Bytes(1).read() }~{ let it: &dyn Read = &Bytes(1); it.read() }~{ let it: &dyn Read = &Bytes(1); unsafe { it.read() } }'
    'user.rt~callbelow~low::Below::below(&Bytes(1))~unsafe { low::Below::below(&Bytes(1)) }'
    'user.rt~callplain~plain(1)~unsafe { plain(1) }~{ let it: fn(u8) -> u8 = plain; it(1) }~{ let it: unsafe fn(u8) -> u8 = plain; unsafe { it(1) } }'
)

if [[ $more == more ]]; then
    for index in "${!slots[@]}"; do
        case ${slots[index]} in
            *~onplain~* | *~oncalls~* | *~onread~* | *~oninner~* | *~onall~*)
                slots[index]+='~#[deny(unproved_code)]~#[forbid(unproved_code)]' ;;
            *~implread~*) slots[index]='user.rt~implread~~unsafe~#[deny(unproved_code)]' ;;
        esac
    done
fi

declare -A templates
templates[low.rt]='@crate@
pub @trait@ trait Below { @below@ fn below(&self) -> u8 @promise@; fn more_below(&self) -> u8 { @more@ } }'
templates[app.rt]='@crate@
mod macros;
@edited@
mod edited;
@user@
mod user;
@onmain@
fn main() -> u8 @main@ { user::all() }'
templates[macros.rt]='@ongive@
macro_rules! give { () => { @give@ } }
pub(crate) use give;
@onmake@
macro_rules! make { ($name:ident) => { @mark@ pub fn $name() -> u8 { @make@ } }; }
pub(crate) use make;
macro_rules! hand { ($it:expr) => { $it }; }
pub(crate) use hand;'
templates[edited.rt]='@file@
pub mod child;
@import@
@onread@
pub @trait@ trait Read {
    @read@ fn read(&self) -> u8 @promise@;
    fn more(&self) -> u8 { @more@ }
}
@onplain@
pub @plainfn@ fn plain(x: @plainty@) -> u8 @clause@ { @plain@ }
@oninner@
pub mod inner {
    @ininner@
    pub fn get() -> u8 { @inner@ }
}
@oncalls@
pub fn calls() -> u8 { @calls@ }
#[derive(Clone, Copy)]
pub struct Pair { @fields@ }
impl Pair {
    pub fn new() -> Pair { @pair@ }
    pub fn sum(&self) -> u8 { @sum@ }
}
@added@'
templates[edited/child.rt]='@file@
pub fn get() -> u8 { @get@ }'
templates[user.rt]='@file@
use crate::edited::{Pair, Read, calls, child, inner, plain};
use crate::macros::give;
#[derive(Clone, Copy)]
struct Bytes(u8);
@implread@ impl Read for Bytes { @fnread@ fn read(&self) -> u8 { @selfread@ } }
@implbelow@ impl low::Below for Bytes { @fnbelow@ fn below(&self) -> u8 { self.0 } }
crate::macros::make!(made);
@onall@
pub fn all() -> u8 { traits() + functions() + give!() + made() }
fn traits() -> u8 { Bytes(1).more() + @callread@ + @callbelow@ + low::Below::more_below(&Bytes(1)) }
fn functions() -> u8 { calls() + @callplain@ + child::get() + inner::get() + Pair::new().sum() }'

status() {
    [[ -f $1 ]] || { echo none; return; }
    "./$1" && echo 0 || echo $?
}

chosen=()
for index in "${!slots[@]}"; do chosen[index]=0; done

# The alternative of a slot that stands in its file now.
at() {
    local parts
    IFS='~' read -ra parts <<< "${slots[$1]}~"
    printf '%s' "${parts[2 + ${chosen[$1]}]:-}"
}

write() {
    local text=${templates[$1]} index file mark rest
    for index in "${!slots[@]}"; do
        IFS='~' read -r file mark rest <<< "${slots[index]}"
        [[ $file == "$1" ]] || continue
        text=${text/"@$mark@"/"$(at "$index")"}
    done
    printf '// too quick: %s;\n%s\n' "$version" "$text" > "$1"
}

start() {
    coproc "$rattle" build --unproved --incremental --output app "${crates[@]}" 2>> errors
    server=$COPROC_PID
}

stop() {
    local input=${COPROC[1]}
    exec {input}>&-
    wait "$server" || echo "the session ended with $?"
}

count=0 good=0 reds=0 what=start
expect() {
    read -r -t 60 answer <&"${COPROC[0]}" || answer=silent
    "$rattle" build --unproved --output fresh "${crates[@]}" 2> fresh.errors && fresh=ok || fresh=failed
    session="$answer $(status app)" truth="$fresh $(status fresh)"
    count=$((count + 1))
    [[ $fresh != ok ]] || good=$((good + 1))
    if [[ $session != "$truth" ]] || ! cmp -s fresh.errors errors; then
        reds=$((reds + 1))
        echo "RED edit $count, $what: fresh says $truth, and the session $session"
        diff fresh.errors errors > other || head -8 other
        echo "  with$(for index in "${!slots[@]}"; do [[ ${chosen[index]} == 0 ]] || echo " | ${slots[index]%%~*} $(at "$index")"; done | tr '\n' ' ')"
        stop
        : > errors
        start
        read -r -t 60 answer <&"${COPROC[0]}" || echo "no new session"
    fi
    : > errors
}

# Picks a slot and what stands there next. With many changes at once hardly a state would build, so then one goes back.
pick() {
    local changed=() index parts
    for index in "${!slots[@]}"; do [[ ${chosen[index]} == 0 ]] || changed+=("$index"); done
    if ((${#changed[@]} > 3 || (${#changed[@]} > 0 && RANDOM % 5 < 2))); then
        slot=${changed[RANDOM % ${#changed[@]}]}
        chosen[slot]=0
    else
        slot=$((RANDOM % ${#slots[@]}))
        IFS='~' read -ra parts <<< "${slots[slot]}~"
        # The last part may be empty, and `read` drops it.
        local rest=${slots[slot]//[^\~]/}
        chosen[slot]=$((RANDOM % (${#rest} - 1)))
    fi
    file=${slots[slot]%%~*}
    what+=" $file ${slots[slot]#*~}"
    what=${what%%~*}"=$(at "$slot")"
}

for file in "${!templates[@]}"; do write "$file"; done
start
expect
began=$(date +%s%N)
while ((count <= edits && reds < 12)); do
    what=
    pick
    first=$file
    if ((RANDOM % 4 == 0)); then
        what+=' AND'
        pick
        write "$first"
    fi
    write "$file"
    echo >&"${COPROC[1]}"
    expect
done
stop
echo "$reds of $count differ, $good of them build, $((($(date +%s%N) - began) / 1000000 / count)) ms each"
