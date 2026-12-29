#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# The joined trial keeps the sources' input to specialization. The same compiler with the cache off is the oracle.
source "$(dirname "$0")/kept_crates.sh"
export RATTLE_TRIAL_JOINED_MIR=1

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
    [[ $expected == any || $(written) == "$expected" ]] || fail "it wrote '$(written)' instead of '$expected'"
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
title='an inline function'
at[low.inline]=2
compare any
title='a generic function used in two types'
at[low.generic]=3
compare any
title='a field name and its uses'
at[low.field]=other
compare any
title='a module'
at[low.part]=3
compare low
title='an included file'
at[low.text]=6
compare low
title='a mistake in a source'
at[mistake]=mid
compare ''
[[ $(< with.status) != 0 && ! -e with ]] || fail 'the build accepted a mistake'
at[mistake]=
title='the last valid source again'
compare ''

title='a crate with another main'
at[up.more]='fn main() -> u8 { own(5) }'
compare any
title='different roots over identical inputs'
at[start]=up
compare ''
at[start]=app
compare ''
title='a function that cannot be compiled but is never reached'
at[up.more]='pub fn large(n: usize) -> u8 { let all = [[1u8; 1 << 40]; 1 << 30]; all[n][n] }'
compare any
compare ''
title='a source that no other names'
at[order]='low mid side up app'
compare any
title='the other sources use it now'
at[app.names]=core,low,mid,up,side
compare any
title='a different order of crates'
at[order]='low side mid up app'
compare any
title='a different order of dependencies'
at[mid.names]=low,core
compare any
title='a different fuel'
options=(--fuel 5)
compare 'app low mid side up'
title='a note from the joined code'
options=(--notes)
at[low.more]='pub fn deep<T: Copy>(n: u8, it: T) -> u8 { if n == 0 { 0 } else { deep(n - 1, (it, it)) } }
pub fn dive(n: u8) -> u8 { deep(n, n) }'
at[app.private]='low::dive(1)'
rm -rf kept/.cache
compare 'app low mid side up'
grep -q 'low::deep' with.said || fail 'the note is missing'
compare ''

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
    compare 'app low mid side up'
done
title='all files deleted'
rm -rf kept/.cache
compare 'app low mid side up'
trap - EXIT
echo "$failures cases failed, after $SECONDS seconds"
exit $((failures > 0))
