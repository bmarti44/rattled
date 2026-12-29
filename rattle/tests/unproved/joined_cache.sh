#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Exercise code that a caller can see across the boundaries of the cached sources.
source "$(dirname "$0")/kept_crates.sh"

same() {
    run kept without --disk-cache=off
    diff <(said with) without.said || fail 'the diagnostics differ'
    cmp with.status without.status || fail 'the build status differs'
    if [[ -f with || -f without ]]; then
        cmp with without || fail 'the program differs from a build with the cache off'
        [[ $(does with) == "$(does without)" ]] || fail 'the answers differ'
    fi
}

# A hit must be a hit, and a change to one body must leave the other sources alone.
compare() {
    local expected=$1
    sources
    stems > before
    run kept with --disk-cache=on
    stems > after
    [[ $(runs with) == 1 ]] || fail 'the joined build retried'
    [[ $(written) == "$expected" ]] || fail "it wrote '$(written)' instead of '$expected'"
    same
    [[ -n ${at[mistake]} || $(< with.status) == 0 ]] || fail 'the program should compile'
}

title='the first joined build'
compare 'app low mid up'
[[ -f $(file_of low rtb) && ! -e $(file_of low rts) ]] || fail 'the cache should hold MIR'
run kept automatic --disk-cache=auto
cmp with automatic || fail 'the program differs with auto'
run kept ordinary
cmp with ordinary || fail 'the program differs with no option'
for it in automatic ordinary; do
    cmp with.status "$it.status" || fail "the status differs for $it"
    cmp with.said "$it.said" || fail "the diagnostics differ for $it"
done
title='every source fits, with one thread'
threads=1
compare ''
cp with before.program
title='the private body below a caller'
at[low.private]=3
compare low
if cmp -s with before.program; then fail 'the edit changes no code'; fi
title='the same cache with four threads'
threads=4
compare ''
options=(--notes)
for kind in rti rtc rtb; do
    title="missing .$kind"
    rm "$(file_of low "$kind")"
    compare low
    title="damaged .$kind"
    flip "$(file_of low "$kind")" 0
    compare low

    # The reader checks the file marks, and then waits for the source. Change a file it is about to use.
    title="a .$kind changed after lookup"
    at[app.more]="// $kind"
    sources
    mv low.rt saved
    mkfifo low.rt
    run kept with --disk-cache=on &
    reader=$!
    exec 3> low.rt
    mv -f saved low.rt
    flip "$(file_of low "$kind")" 0
    cat low.rt >&3
    exec 3>&-
    wait "$reader"
    [[ $(runs with) == 2 && -z $(lists kept) ]] || fail 'the damaged input should force exactly one fresh build'
    same
    title='after damage'
    compare 'app low mid up'
done
title='all files deleted'
rm -rf kept/.cache
compare 'app low mid up'

# Keep all source text fixed. Only the value of a compiler option changes what the inline body returns.
title='a value with a second equals sign in an option'
at[low.more]='#[inline] pub fn adjustment() -> u8 { if env!("MODE") == "a=b" { 2 } else { 7 } }'
at[app.private]='low::adjustment()'
options=(--env low/MODE=a=b)
compare 'app low mid up'
cp with first_mode
title='the same option and value, different threads and notes'
threads=1 options=(--notes --env low/MODE=a=b)
compare ''
cmp first_mode with || fail 'requesting notes changed the program'
title='a new value of the same length'
threads=4 options=(--env low/MODE=a=c)
compare 'app low mid up'
[[ $(does with) != "$(does first_mode)" ]] || fail 'the new value made no difference'
title='the first value in one word'
options=(--env=low/MODE=a=b)
compare 'app low mid up'
cmp first_mode with || fail 'the spelling of the option changed the program'
title='the first spelling and value again'
options=(--env low/MODE=a=b)
compare ''
cmp first_mode with || fail 'the earlier code no longer fits'
at[low.more]= at[app.private]=1 options=(--notes)

# Compare an earlier caller's payload with the one a build of these same sources would write now.
# Running both in the same cache location keeps the checksums comparable.
payload() {
    local crate=$1 which=$2
    fresh_build
    cmp with fresh || fail "different program for $which"
    cmp with.said fresh.said || fail "different diagnostics for $which"
    local list
    list=$(grep -laF "$crate.rt" empty/.cache/rattled/crates/*/list)
    cp "${list%list}$(head -c 16 "$list").rtb" "$which"
}

different() {
    if [[ $(uname -m) == x86_64 ]] && cmp -s "$1" "$2"; then
        fail "the drafts in $1 and $2 should differ"
    fi
}

drafts() {
    local direct chain damaged
    # A leaf and an independent sibling. Only today's callers decide which code, thunks and descriptors are needed.
    rm -rf kept/.cache
    at[order]='low alone app' at[app.names]=core,low,alone
    cat > low.rt <<'END'
#![allow(unproved_code)]
#[inline(never)] pub fn double(x: u8) -> u8 { x * 2 }
#[inline(never)] pub fn unused(x: u8) -> u8 { x + 3 }
END
    echo '#![allow(unproved_code)]' > alone.rt
    echo '#[inline(never)] pub fn value() -> u8 { 9 }' >> alone.rt
    plain() {
        title="plain drafts, $1"
        printf '#![allow(unproved_code)]\n%s\n' "$2" > app.rt
        run kept with --disk-cache=on
        [[ $(< with.status) == 0 && $(runs with) == 1 ]] || fail 'the joined build failed or retried'
        [[ $(does with) == "$3" ]] || fail 'the program has the wrong result'
        same
    }
    direct='fn main() -> u8 { low::double(alone::value()) }'
    plain first "$direct" 18
    plain warm "$direct" 18
    cp "$(file_of low rtb)" called
    threads=1
    plain pointer '#[inline(never)] fn call(f: fn(u8) -> u8, x: u8) -> u8 { f(x) }
fn main() -> u8 { call(low::double, alone::value()) }' 18
    plain 'fewer roots' 'fn main() -> u8 { alone::value() }' 9
    payload low not_called
    different called not_called
    plain 'newly reached' 'fn main() -> u8 { low::unused(alone::value()) }' 12
    threads=4
    echo '#![allow(unproved_code)]' > alone.rt
    echo '#[inline(never)] pub fn value() -> u8 { 12 }' >> alone.rt
    plain 'an edit in one sibling' "$direct" 24
    plain 'back to calls' "$direct" 24

    # A private body can be inlined across two interfaces. Their MIR stays valid but the code above it may change.
    rm -rf kept/.cache
    at[order]='low mid up app' at[mid.names]=core,low at[up.names]=core,mid at[app.names]=core,up
    bottom() {
        cat > low.rt <<END
#![allow(unproved_code)]
fn hidden(x: u8) -> u8 { x + $1 }
pub fn add(x: u8) -> u8 { hidden(x) }
#[inline(never)] pub fn first() -> u8 { 3 }
END
    }
    cat > mid.rt <<'END'
#![allow(unproved_code)]
pub fn add(x: u8) -> u8 { low::add(x) }
#[inline(never)] pub fn pass() -> u8 { low::add(low::first()) }
END
    cat > up.rt <<'END'
#![allow(unproved_code)]
#[inline(never)] pub fn both() -> u8 { mid::add(mid::pass()) }
END
    chain='fn main() -> u8 { up::both() }'
    bottom 2
    plain 'three crates below app' "$chain" 7
    plain 'the same chain' "$chain" 7
    cp "$(file_of up rtb)" earlier_up
    stems > before
    bottom 6
    plain 'a private body two interfaces below' "$chain" 15
    stems > after
    [[ $(written) == low ]] || fail "it wrote '$(written)' instead of 'low'"
    plain 'the callers still have old code on disk' "$chain" 15
    payload up changed_up
    different earlier_up changed_up
    cmp earlier_up "$(file_of up rtb)" || fail 'the edit rewrote the earlier caller'
    bottom 2
    plain 'the first body again' "$chain" 7
    payload up restored_up
    cmp earlier_up restored_up || fail 'the earlier caller no longer fits the same sources'

    # In a file with plain drafts the last one follows all the MIR. Damage at the end must also lose the hit.
    stems > before
    damaged=$(file_of up rtb)
    flip "$damaged" "$(( $(wc -c < "$damaged") - 1 ))"
    plain 'damage at the end of a file with saved drafts' "$chain" 7
    stems > after
    [[ $(written) == up ]] || fail "it wrote '$(written)' instead of 'up'"
    cmp earlier_up "$(file_of up rtb)" || fail 'damage changed the rebuilt drafts'

    # The caller of a linked function may have no path of dependencies to the crate defining it. Vary a private
    # helper of that definition while the caller and all its ordinary dependencies stay the same.
    rm -rf kept/.cache
    at[up.names]=core,low at[app.names]=core,mid,up
    cat > low.rt <<'END'
#![allow(unproved_code)]
unsafe extern "Rattle" { pub safe fn offset() -> u8; }
#[inline(never)] pub fn value() -> u8 { offset() }
END
    cat > mid.rt <<'END'
#![allow(unproved_code)]
#[inline(never)] pub fn read() -> u8 { low::value() }
END
    linked() {
        cat > up.rt <<END
#![allow(unproved_code)]
#[unsafe(defines(low::offset))]
fn supplied() -> u8 { private() + 1 }
fn private() -> u8 { $1 }
#[inline(never)] pub fn other() -> u8 { 4 }
END
    }
    chain='fn main() -> u8 { mid::read() + up::other() }'
    linked 2
    plain 'a link across siblings' "$chain" 7
    cp "$(file_of mid rtb)" earlier_mid
    stems > before
    linked 6
    plain 'a private helper of the linked function' "$chain" 11
    stems > after
    [[ $(written) == up ]] || fail "it wrote '$(written)' instead of 'up'"
    plain 'the earlier linked calls still on disk' "$chain" 11
    payload mid changed_mid
    different earlier_mid changed_mid
    cmp earlier_mid "$(file_of mid rtb)" || fail 'the edit rewrote the linked caller'
    linked 2
    plain 'the first linked helper again' "$chain" 7
    payload mid restored_mid
    cmp earlier_mid restored_mid || fail 'the earlier linked caller no longer fits the same sources'

    # Two independent callers may ask for the same copy. Keep the plain increment, and still make the copy
    # when only one caller remains. Then reach a different copy by a pointer and check the notes on a fallback.
    rm -rf kept/.cache
    at[app.names]=core,low,mid,up
    cat > low.rt <<'END'
#![allow(unproved_code)]
#[inline(never)] pub fn increment(x: u8) -> u8 { x + 1 }
#[inline(never)] pub fn width<T>() -> u8 { core::hint::black_box(core::mem::size_of::<T>() as u8) }
END
    cat > mid.rt <<'END'
#![allow(unproved_code)]
#[inline(never)] pub fn first() -> u8 { low::width::<u32>() }
#[inline(never)] pub fn table() -> u8 {
    let f: fn() -> u8 = low::width::<u16>;
    core::hint::black_box(f)()
}
pub fn deep<T: Copy>(n: u8, it: T) -> u8 { if n == 0 { 0 } else { deep(n - 1, (it, it)) } }
END
    cat > up.rt <<'END'
#![allow(unproved_code)]
#[inline(never)] pub fn other() -> u8 { low::width::<u32>() }
END
    chain='fn main() -> u8 { low::increment(mid::first() + up::other()) }'
    plain 'two callers of the same instance' "$chain" 9
    plain 'the same pair of callers' "$chain" 9
    cp "$(file_of low rtb)" called
    plain 'no direct call beside copies' 'fn main() -> u8 { mid::first() + up::other() }' 8
    payload low not_called
    different called not_called
    threads=1
    plain 'only the first caller' 'fn main() -> u8 { low::increment(mid::first()) }' 5
    plain 'only the second caller' 'fn main() -> u8 { low::increment(up::other()) }' 5
    plain 'a pointer to a different instance' 'fn main() -> u8 { low::increment(mid::table()) }' 3
    threads=4
    plain 'the same pointer' 'fn main() -> u8 { low::increment(mid::table()) }' 3
    plain 'the two direct callers again' "$chain" 9
    chain='fn main() -> u8 { low::increment(mid::deep(1, 0u8)) }'
    plain 'an unrelated fallback' "$chain" 1
    grep -q 'mid::deep' with.said || fail 'the fallback note is missing'
    cp with.said asked.said
    options=()
    plain 'the same program without --notes' "$chain" 1
    # The warning about the absence of a proof is mandatory even when no fallback notes were requested.
    echo 'note: this build checks no proof, so no theorem covers it' > required.said
    cmp required.said with.said || fail 'expected exactly the unproved-build warning'
    cmp required.said without.said || fail 'the fresh build missed or added a diagnostic'
    options=(--notes)
    plain 'with the fallback again' "$chain" 1
    grep -q 'mid::deep' with.said || fail 'the repeated fallback note is missing'
    cmp asked.said with.said || fail 'the fallback diagnostics changed after toggling --notes'

    # A pointer stored in data can lead to a copy without going through an ordinary call.
    cat >> mid.rt <<'END'
static READ: fn() -> u8 = low::width::<u64>;
#[inline(never)] pub fn stored() -> u8 { core::hint::black_box(READ)() }
END
    chain='fn main() -> u8 { low::increment(mid::stored()) }'
    plain 'an instance reached by a static' "$chain" 9
    plain 'the static again' "$chain" 9
    plain 'no caller of the static' 'fn main() -> u8 { low::increment(up::other()) }' 5
    plain 'the caller of the static again' "$chain" 9
}

drafts
trap - EXIT
echo "$failures cases failed, after $SECONDS seconds"
exit $((failures > 0))
