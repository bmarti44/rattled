#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# On a Mac use ../../targets/aarch64-macos/tests/shell.sh for Homebrew Bash and the GNU tools, including sed.

# Checks a dev build with `--disk-cache=on`, which takes each crate that hasn't changed from the user's cache. After each
# edit it has to give the program, the messages and the files that a build with an empty cache gives. What it prints and
# the bytes of its program have to be those of a build without a cache. Each case says how often the build may run, and which
# crates it writes: a second run, or a crate that is made for nothing, would hide what the case looks for.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
core=$(realpath -s "$(dirname "$0")/../../library/core/core")
mkdir -p "$1"
cd "$1"
for kind in rti rtc rtg rts; do cp "$core.$kind" "core.$kind"; done
unset XDG_CACHE_HOME XDG_STATE_HOME
crates=kept/.cache/rattled/crates
here=kept/.local/state/rattled/here
mkdir kept
options=() given=(core=core.rti) threads=4 title= failures=0

# It goes on after a failure, so that one run shows more of them.
fail() {
    echo "in the case '$title' with $threads threads: $*"
    for it in with fresh without; do
        [[ ! -f $it.status ]] || { echo "== $it ended with $(< $it.status) and said:"; cat $it.said; }
    done
    failures=$((failures + 1))
    [[ $failures -lt 10 ]] || exit 1
}
# Any other command that fails ends the test there. A trap for `ERR` would say nothing about one in a function.
trap 'echo "it ended in the case '"'\$title'"', with the status $?"' EXIT

# What stands in the sources, by crate and place. `low.path` is the file of a module, `order` has the crates of the
# command line, and `mistake` the one that has a mistake.
declare -A at=(
    [low.private]=2 [low.inline]=1 [low.generic]=2 [low.field]=second [low.text]=5 [low.more]=
    [low.part]=1 [low.path]=part.rt
    [mid.private]=5 [mid.generic]=2 [mid.names]=core,low [mid.more]=
    [up.private]=3 [up.names]=core,mid [up.more]=
    [side.private]=4 [side.more]= [app.private]=1 [app.names]=core,low,mid,up [app.main]=main [app.more]=
    [order]='low mid up app' [start]=app [mistake]=
)

# The files are written anew each time, so only what they say can tell what has changed.
sources() {
    local allowed='#![allow(unproved_code)]'
    cat > low.rt << END
$allowed
mod part;
#[derive(Drop)]
pub struct Pair { pub first: u8, pub ${at[low.field]}: u8 }
pub trait Shape { fn area(&self) -> u8; }
pub static SIDES: [u8; 3] = [2, 3, 4];
fn private(n: u8) -> u8 { n / ${at[low.private]} }
pub fn plain(n: u8) -> u8 { private(n) + SIDES[1] + part::piece() }
#[inline]
pub fn small(n: u8) -> u8 { plain(n) % 9 + ${at[low.inline]} }
pub fn often<T: Copy, F: Fn(T) -> T + Drop>(f: F, first: T) -> T {
    let (mut it, mut n) = (first, 0u8);
    while n < ${at[low.generic]} { it = f(it); n += 1; }
    it
}
pub fn measured(it: &dyn Shape) -> u8 { it.area() }
pub fn sum(it: &Pair) -> u8 { it.first + it.${at[low.field]} }
pub fn read() -> u8 { include_str!("low.txt").as_bytes()[0] % 10 }
${at[low.more]}
END
    echo "pub fn piece() -> u8 { ${at[low.part]} }" > "${at[low.path]}"
    echo "${at[low.text]}" > low.txt
    cat > mid.rt << END
$allowed
#[derive(Drop)]
pub struct Square(pub u8);
impl low::Shape for Square { fn area(&self) -> u8 { self.0 * self.0 } }
fn hidden(n: u8) -> u8 { n % ${at[mid.private]} }
pub fn both(n: u8) -> u8 { low::often(low::small, hidden(n)) + low::measured(&Square(2)) }
pub fn mapped<T: Copy>(it: T) -> T { low::often(|it| it, low::often(|it| it, it)) }
pub fn counted<T: Copy>(_it: T) -> u8 { ${at[mid.generic]} }
pub fn pair(n: u8) -> low::Pair { low::Pair { first: n, ${at[low.field]}: 1 } }
${at[mid.more]}
END
    cat > up.rt << END
$allowed
fn own(n: u8) -> u8 { n % ${at[up.private]} }
pub fn over(n: u8) -> u8 { mid::mapped(mid::both(own(n))) + mid::counted(n) }
pub fn wide(n: u16) -> u16 { mid::mapped(n) }
${at[up.more]}
END
    cat > side.rt << END
$allowed
pub fn aside(n: u8) -> u8 { low::often(|it| (it + ${at[side.private]}) % 8, n) }
${at[side.more]}
END
    cat > app.rt << END
$allowed
#[derive(Drop)]
struct Line;
impl low::Shape for Line { fn area(&self) -> u8 { ${at[app.private]} } }
fn ${at[app.main]}() -> u8 {
    let first = mid::mapped(up::over(6)) + low::often(low::small, 2) + low::measured(&Line);
    first + low::sum(&mid::pair(2)) + low::read()
    $(if [[ ${at[app.names]} == *side* ]]; then echo '+ side::aside(3)'; fi)
    $(if [[ ${at[app.names]} == *outer* ]]; then echo '+ outer::outside(1) + outer::open_to_all(7u8)'; fi)
}
${at[app.more]}
END
    if [[ -n ${at[mistake]} ]]; then echo 'fn wrong() -> u8 { "" }' >> "${at[mistake]}.rt"; fi
}

# The command line's words for the sources.
words() {
    local name
    for name in ${at[order]}; do
        case $name in
            low) echo low=low.rt,core ;;
            mid) echo "mid=mid.rt,${at[mid.names]}" ;;
            up) echo "up=up.rt,${at[up.names]}" ;;
            side) echo side=side.rt,core,low ;;
            bare) echo bare=bare.rt,low ;;
            alone) echo alone=alone.rt,core ;;
            app) echo "app=app.rt,${at[app.names]}" ;;
        esac
    done
}

# copy_compiler PATH: put the compiler and what it loads at an absolute path.
copy_compiler() {
    local program=$rattle
    if [[ $(uname) == Darwin ]]; then
        # Under Bazel this can be the script from //:bootstrapped. Copy the two files it starts.
        if [[ $(head -c 2 "$program") == '#!' ]]; then
            program=$(sed -n 's/^exec "\(.*\)" "\$@"$/\1/p' "$program")
        fi
        cp -L "${program%/*}/rattle.dylib" "${1%/*}/"
    fi
    cp -L "$program" "$1"
}

# run HOME OUTPUT OPTION..: leaves the program in OUTPUT, and beside it what the build said and its status. HOME can be `none`.
# On a Mac, a program holds the last part of the path that it was made for. So that is the same for all of them.
run() {
    local output=$2 made=$2.made name=${program_name:-program} home=(env HOME="$PWD/$1") status=0
    [[ $1 != none ]] || home=(env -u HOME)
    rm -rf "$output" "$made"
    mkdir "$made"
    "${home[@]}" "$rattle" build --unproved --threads $threads "${@:3}" "${options[@]}" --crate-name ${at[start]} \
        --output "$made/$name" "${given[@]}" $(words) 2> "$output.said" || status=$?
    [[ ! -f $made/$name ]] || mv "$made/$name" "$output"
    rmdir "$made" || fail 'it leaves something beside its program'
    echo $status > "$output.status"
}

# A writer can be stuck opening a FIFO if the build failed before reading it. Keep that wait inside a child.
wait_for_writer() {
    local writer=$1 reader=$2 turn ended=0
    for ((turn = 0; turn < 600; turn++)); do
        if ! kill -0 "$writer" 2> /dev/null; then
            wait "$writer"
            return
        fi
        # Once the reader has ended, allow the writer to finish its copies and exit.
        if ! kill -0 "$reader" 2> /dev/null; then
            ended=$((ended + 1))
            [[ $ended -le 20 ]] || break
        fi
        sleep 0.1
    done
    kill -KILL "$writer" 2> /dev/null || true
    kill -KILL "$reader" 2> /dev/null || true
    wait "$writer" || true
    wait "$reader" || true
    echo "the build did not read the pipe in the case '$title'"
    exit 1
}

# Waits for the builds that go on in the background. A failure isn't counted there, so this looks for what they left.
all_end() {
    wait
    ! compgen -G '*.made' > /dev/null || fail 'a build in the background leaves something beside its program'
}

# How often a build ran, by what it said.
runs() {
    awk '/this build ran/ { extra += /this build ran three times/ ? 2 : 1 } END { print 1 + extra }' "$1.said"
}

# What a build said, but for that.
said() {
    grep -v 'this build ran' "$1.said" || true
}

# What a program does.
does() {
    local status=0
    [[ -f $1 ]] || { echo nothing; return; }
    "./$1" || status=$?
    echo $status
}

lists() {
    local list
    for list in "$1"/.cache/rattled/crates/*/list; do [[ ! -f $list ]] || echo "$list"; done
}

# The files that each list names now, for `written`.
stems() {
    local list
    lists kept | while read -r list; do echo "$(head -c 16 "$list") $list"; done | sort
}

# The crates whose files the last build has written, by the path of their source in the list.
written() {
    local list name
    comm -13 before after | while read -r _ list; do
        for name in low mid up side app; do if grep -qaF "$name.rt" "$list"; then echo $name; fi; done
    done | sort | xargs
}

# All files of crates but their lists.
files() {
    printf '%s\n' $crates/*/*.*
}

# Keep the same key and root path for the empty-cache build. They are part of the drafts' input sums.
fresh_build() {
    rm -rf empty
    mkdir empty
    mv kept/.cache previous
    run kept fresh --disk-cache=on
    mv kept/.cache empty/.cache
    mv previous kept/.cache
}

# Every current interface must equal the fresh one. Compare the whole payload whenever this build wrote it.
# An older payload may have drafts for callers or roots that are no longer present.
contents() {
    local list other first second
    for list in $(lists empty); do
        other=kept/${list#empty/}
        [[ -f $other ]] || { fail "the cache has no list for $list"; continue; }
        first=${list%list}$(head -c 16 "$list")
        second=${other%list}$(head -c 16 "$other")
        cmp "$first.rti" "$second.rti" || fail "the type interface differs at $other"
        cmp "$first.rtc" "$second.rtc" || fail "the codegen interface differs at $other"
        if ! grep -qxF "${second##*/} $other" before; then
            cmp "$first.rtb" "$second.rtb" || fail "the new bodies or drafts differ at $other"
        fi
    done
}

# check RUNS CRATE..: builds after an edit. `any` stands for whichever crates the build writes.
check() {
    local times=$1 expected=${*:2} found
    sources
    stems > before
    run kept with --disk-cache=on
    stems > after
    fresh_build
    run empty without --disk-cache=off

    found=$(runs with)
    [[ $found == "$times" ]] || fail "it ran $found times, and not $times"
    found=$(written)
    [[ $expected == any || $found == "$expected" ]] || fail "it wrote '$found', and not '$expected'"
    [[ $(< with.status) == "$(< without.status)" && $(< with.status) == "$(< fresh.status)" ]] || fail 'the three end differently'
    diff <(said with) <(said without) || fail 'it says something else than without a cache'
    [[ $(does with) == "$(does without)" ]] || fail "its program gives $(does with), and without a cache $(does without)"

    diff <(said with) <(said fresh) || fail 'it says something else than with an empty cache'
    if [[ -f with || -f fresh || -f without ]]; then
        cmp with without || fail 'it gives another program than without a cache'
        cmp with fresh || fail 'it gives another program than with an empty cache'
    fi
    if [[ $times == 1 && -f with ]]; then
        contents
    fi
}

# Separate object files do not represent a joined program. Check all the single steps twice, byte by byte,
# and use the independently linked program as a second oracle for the result.
steps() {
    single_steps
    rm -rf first_steps
    mv single first_steps
    single_steps
    diff -r first_steps single || fail 'the single steps differ'
    if [[ -f with ]]; then
        [[ $(does single/program) == "$(does with)" ]] || fail 'the single steps give another result'
    fi
}

single_steps() {
    local word name path names below exports crate options objects kind
    declare -A under=()
    rm -rf single
    mkdir single
    exports=() objects=()
    for word in "${given[@]}"; do
        name=${word%%=*}
        for kind in rti rtc rtg rts; do cp "$name.$kind" "single/$name.$kind"; done
        exports+=("single/$name.rtg") objects+=("single/$name.rts")
    done
    for word in $(words); do
        name=${word%%=*} names=${word#*,} path=${word#*=}
        path=${path%%,*} below=() options=(--crate-name "$name")
        for crate in $(tr , '\n' <<< "$names" | sort | awk '{ print ($1 == "core" || $1 == "outer") ? 0 : 1, $1 }' | sort | cut -d ' ' -f 2); do
            options+=(--interface "single/$crate.rti" --codegen-interface "single/$crate.rtc")
            [[ $crate == core || $crate == outer ]] || below+=("$crate" ${under[$crate]})
        done
        under[$name]=$(printf '%s\n' "${below[@]}" | sort -u | xargs)
        "$rattle" interface "${options[@]}" --output "single/$name.rti" --codegen-output "single/$name.rtc" "$path"
        "$rattle" bodies "${options[@]}" --output "single/$name.rtb" --export-output "single/$name.rtg" "$path"
        "$rattle" object --crate-name "$name" --output "single/$name.rts" "single/$name.rtb" "${exports[@]}" \
            $(for crate in ${at[order]}; do if [[ " ${under[$name]} " == *" $crate "* ]]; then echo "single/$crate.rtg"; fi; done)
        objects+=("single/$name.rts")
    done
    [[ -f with ]] || return 0
    "$rattle" link --unproved --crate-name app --output single/program "${objects[@]}"
}

# expect_line TEXT PROGRAM: a build that can't use the cache or write to it. It says so in one line, and still gives this
# program.
expect_line() {
    local text=$1
    sources
    run kept with --disk-cache=on
    [[ $(runs with) == 1 && $(grep -c "$text" with.said) == 1 ]] || fail "it doesn't say '$text' once"
    diff <(grep -v "$text" with.said) <(said without) || fail 'it says something else too'
    cmp with "$2" || fail "its program isn't the same as '$2'"
}

# Only the fresh build has just one version of mid after edits to the graph.
fresh_mid() {
    local crates=empty/.cache/rattled/crates
    file_of mid "$1"
}

# What can come of an edit, in one crate alone or in those above it too.
edits() {
    local found first=$rattle kind status
    title='all is new'; check 1 app low mid up
    steps
    title='nothing changed'; check 1
    title="a function's body"; at[low.private]=3; check 1 low
    title='an inline body'; at[low.inline]=2; check 1 low
    title='a generic body two crates below'; at[low.generic]=3; check 1 low
    title="a field's name"; at[low.field]=other; check 1 app low mid up
    title="a module's file"; at[low.part]=2; check 1 low
    title='an included file'; at[low.text]=6; check 1 low
    title="a function's body in the middle"; at[mid.private]=4; check 1 mid
    title='a generic body in the middle'; at[mid.generic]=3; check 1 mid
    title='the body below main'; at[app.private]=2; check 1 app
    steps
    title='a comment, which moves all lines'; at[low.more]='// more'; check 1 low
    title='two edits of one length'
    at[low.private]=4; check 1 low
    at[low.private]=5; check 1 low
    title='an older text'; at[low.private]=4; check 1 low
    found=$(ls "$(dirname "$(list_of low)")" | wc -l)
    [[ $found == 7 ]] || fail "it keeps $found files of a crate, and not a list and those of two builds"
    title='two crates at once'; at[low.private]=2 at[up.private]=2; check 1 low up
    title='a body, and a generic body above it'; at[low.private]=3 at[mid.generic]=2; check 1 low mid

    title='a crate that nothing names'; at[order]='low mid up side app'; check 1 side
    title='and that one above then names'; at[app.names]=core,low,mid,up,side; check 1 app side
    title='others in the order of the command line'; at[order]='low side mid up app'; check 1 app
    # Only mid and up gain a dependency. No item of side appears in mid's interfaces, and app already names side.
    for kind in rti rtc; do cp "$(fresh_mid "$kind")" "mid.before.$kind"; done
    title='a dependency more'; at[mid.names]=core,low,side; check 1 mid up
    for kind in rti rtc; do
        cmp "mid.before.$kind" "$(fresh_mid "$kind")" || fail "naming side changed mid.$kind"
    done
    title='the dependency gone again'; at[mid.names]=core,low; check 1
    title='the first order again'; at[order]='low mid up side app'; check 1
    title='others in the order of a word'; at[mid.names]=low,core; check 1
    # Now every caller of mid also names low. The joined build can omit low::Pair from mid's interface,
    # so even app, which names the same crates as before, has to see that change.
    for kind in rti rtc; do cp "$(fresh_mid "$kind")" "mid.before.$kind"; done
    title='a dependency shared by all callers'; at[up.names]=core,low,mid; check 1 app mid up
    for kind in rti rtc; do
        status=0
        cmp -s "mid.before.$kind" "$(fresh_mid "$kind")" || status=$?
        [[ $status == 1 ]] || fail "expected a change to mid.$kind, cmp ended with $status"
    done
    check 1
    steps
    title='the same names in another folder'
    mkdir there
    cp *.rt core.* low.txt there
    echo 9 > there/low.txt
    (
        cd there
        for it in on off; do
            HOME=$PWD/../kept "$rattle" build --unproved --disk-cache=$it --crate-name app --output $it core=core.rti $(words) 2> said
        done
        [[ $(does on) == "$(does off)" && $(does on) != "$(does ../with)" ]]
    ) || fail 'a build in another folder gives another program'
    check 1
    title='all of that undone'
    at[order]='low mid up app' at[app.names]=core,low,mid,up at[up.names]=core,mid
    check 1

    title='another crate that has a main'
    at[up.more]='fn main() -> u8 { own(5) }'
    check 1 up
    at[start]=up
    check 1
    at[start]=app at[up.more]=
    check 1 up

    title='another option'; options=(--fuel 5); check 1 app low mid up
    title='the same option in one word'; options=(--fuel=5); check 1 app low mid up
    title='the earlier spelling'; options=(--fuel 5); check 1
    title='an option that changes no code'; options=(--notes); check 1
    diff with.said fresh.said || fail 'it gives different notes on a cache hit'
    if [[ $(uname -m) == a*64 ]]; then
        [[ $(grep -c 'this target has no quick generator' with.said) == 1 ]] || fail 'it should say once why it uses the baseline generator'
    fi
    options=()
    title='another path to the compiler'
    mkdir copy
    copy_compiler "$PWD/copy/other_compiler"
    rattle=$PWD/copy/other_compiler
    check 1 app low mid up
    if [[ $(uname) == Darwin ]]; then
        title='only the library beside the compiler was replaced'
        check 1
        cp copy/rattle.dylib copy/other.dylib
        mv -f copy/other.dylib copy/rattle.dylib
        check 1 app low mid up
    fi
    rattle=$first
    check 1
}

# A build with a mistake keeps nothing, and says the first one in the order of the command line.
mistakes() {
    local crate more affected
    for crate in low mid up app; do
        title="a mistake in $crate"; at[mistake]=$crate; check 1
    done
    title='the mistake is gone'; at[mistake]=; check 1
    title='a mistake above an edit'; at[mistake]=up at[low.private]=6; check 1
    title='the mistake is gone, and the edit is there'; at[mistake]=; check 1 low
    title='two mistakes'
    at[mistake]=app at[low.generic]=4 at[mid.more]='fn also_wrong() -> u8 { "" }'; check 1
    grep -q also_wrong with.said || fail 'the first mistake is that of mid'
    at[mistake]= at[mid.more]=; check 1 low

    # Only the interface of a crate that others name is checked before its bodies, so there the second mistake waits.
    at[order]='low mid up side app'
    for crate in low side app; do
        title="mistakes in a constant function and in another of $crate"
        more=${at[$crate.more]}
        at[$crate.more]=$more$'\n''const fn early() -> u8 { "" } fn late() -> u8 { "" }'
        check 1
        [[ $crate == low || $(grep -c 'expected `u8`' with.said) == 2 ]] || fail 'it should say both'
        at[$crate.more]=$more
    done
    title='those mistakes are gone'; at[order]='low mid up app'; check 1

    title='a missing module'; rm part.rt; at[low.path]=/dev/null; check 1
    title='the module in its other place'; mkdir part; at[low.path]=part/mod.rs; check 1 low
    title='both files of the module'; echo 'pub fn piece() -> u8 { 7 }' > part.rt; check 1 any
    title='the module where it was'; rm -r part; at[low.path]=part.rt; check 1 low
    title="a plain file with the name of the module's folder"; echo x > part; check 1; rm part
    if [[ $(id -u) != 0 ]]; then
        title='a module that nobody may read'; chmod 000 part.rt; at[low.path]=/dev/null; check 1
        title='one that can be read again'; chmod 644 part.rt; at[low.path]=part.rt; check 1
    else
        echo 'left out: a module that nobody may read, since root may read any'
    fi
    title='no main'; at[app.main]=other; check 2 app
    title='main is there again'; at[app.main]=main; check 1 app

    # Only the backend refuses this function, and neither joined build should ever reach it.
    for crate in low mid up; do
        title="a function in $crate that can't be compiled"
        at[$crate.more]='pub fn large(n: usize) -> u8 { let all = [[1u8; 1 << 40]; 1 << 30]; all[n][n] }'
        case $crate in
            low) affected='app low mid up' ;;
            mid) affected='app mid up' ;;
            up) affected='app up' ;;
        esac
        check 1 $affected
        [[ $(< with.status) == 0 ]] || fail 'the build reached the unused function'
        check 1
        title="the function in $crate is gone"; at[$crate.more]=; check 1 $affected
    done
}

# What the command line gives as built counts as below every crate, also if only the one with `main` names it.
others() {
    local reader
    local first second names=${at[app.names]}
    # library CRATE BELOW..: makes its files by the single steps.
    library() {
        local it below=(--crate-name "$1") exports=()
        for it in "${@:2}"; do
            below+=(--interface $it.rti --codegen-interface $it.rtc) exports+=($it.rtg)
        done
        "$rattle" interface "${below[@]}" --output $1.rti --codegen-output $1.rtc $1.rt
        "$rattle" bodies "${below[@]}" --output $1.rtb --export-output $1.rtg $1.rt
        "$rattle" object --crate-name $1 --output $1.rts $1.rtb "${exports[@]}"
    }
    outer() {
        cat > outer.rt << END
#![allow(unproved_code)]
$3
fn behind(n: u8) -> u8 { n + $1 }
pub fn outside(n: u8) -> u8 { behind(n) }
pub fn open_to_all<T: Copy>(_it: T) -> u8 { $2 }
END
        library outer core
    }
    outer 1 1 ''
    given=(core=core.rti outer=outer.rti,core)
    # No source asks for outer yet. The objects and exports are ordinary files, but an attempt to
    # open either interface would wait for a writer that never comes.
    title='a helper under memory pressure with a crate that supplies only code'
    sources
    mv outer.rti outer.saved-types
    mv outer.rtc outer.saved-layouts
    mkfifo outer.rti outer.rtc
    mkdir -p code-only
    HOME=$PWD/code-only python3 - "$rattle" "${given[@]}" $(words) <<'END'
import os, select, subprocess, sys

_, compiler, *crates = sys.argv
for cache in ("off", "on", "auto"):
    command = [compiler, "build", "--unproved", "--watch", "--threads=1", "--disk-cache=" + cache,
               "--session-memory=1", "--crate-name", "app", "--output", "only-code", *crates]
    child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, start_new_session=True)
    try:
        if not select.select([child.stdout], [], [], 60)[0] or child.stdout.readline() != b"ok\n":
            raise SystemExit(f"no answer with unused interfaces and disk cache {cache}")
        if not os.access("only-code", os.X_OK):
            raise SystemExit(f"no executable with disk cache {cache}")
    finally:
        if child.poll() is None:
            os.killpg(child.pid, 9)
        child.wait()
END
    mv -f outer.saved-types outer.rti
    mv -f outer.saved-layouts outer.rtc
    rm -f only-code

    # The pipe stays there after the sole writer has left. Neither a look for edits nor a
    # cache lookup can ask for a second writer, and the next look must notice the replacement.
    title='one writer for a built object or export in a session'
    HOME=$PWD/code-only python3 - "$rattle" "${given[@]}" $(words) <<'END'
import glob, os, select, shutil, subprocess, sys

_, compiler, *crates = sys.argv

def session(path, mode, way="--watch"):
    command = [compiler, "build", "--unproved", way, "--threads=1",
               *mode, "--crate-name", "app", "--output", "only-code", *crates]
    os.rename(path, "saved")
    writer = child = None
    try:
        os.mkfifo(path)
        # A failed open also needs a stable answer. Some test users can read the pipe anyway.
        if way == "--watch":
            os.chmod(path, 0)
        refused = not os.access(path, os.R_OK)
        child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 bufsize=0, start_new_session=True)

        def expect(answer):
            if not select.select([child.stdout], [], [], 60)[0] or child.stdout.readline() != answer:
                raise SystemExit(f"expected {answer!r} for {path} with {way} and {mode}")
            if os.access("only-code", os.X_OK) != (answer == b"ok\n"):
                raise SystemExit("the answer disagrees with the program left behind")

        if refused:
            expect(b"failed\n")
            if select.select([child.stdout], [], [], 0.3)[0]:
                raise SystemExit("the unreadable pipe triggered a second answer")
        os.chmod(path, 0o600)
        # Give the reader time to inspect the descriptor before the write changes its times.
        def send():
            return subprocess.Popen(["sh", "-c", 'exec 3>"$1"; sleep 0.1; exec cat saved >&3', "send", path])

        for turn in range(2 if way == "--incremental" else 1):
            if turn:
                child.stdin.write(b"\n")
            writer = send()
            if writer.wait(timeout=60) != 0:
                raise SystemExit(f"could not send {path} with {way} and {mode}")
            expect(b"ok\n")
            if select.select([child.stdout], [], [], 0.3)[0]:
                raise SystemExit("the writer left and the session answered again")
        if way == "--incremental":
            if not mode:
                # At the default memory limit, only the pipe caused the switch. The
                # next request can use the cache once the file is regular again.
                lists = os.path.expanduser("~/.cache/rattled/crates/*/list")
                if glob.glob(lists):
                    raise SystemExit("auto saved a crate while reading a pipe")
                shutil.copyfile("saved", "regular")
                os.replace("regular", path)
                child.stdin.write(b"\n")
                expect(b"ok\n")
                if not glob.glob(lists):
                    raise SystemExit("auto failed to cache a later build with regular files")
            out, _ = child.communicate(timeout=60)
            if child.returncode != 0 or out:
                raise SystemExit("the session failed or answered again on EOF")
            return
        open("empty-file", "wb").close()
        os.replace("empty-file", path)
        expect(b"failed\n")
        os.symlink("saved", "valid-file")
        os.replace("valid-file", path)
        expect(b"ok\n")
    finally:
        if child is not None and child.poll() is None:
            try:
                os.killpg(child.pid, 9)
            except ProcessLookupError:
                pass
            child.wait()
        if writer is not None:
            writer.kill()
            writer.wait()
        os.replace("saved", path)

for cache in ("off", "on"):
    for memory in ([], ["--session-memory=1"]):
        session("outer.rts", ["--disk-cache=" + cache, *memory])
        if cache == "on":
            session("outer.rtg", ["--disk-cache=on", *memory])
        for path in ("outer.rts", "outer.rtg"):
            session(path, ["--disk-cache=" + cache, *memory], "--incremental")
os.mkdir("auto-only")
os.environ["HOME"] = os.path.abspath("auto-only")
session("outer.rtg", [], "--incremental")
END
    rm -f only-code

    at[app.names]=core,outer,low,mid,up
    title='a crate that is given as built'; check 1 app low mid up
    steps
    title="its function's body"; outer 2 1 ''; check 1
    title='its generic body'; outer 2 2 ''; check 1 app low mid up

    # The build waits for the end of a pipe that it reads. Meanwhile the other files change, and the pipe goes. What was
    # made over the old library doesn't fit to the new one, and what is made now isn't kept.
    mkdir old new
    cp outer.rt? old
    outer 2 3 ''
    mv outer.rt? new
    for first in old new; do
        if [[ $first == old ]]; then second=new; else second=old; fi
        title="a library that changes from $first to $second while a build reads it"
        cp "$first"/outer.rt? .
        rm outer.rtg
        mkfifo outer.rtg
        sources
        stems > before
        files > had
        run kept with --disk-cache=on &
        reader=$!
        (
            exec 3> outer.rtg
            cat "$first"/outer.rtg >&3
            cp --remove-destination "$second"/outer.rt? .
        ) &
        wait_for_writer "$!" "$reader"
        all_end
        stems > after
        run empty without --disk-cache=off
        [[ $(runs with) == 2 && -z $(written) ]] || fail "it ran $(runs with) times, and wrote '$(written)'"
        cmp with without || fail 'the retry did not use the replacement library'
        [[ -z $(comm -13 had <(files)) ]] || fail "it left $(comm -13 had <(files))"
    done
    title='the library as it was'; cp --remove-destination old/outer.rt? .; check 1 app low mid up

    # The link refuses that, after the crates have left their files. Each object imports the function, as in the steps.
    title='foreign code without an image'
    outer 2 2 'unsafe extern "C" { pub safe fn getpid() -> i32; }'
    check 2 app low mid up
    grep -q getpid with.said || fail 'the link should say what is missing'
    steps

    # That is an error in a source's crate too, but no mistake in its source.
    title='a library over another one'
    echo '#![allow(unproved_code)] #[derive(Clone, Copy)] pub struct Deep(pub u8);' > deep.rt
    cat > outer.rt << 'END'
#![allow(unproved_code)]
pub fn outside(n: u8) -> u8 { n }
pub fn open_to_all<T: Copy>(_it: T) -> u8 { 1 }
pub fn made() -> deep::Deep { deep::Deep(1) }
END
    library deep core
    library outer core deep
    given=(core=core.rti deep=deep.rti,core outer=outer.rti,core,deep) at[app.names]=core,deep,outer,low,mid,up
    check 1 app low mid up
    title='only the lower one was built again'
    sed -i 's/pub u8/pub u16/' deep.rt
    library deep core
    check 2
    [[ $(grep -c 'different versions of an item\|with the same error' with.said) == 2 ]] || fail 'both runs should end in that'
    title='and now the other one'; library outer core deep; check 1 app low mid up

    # Even a hit on every source checks the versions of the built interfaces it names. The first pipe gives
    # the interface for its sum, the next for the version check. Its replacement forces exactly one retry.
    title='a built interface replaced between lookup and the version check'
    sources
    mv deep.rti saved.rti
    mkfifo deep.rti later.rti
    run kept with --disk-cache=on &
    reader=$!
    (
        exec 3> deep.rti
        cat saved.rti >&3
        mv -f later.rti deep.rti
        exec 3>&-
        exec 3> deep.rti
        mv -f saved.rti deep.rti
        cat deep.rti >&3
    ) &
    wait_for_writer "$!" "$reader"
    all_end
    run empty without --disk-cache=off
    [[ $(< with.status) == 0 && $(runs with) == 2 ]] || fail 'it missed the changed interface'
    cmp with without || fail 'it gives another program after the interface changed'

    # Even the inode and times can be the same again. Return different bytes for the
    # second read and point back at the original pipe before the reader sees EOF.
    # The retry must get the real interface, and keep nothing from the first attempt.
    title='a built interface changes and changes back between looks at its name'
    mv deep.rti saved.rti
    echo '#![allow(unproved_code)] #[derive(Clone, Copy)] pub struct Deep(pub u32);' > other.rt
    "$rattle" interface --crate-name deep --interface core.rti --codegen-interface core.rtc \
        --output other.rti --codegen-output other.rtc other.rt
    ! cmp -s saved.rti other.rti || fail 'the two interfaces should differ'
    mkfifo early later
    ln -s early deep.rti
    stems > before
    run kept with --disk-cache=on &
    reader=$!
    (
        exec 3> early
        ln -snf later deep.rti
        cat saved.rti >&3
        exec 3>&-
        exec 3> later
        ln -snf early deep.rti
        cat other.rti >&3
        exec 3>&-
        exec 3> early
        mv -f saved.rti deep.rti
        cat deep.rti >&3
    ) &
    wait_for_writer "$!" "$reader"
    all_end
    stems > after
    [[ $(< with.status) == 0 && $(runs with) == 2 && -z $(written) ]] || fail 'it reused or kept the wrong version'
    grep -qF 'the interfaces at deep changed during the build' with.said || fail 'it did not check the decoded bytes'
    run empty without --disk-cache=off
    cmp with without || fail 'it kept the program from the wrong interface'
    rm early later other.rt other.rti other.rtc

    # The saver needs no code of a dependency. The program is already running, so no
    # version check at link time can catch a temporary replacement of its interfaces.
    title='a save sees different interfaces after summing a built crate'
    (
        mkdir checking
        cd checking
        cp ../core.rt? .
        mkdir home
        echo '#![allow(unproved_code)] pub const ANSWER: u8 = 1;' > deep.rt
        library deep core
        echo '#![allow(unproved_code)] pub const ANSWER: u8 = 2;' > other.rt
        "$rattle" interface --crate-name deep --interface core.rti --codegen-interface core.rtc \
            --output other.rti --codegen-output other.rtc other.rt
        ! cmp -s deep.rti other.rti || exit 1
        echo '#![allow(unproved_code)] pub fn answer() -> u8 { deep::ANSWER }' > chosen.rt
        echo '#![allow(unproved_code)] fn main() -> u8 { chosen::answer() }' > app.rt
        local inputs=(core=core.rti deep=deep.rti,core chosen=chosen.rt,core,deep app=app.rt,core,deep,chosen)
        local compiler
        compiler=$("$rattle" build --unproved --incremental --for-session=first:probe --crate-name app --output ignored \
            "${inputs[@]}" | tr '\0' '\n' | sed -n 's/^compiler //p')
        # Prime the source lookups. The first look at chosen.rt follows the cache key
        # for deep. With one worker the next comes after the dependency was opened.
        HOME=$PWD/home "$rattle" build --unproved --threads 1 --disk-cache=on --crate-name app --output result "${inputs[@]}"
        [[ $(does result) == 1 && $(lists home | wc -l) -eq 2 ]] || exit 1
        lists home | while read -r list; do head -c 16 "$list"; done > before
        mv deep.rti initial.rti
        mv deep.rtc initial.rtc
        ln -s initial.rti deep.rti
        ln -s initial.rtc deep.rtc
        mv chosen.rt changed.rt
        echo ' ' >> changed.rt
        mkfifo chosen.rt later
        HOME=$PWD/home python3 - "$rattle" "$compiler" "${inputs[@]}" << 'PY' &
import subprocess, sys
_, compiler, name, *crates = sys.argv
command = [compiler, "build", "--unproved", "--incremental", "--threads=1", "--disk-cache=on",
           "--for-session=save:" + name, "--crate-name", "app", "--output", "ignored", *crates]
child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
try:
    status = child.wait(timeout=45)
    said, errors = child.stdout.read(), child.stderr.read()
    if status or errors or b"saved" not in said.split(b"\0") or b"closed " in said:
        raise SystemExit(f"the save did not finish: {status}, {said!r}, {errors!r}")
finally:
    child.kill()
    child.wait()
PY
        reader=$!
        (
            exec 3> chosen.rt
            ln -snf other.rti deep.rti
            ln -snf other.rtc deep.rtc
            mv -f later chosen.rt
            cat changed.rt >&3
            exec 3>&-
            exec 3> chosen.rt
            ln -snf initial.rti deep.rti
            ln -snf initial.rtc deep.rtc
            mv -f changed.rt chosen.rt
            cat chosen.rt >&3
        ) &
        wait_for_writer "$!" "$reader"
        wait "$reader"
        lists home | while read -r list; do head -c 16 "$list"; done > after
        HOME=$PWD/home "$rattle" build --unproved --disk-cache=on --crate-name app --output result "${inputs[@]}"
        local status
        status=$(does result)
        [[ $status == 1 ]] || { echo "the build over the original files returned $status instead of 1"; exit 1; }
        cmp -s before after || { echo 'the save published a crate over the temporary interfaces'; exit 1; }
    )
    rm -rf checking

    given=(core=core.rti) at[app.names]=$names
    title='without them'; check 1
}

# says_why REASON: the last build has no cache for this reason.
says_why() {
    [[ $(grep -cF "this build uses no disk cache, since $1" with.said) == 1 ]] || fail "it doesn't say once that $1"
}

# Builds that can't have a cache, and that say why.
without_cache() {
    title='a crate that names less of the library than one below it'
    echo 'pub fn through(n: u8) -> u8 { low::plain(n) }' > bare.rt
    at[order]='low mid up bare app'
    sources
    run empty without --disk-cache=off
    expect_line 'this build uses no disk cache, since `bare` depends on `low`, and names no `core`' without
    at[order]='low mid up app'
    # It ends in an error, since nothing here has the library's MIR.
    title='an optimized build'
    run kept with --disk-cache=on -O3
    says_why 'only a dev build has one'
    title='a program of one crate'
    echo '#![allow(unproved_code)] fn main() -> u8 { 7 }' > alone.rt
    at[order]=alone at[start]=alone
    run kept with --disk-cache=on
    says_why 'it has only one crate to compile'
    [[ $(does with) == 7 ]] || fail 'its program does something else'
    at[order]='low mid up app' at[start]=app
}

# Another home, one that was copied, and places that are of no use.
homes() {
    local there
    title='a copy of the home'
    mv kept first
    cp -a first kept
    check 1 app low mid up
    rm -rf kept
    title='the first home again'
    mv first kept
    check 1
    cp with plain
    title='a copy of the cache in its place'
    cp -a kept/.cache copied
    rm -rf kept/.cache
    mv copied kept/.cache
    check 1 app low mid up

    title='a key that others can read'
    chmod 644 $here
    expect_line "this build has no disk cache, since .*here isn't a key" plain
    chmod 600 $here
    title='a key that is a link'
    mv $here kept/key
    ln -s "$PWD/kept/key" $here
    expect_line "this build has no disk cache, since .*here isn't a key" plain
    rm $here
    title='a key that is cut'
    head -c 20 kept/key > $here
    chmod 600 $here
    expect_line "this build has no disk cache, since .*here isn't a key" plain
    rm $here
    mv kept/key $here
    title='the key was moved, which changes its ctime'; check 1 app low mid up

    title='a place that is no folder'
    export XDG_CACHE_HOME=/dev/null/none
    expect_line "this build has no disk cache, since it can't" plain
    title='a path that is not whole'
    export XDG_CACHE_HOME=some/folder
    check 1
    [[ ! -e some ]] || fail 'it made a folder below the current one'
    title='a place of its own'
    export XDG_CACHE_HOME=$PWD/elsewhere
    sources
    run kept with --disk-cache=on
    cmp with plain
    there=$(find elsewhere/rattled/crates -name list | wc -l)
    [[ $there == 4 ]] || fail "it has $there lists there, and not 4"
    title='the same place for another home'
    rm -rf empty
    mkdir empty
    run empty with --disk-cache=on
    cmp with plain
    there=$(find elsewhere/rattled/crates -name list | wc -l)
    [[ $there == 8 ]] || fail "both homes have $there lists there, and not 8"
    unset XDG_CACHE_HOME
    title='no home'
    run none with --disk-cache=on
    grep -q 'this build has no disk cache, since neither XDG_CACHE_HOME nor HOME is a whole path' with.said || fail 'it says no reason'
    cmp with plain

    if [[ $(id -u) != 0 ]]; then
        title='a cache that can not be written'
        chmod a-w $crates
        at[low.private]=7
        sources
        run empty plain --disk-cache=on
        expect_line "this build has no disk cache, since it can't write" plain
        chmod u+w $crates
        title='a folder in it that can not be written'
        chmod a-w $crates/*
        expect_line "this build keeps no more on the disk, since it can't write" plain
        chmod u+w $crates/*
        title='it can be written again'; check 1 low
    else
        echo 'left out: a cache that can not be written, since root can write any'
    fi
}

# le NUMBER: its eight bytes, the lowest first.
le() {
    local at
    for at in 0 8 16 24 32 40 48 56; do printf "\\x$(printf %02x $(($1 >> at & 255)))"; done
}

# sip FILE: the eight bytes of its SipHash-1-3, with the key of the home.
sip() {
    local size keys word v0 v1 v2 v3
    size=$(stat -c %s "$1")
    keys=($(printf "$(sed 's/../\\x&/g' $here)" | od -An -v -td8))
    ((v0 = keys[0] ^ 0x736f6d6570736575, v1 = keys[1] ^ 0x646f72616e646f6d))
    ((v2 = keys[0] ^ 0x6c7967656e657261, v3 = keys[1] ^ 0x7465646279746573))
    stir() {
        ((v3 ^= $1, v0 += v1, v2 += v3))
        ((v1 = (v1 << 13 | (v1 >> 51 & 0x1fff)) ^ v0, v3 = (v3 << 16 | (v3 >> 48 & 0xffff)) ^ v2))
        ((v0 = v0 << 32 | (v0 >> 32 & 0xffffffff), v2 += v1, v0 += v3))
        ((v1 = (v1 << 17 | (v1 >> 47 & 0x1ffff)) ^ v2, v3 = (v3 << 21 | (v3 >> 43 & 0x1fffff)) ^ v0))
        ((v2 = v2 << 32 | (v2 >> 32 & 0xffffffff), v0 ^= $1))
    }
    for word in $({ cat "$1"; head -c $((7 - size % 8)) /dev/zero; printf "\\x$(printf %02x $((size & 255)))"; } | od -An -v -w8 -td8); do
        stir $word
    done
    ((v2 ^= 0xff))
    stir 0; stir 0; stir 0
    le $((v0 ^ v1 ^ v2 ^ v3))
}

# mark FILE: what tells it from any other file, as the compiler makes it.
mark() {
    local found
    found=($(stat -c '%s %i %.9Z' "$1"))
    { le "${found[0]}"; le "${found[1]}"; le "${found[2]%.*}"; le "$((10#${found[2]#*.}))"; } > marked
    sip marked
}

# sign LIST: makes the list fit the files that are there now, as if a disk had damaged them without a trace.
sign() {
    local folder=${1%/list} size kind
    size=$(stat -c %s "$1")
    { head -c $((size - 32)) "$1"; for kind in rti rtc rtb; do mark "$folder/$(head -c 16 "$1").$kind"; done; } > signed
    { mark $here; le 32; printf %s "${folder##*/}"; le $((size - 8)); cat signed; } > summed
    { cat signed; sip summed; } > "$1"
}

# list_of CRATE: its list, in a cache that has each crate once.
list_of() {
    grep -laF "$1.rt" $crates/*/list
}

# file_of CRATE KIND: one of the three files that this list names.
file_of() {
    local list
    list=$(list_of "$1")
    echo "${list%list}$(head -c 16 "$list").$2"
}

flip() {
    local byte
    byte=$(od -An -tu1 -j "$2" -N 1 "$1")
    printf "\\x$(printf %02x $((byte ^ 255)))" | dd of="$1" bs=1 seek="$2" conv=notrunc status=none
}

# Files that are damaged or gone. A build finds that at once by their marks, or, if those fit, when it reads the damaged
# part. Then it runs a second time. In no case may its program be another one.
damage() {
    local crate kind list file size place times twice it
    title='a cache of its own'
    rm -rf kept/.cache
    check 1 app low mid up
    title='a list that is signed again'
    for crate in low mid up app; do sign "$(list_of $crate)"; done
    check 1

    for kind in rti rtc rtb; do
        title="a flipped byte in an .$kind"
        flip "$(file_of low $kind)" 100
        check 1 low
    done
    # Its last 49 bytes have the sums of the interfaces and the payload, its files' marks and the sum of it all.
    title='a flipped byte in a list'
    list=$(list_of mid)
    flip "$list" $(($(stat -c %s "$list") - 45))
    check 1 mid
    title='a list that is cut'; truncate -s 50 "$(list_of mid)"; check 1 mid
    title='no list'; rm "$(list_of mid)"; check 1 mid
    title='an empty folder'; rm "$(dirname "$(list_of mid)")"/*; check 1 mid
    title='no folder'; rm -r "$(dirname "$(list_of mid)")"; check 1 mid
    title='a file less'; rm "$(file_of up rtb)"; check 1 up
    # The same crates are below both, so only the name of its folder tells whose list that is.
    title='two folders that were swapped'
    at[order]='low mid side up app'
    check 1 side
    list=$(dirname "$(list_of mid)") file=$(dirname "$(list_of side)")
    mv "$list" swapped
    mv "$file" "$list"
    mv swapped "$file"
    check 1 mid side
    at[order]='low mid up app'

    # Main's crate is made anew each time, so a build reads something of all three files of `low`.
    at[app.private]=3
    sources
    rm -rf empty
    mkdir empty
    run empty fresh --disk-cache=on
    run empty without --disk-cache=off
    for kind in rti rtc rtb; do
        twice=0
        for place in 0 1 3 6 9 13 20 27 35 44 52 61 70 78 86 93 97 99 100; do
            title="a damaged .$kind at $place of 100"
            rm -rf kept/.cache
            at[app.private]=1
            sources
            run kept with --disk-cache=on
            at[app.private]=3
            sources
            file=$(file_of low $kind)
            size=$(stat -c %s "$file")
            if [[ $place == 100 ]]; then truncate -s $((size - 1)) "$file"; else flip "$file" $((size * place / 100)); fi
            sign "$(list_of low)"
            run kept with --disk-cache=on
            times=$(runs with)
            cmp with fresh || fail 'damage changes the program from what an empty cache gives'
            cmp with without || fail 'damage changes the program from what no cache gives'
            [[ $(does with) == "$(does without)" ]] || fail 'it does something else than without a cache'
            if [[ $times == 2 ]]; then
                twice=$((twice + 1))
                [[ -z $(lists kept) ]] || fail 'the lists of a build that ran twice are still there'
            elif [[ $times != 1 ]]; then
                fail "it ran $times times"
            fi
            diff <(said with) <(said without) || fail 'damage shows as something else'
        done
        echo "of 19 kinds of damage in an .$kind, $twice made the build run twice"
        ((twice == 19)) || fail "only $twice made it run twice"
    done
    # The files of the build before are whole, but they don't fit to the rest any more.
    for kind in rtb; do
        title="an older .$kind"
        rm -rf kept/.cache
        for it in 2 3; do
            at[low.generic]=$it
            sources
            run kept with --disk-cache=on
        done
        list=$(list_of low)
        cp "${list%list}$(head -c 32 "$list" | tail -c 16).$kind" "$(file_of low $kind)"
        sign "$list"
        at[app.private]=$((${at[app.private]} + 1))
        sources
        run kept with --disk-cache=on
        rm -rf empty
        mkdir empty
        run empty fresh --disk-cache=on
        run empty without --disk-cache=off
        [[ $(runs with) == 2 ]] || fail 'it took a file that fits to nothing'
        cmp with fresh || fail 'an older file changes the program from what an empty cache gives'
        cmp with without || fail 'an older file changes the program from what no cache gives'
        [[ $(does with) == "$(does without)" ]] || fail 'it does something else than without a cache'
    done
    title='after the damage'; rm -rf kept/.cache; check 1 app low mid up
}

# Notes come once, also if the first run had them too.
notes() {
    local previous=${at[app.private]}
    title='a note'
    at[low.more]='pub fn deep<T: Copy>(n: u8, it: T) -> u8 { if n == 0 { 0 } else { deep(n - 1, (it, it)) } }
pub fn dive(n: u8) -> u8 { deep(n, n) }'
    # The joined build must reach the function too, so all three builds have its note.
    at[app.private]='low::dive(1)' options=(--notes)
    sources
    rm -rf kept/.cache
    run kept with --disk-cache=on
    cp with.said first.said
    [[ $(grep -c 'low::deep' with.said) -gt 0 ]] || fail 'there is no note to look for'
    run kept with --disk-cache=on
    diff first.said with.said || fail 'a crate that was taken from the cache has other notes'
    title='a note and damaged bodies'
    flip "$(file_of low rtb)" 0
    sign "$(list_of low)"
    run kept with --disk-cache=on
    run kept without --disk-cache=off
    [[ $(runs with) == 2 ]] || fail 'the damage was not seen'
    cmp with without || fail 'the program changed on a retry with notes'
    diff <(said with) first.said || fail 'on a retry its notes differ from those with an empty cache'
    diff <(said with) <(said without) || fail 'the notes of the first run are there too'
    options=() at[low.more]= at[app.private]=$previous
}

# Several builds of the same crates at once, each to a path of its own.
at_once() {
    local turn it
    for turn in 1 2 3 4; do
        title="four builds at once, turn $turn"
        at[low.generic]=$((turn + 1)) at[app.private]=$turn
        sources
        rm -rf empty
        mkdir empty
        run empty fresh --disk-cache=on
        for it in 1 2 3 4; do run kept with$it --disk-cache=on & done
        all_end
        run empty without --disk-cache=off
        for it in 1 2 3 4; do
            [[ $(< with$it.status) == 0 ]] || { cat with$it.said; fail 'one of them failed'; }
            [[ $(runs with$it) -le 2 ]] || fail 'one of them ran more than twice'
            cmp with$it fresh || fail 'one of them gave another program'
            [[ $(does with$it) == "$(does without)" ]] || fail 'one does something else than without a cache'
        done
        check 1 any
        check 1
    done
}

# Whatever is gone when a build comes to it, its program is right.
emptied() {
    local turn
    for turn in 1 2 3 4 5 6 7 8; do
        title="a cache that is emptied while a build runs, turn $turn"
        at[app.private]=$((turn % 2 + 1))
        sources
        rm -rf empty
        mkdir empty
        run empty fresh --disk-cache=on
        run empty without --disk-cache=off
        run kept with --disk-cache=on &
        sleep 0.0$turn
        rm -rf $crates/* || true
        all_end
        [[ $(< with.status) == 0 ]] || fail 'it fails'
        [[ $(runs with) -le 2 ]] || fail 'it ran more than twice'
        cmp with without || fail 'deleting the cache changed the bytes'
        cmp with fresh || fail 'it gives another program than with an empty cache'
        [[ $(does with) == "$(does without)" ]] || fail 'it does something else than without a cache'
        check 1 any
    done
}

# Bring the cache exactly to its limit with a sparse file. Its folder is the oldest, but still within two weeks.
fill_cache() {
    local bytes
    mkdir -p "$1"
    touch -d '3 days ago' "$1/list"
    bytes=$(stat -c %s "$crates"/*/* | awk '{ bytes += $1 } END { printf "%.0f", bytes }')
    truncate -s "$(((5 << 30) - bytes))" "$1/held.rts"
}

# A subfolder can't be removed as a file, even by root. Its size puts the cache over its limit. Each failed removal
# must leave it counted, so the next oldest folder goes. The extra 2 MiB in one case must count only until removed.
stuck() {
    local old=$1 next=$2 last=$3 reason bytes
    for reason in capacity expiry orphan; do
        title="a failed removal for $reason"
        rm -rf kept/.cache
        check 1 app low mid up
        mkdir -p "$old/nested" "$next" "$last"
        echo kept > "$old/nested/inside"
        truncate -s 1M "$next/held.rts"
        touch -d '2 days ago' "$next"
        bytes=$(stat -c %s "$crates"/*/* | awk '{ bytes += $1 } END { printf "%.0f", bytes }')
        truncate -s "$(((5 << 30) - bytes + $(stat -c %s "$old/nested")))" "$last/held.rts"
        case $reason in
            capacity) truncate -s 2M "$old/extra.rts" ;;
            expiry) touch -d '15 days ago' "$old" ;;
            orphan) touch -d '2 days ago' "$old/nested" ;;
        esac
        [[ $reason == expiry ]] || touch -d '3 days ago' "$old"
        touch -d '2 days ago' "$crates/cleaned"
        check 1
        [[ -f $old/nested/inside && ! -e $old/extra.rts ]] || fail 'it cleared the wrong files'
        [[ ! -e $next && -f $last/held.rts ]] || fail 'it miscounted the bytes left after a failed removal'
    done
}

# What nothing uses goes: a folder after two weeks, and a file that no list names after a day.
cleaning() {
    local old new missing others link
    title='cleaning'
    rm -rf kept/.cache
    check 1 app low mid up
    old=$crates/00000000000000000000000000000000 new=$crates/11111111111111111111111111111111
    missing=$crates/33333333333333333333333333333333
    mkdir $old $new $missing
    echo x | tee $old/list $new/list $new/today.rts $new/yesterday.rts > /dev/null
    touch -d '15 days ago' $old/list
    # Neither a damaged list nor a missing one names a file with the placeholder for an absent name.
    touch -d '2 days ago' $new/yesterday.rts $new/----------------.rts $missing/----------------.rtg
    # What no build has made stays, and so does all that a link leads to.
    others=$crates/a_folder_of_the_user_is_no_crate link=$crates/22222222222222222222222222222222
    mkdir $others outside
    echo x | tee $others/list outside/list outside/yesterday.rts > /dev/null
    touch -d '15 days ago' $others/list outside/list outside/yesterday.rts
    ln -s "$PWD/outside" $link
    echo y > kept/.cache/rattled/crates/cleaned
    at[low.private]=8
    check 1 low
    [[ -d $old ]] || fail 'it cleaned twice in a day without a new crate'
    options=(--fuel 6)
    check 1 app low mid up
    options=()
    [[ ! -e $old && -f $new/today.rts && ! -e $new/yesterday.rts ]] || fail 'it cleaned something else'
    [[ ! -e $new/----------------.rts && ! -e $missing/----------------.rtg ]] || fail 'the placeholder kept a stray file'
    [[ -f $others/list && -f outside/list && -f outside/yesterday.rts ]] || fail 'it cleaned what is not its own'
    truncate -s 6G $new/today.rts
    touch -d '3 days ago' $new/list
    options=(--fuel 7)
    check 1 app low mid up
    options=()
    [[ ! -e $new ]] || fail 'it keeps more than 5 GiB'
    check 1
    rm -r $others $link outside

    stuck "$old" "$new" "$missing"

    title='a replacement on the same day fills the cache'
    rm -rf kept/.cache
    check 1 app low mid up
    fill_cache "$old"
    at[low.private]=9
    check 1 low
    [[ ! -e $old ]] || fail 'the previous files and their replacements together exceed 5 GiB'

    title='the crates fill the cache before the link fails'
    rm -rf kept/.cache
    fill_cache "$old"
    at[low.private]=8 at[app.main]=other
    check 2 app low mid up
    [[ $(< with.status) != 0 && $(grep -c 'with the same error' with.said) == 1 ]] || fail 'both links should fail alike'
    [[ ! -e $old ]] || fail 'a failed link leaves more than 5 GiB'
    check 2
    at[app.main]=main
    check 1 app
}

# random SEED COUNT: edits of any kind, also of the graph.
random() {
    local step place values
    RANDOM=$1
    for ((step = 1; step <= $2; step++)); do
        values=(2 3 4)
        case $((RANDOM % 16)) in
            0) place=low.private ;;
            1) place=low.inline ;;
            2) place=low.generic ;;
            3) place=low.part ;;
            4) place=low.text ;;
            5) place=low.field values=(second other) ;;
            6) place=mid.private ;;
            7) place=mid.generic ;;
            8) place=mid.names values=(core,low low,core) ;;
            9) place=up.private ;;
            10) place=up.names values=(core,mid mid,core core,low,mid) ;;
            11) place=side.private ;;
            12) place=app.private ;;
            13) place=app.names values=(core,low,mid,up core,low,mid,up,side) ;;
            14) place=order values=('low mid up side app' 'low side mid up app' 'low mid side up app') ;;
            15) place=mistake values=('' '' '' low mid up app) ;;
        esac
        at[$place]=${values[RANDOM % ${#values[@]}]}
        title="random edit $step of series $1: $place is '${at[$place]}'"
        check 1 any
    done
    title="the end of random series $1"; at[mistake]=; check 1 any
    steps
}

# Other tests source the helpers above.
if [[ ${BASH_SOURCE[0]} != "$0" ]]; then return 0; fi

edits
mistakes
others
without_cache
homes
damage
notes
at_once
emptied
cleaning
at[order]='low mid side up app'
random 1 40

threads=1
rm -rf kept/.cache
random 2 25
title='one function, with one thread'; at[low.private]=9; check 1 low
trap - EXIT
echo "$failures cases failed, after $SECONDS seconds"
exit $((failures > 0))
