#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# callers.sh SCRIPT PROGRAM...: what the gdb command lists for each program, by its name.
set -euo pipefail

script=$PWD/$1 failed=0
shift

# As if a function that has nothing to do with it had a frame of 512 MiB. `callers` can't hold each address in that.
enormous=(
    -ex 'python Machine.largest_frame = lambda machine: 1 << 29'
    -ex run
    -ex 'python import resource; resource.setrlimit(resource.RLIMIT_DATA, (1 << 30, 1 << 30))'
    -ex callers
)

list() {
    gdb -nx -batch -x "$script" "$@" 2>&1 | tee "$TEST_TMPDIR/shown" | sed -nE 's/^#[0-9]+ +([a-z]+(\.[a-z0-9]+)?::)?//p' > "$TEST_TMPDIR/names" ||
        fail "$program: gdb ended with an error"
}

fail() {
    echo "$1"
    tail -n 12 "$TEST_TMPDIR/shown"
    failed=1
}

# has NAMES: these stand together in the list, and it ends where a thread starts.
has() {
    [[ $(tr '\n' ' ' < "$TEST_TMPDIR/names") == *"$1"* ]] || fail "$program: the list doesn't have $1"
    ! grep 'stops here' "$TEST_TMPDIR/shown" || fail "$program: the list isn't whole"
}

for program in "$@"; do
    case ${program##*/} in
    panics*)
        core=$TEST_TMPDIR/${program##*/}.core
        list -ex run -ex callers -ex "generate-core-file $core" "$program"
        has "fourth third second first main _start "
        list -ex callers "$program" "$core"  # one from gdb, since the kernel writes none in a sandbox
        has "fourth third second first main _start "

        # A function's last instruction finds its frame gone.
        here="gdb.execute('x/i \$pc', to_string=True)"
        list -ex "break *'panics::fourth'" -ex run -ex "python while not re.search('fourth.*ret', $here): gdb.execute('stepi')" \
            -ex callers "$program"
        has "fourth third second first main _start "
        ;;
    nest*)
        list -ex run -ex callers "$program"
        has "stop nest nest nest nest main _start "
        ;;
    large*)
        list -ex run -ex callers "$program"
        has "calls main _start "
        ! grep finished "$TEST_TMPDIR/shown" || fail "$program: a call that has ended is in the list"
        ;;
    stale*)
        list -ex run -ex callers "$program"
        has "level deeper level deeper level "
        [[ $(tail -n 1 "$TEST_TMPDIR/names") == _spawn ]] || fail "$program: the list doesn't end where the thread starts"
        ! grep finished "$TEST_TMPDIR/shown" || fail "$program: a call that has ended is in the list"
        list "${enormous[@]}" "$program"  # it could be any caller now, but the thread's start is sure
        has "_spawn "
        ;;
    deep*)
        ulimit -s 8192
        list -ex run -ex callers "$program"
        has "down further_down down further_down down further_down "
        case $program in
        *.hosted) has "further_down down further_down down main _hosted_main _start " ;;
        *) has "further_down down further_down down main _start " ;;
        esac
        grep -q '^     and [0-9]* more$' "$TEST_TMPDIR/shown" || fail "$program: the list isn't shortened"
        list "${enormous[@]}" "$program"
        has "down further_down down further_down down further_down "
        ;;
    foreign*)
        list -ex run -ex callers "$program"
        grep -q '^#[0-9]* *call_back, which is foreign code$' "$TEST_TMPDIR/shown" || fail "$program: C's function isn't there"
        has "outer main _hosted_main _start "
        list -ex run -ex continue -ex callers "$program"
        has "inner inner::adapter _enter "
        grep -q '^#[0-9]* *call_back, which is foreign code$' "$TEST_TMPDIR/shown" || fail "$program: C's function isn't there"
        ;;
    hangs*)
        list -ex run -ex 'thread apply all callers' "$program" &
        until pid=$(pgrep -f "^[^ ]*$program\$"); do sleep 0.1; done
        sleep 2
        kill -INT "$pid"
        wait $!
        has "spin first "
        case $program in
        *.hosted) has "wait main _hosted_main _start " ;;
        *) has "wait main _start " ;;
        esac
        grep -qx _spawn "$TEST_TMPDIR/names" || fail "$program: the list doesn't end where the thread starts"
        ;;
    esac
done
exit $failed
