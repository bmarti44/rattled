#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Checks what a session does with the cache on the disk. With `--disk-cache=on` it has its crates kept there while nothing is
# edited, so that the next new process finds them. Past its limit of memory, a new process makes each of its builds. After
# each edit it has to answer once, with what a new process without a cache says, and with a program that does the same. How
# many processes it starts is counted, since one too many would hide what a case looks for. The last argument is `within`,
# `first` or `past`.
source "$(dirname "$0")/kept_crates.sh"

starts=0 input= output= server= counter= way=--watch
trap 'status=$?
    [[ -z $server ]] || kill -9 $server 2> /dev/null || true
    [[ $status == 0 ]] || echo "it ended in the case '"'\$title'"', with the status $status"' EXIT

# begin OPTION..: starts a session, whose program is `with`.
begin() {
    local listed=($(words)) # not in the shell that becomes the session, since this would count as a process that it started
    [[ ${prepared-} == yes ]] || sources
    rm -f with with.said with.status counting
    : > seen
    : > with.said
    # It becomes the session once a line says that its processes are counted. Without a terminal, bash has what it starts in
    # the background ignore an interrupt.
    coproc SESSION { read -r; exec env --default-signal=INT HOME="$PWD/kept" "$rattle" build --unproved --threads $threads \
        "$@" "${options[@]}" --crate-name ${at[start]} --output with "${given[@]}" "${listed[@]}" 2> with.said; }
    server=$SESSION_PID input=${SESSION[1]} output=${SESSION[0]}
    : > with.read
    count &
    counter=$!
    until_it test -e counting
    echo >&"$input"
}

children() {
    if [[ -d /proc/self/task ]]; then
        cat /proc/$server/task/*/children 2> /dev/null || true
    else
        pgrep -P $server || true
    fi
}

# The first process can end as soon as it finds no place for the cache. Keep one reader running throughout the
# session. Starting a new cat or pgrep for each look can take longer than the process lives.
#
# `seen` gets each process, and `seen_at` when it was there first and what it does for the session: `first`, `build` or `save`,
# or `?` if it ended before that could be read, or doesn't say so within 50 ms.
count() {
    exec python3 - "$server" >> seen << 'END'
import ctypes, os, sys, time

server, seen = int(sys.argv[1]), set()
tasks = f"/proc/{server}/task"
if os.path.isdir("/proc/self/task"):
    def current():
        children = set()
        for thread in os.listdir(tasks):
            try:
                with open(f"{tasks}/{thread}/children", "rb") as file:
                    children.update(map(int, file.read().split()))
            except (ProcessLookupError, FileNotFoundError):
                pass  # the thread ended between listing and reading
        return children

    def words(process):
        try:
            with open(f"/proc/{process}/cmdline", "rb") as file:
                return file.read()
        except (ProcessLookupError, FileNotFoundError):
            return b""
else:
    KERNEL, ARGUMENTS = 1, 49  # CTL_KERN and KERN_PROCARGS2
    system, found, block = ctypes.CDLL(None), (ctypes.c_int * 1000)(), ctypes.create_string_buffer(1 << 20)

    def current():
        number = system.proc_listchildpids(server, found, ctypes.sizeof(found))
        return set(found[:max(number, 0)]) - {0}

    def words(process):
        name, size = (ctypes.c_int * 3)(KERNEL, ARGUMENTS, process), ctypes.c_size_t(len(block))
        failed = system.sysctl(name, 3, block, ctypes.byref(size), None, 0)
        return b"" if failed else ctypes.string_at(block, size.value)

def purpose(process):
    for word in words(process).split(b"\0"):
        if word.startswith(b"--for-session="):
            return word.partition(b"=")[2].partition(b":")[0].decode()

unknown = {}
early = time.monotonic() + 0.5
times = open("seen_at", "w")
open("counting", "w").close()
while True:
    try:
        os.kill(server, 0)
        present = current()
    except (ProcessLookupError, FileNotFoundError):
        present = None
    for it in (present or set()) - seen:
        seen.add(it)
        unknown[it] = time.time()
    for it, since in list(unknown.items()):
        what = purpose(it)
        if what or it not in (present or ()) or time.time() - since > 0.05:
            print(since, what or "?", file=times, flush=True)  # first, so that each process in `seen` has a time
            print(it, flush=True)
            del unknown[it]
    if present is None:
        break
    time.sleep(0.00025 if time.monotonic() < early else 0.001)
END
}

all_started() { tr ' ' '\n' < seen | sort -u | grep -c . || true; }
has_started() { [[ $(($(all_started) - starts)) -ge $1 ]]; }

# started NUMBER: how many processes the session has started since the last time.
started() {
    local all
    sleep 0.1
    all=$(all_started)
    [[ $((all - starts)) == "$1" ]] || fail "it started $((all - starts)) processes, and not $1"
    starts=$all
}

# end SIGNAL: ends the session that way, or, without one, by the end of its input. By then, each of its answers has been read.
end() {
    [[ -n ${may_answer-} ]] || answers_once 0.01
    if [[ -n ${1-} ]]; then kill -s "$1" $server; fi
    exec {input}>&-
    until_it has_ended
    has_ended || kill -9 $server
    wait $server 2> /dev/null && echo 0 > with.status || echo $? > with.status
    wait "$counter" || fail 'the reader of child processes failed'
    starts=0 server=
}

# How many seconds something may take that has to come: an answer, or what `until_it` and `taken_over` wait for.
#
# None of this is about speed, so it only has to end a wait for what never comes. By itself a session pauses for at most 2000
# sleeps of 4 ms between two looks (`pause_after`), which take 8 s on Linux and under a minute on a Mac. So what hasn't come
# after a minute doesn't come later either, unless the machine is slow. The longest waits are for a large edit that takes a
# session past its limit of memory. It reads the edit, gives up, and a new process begins again. On ARM64 Linux, with two
# other tests beside it, that took 28 to 35 s, and up to 44 s when the machine stood still for a while.
patience=180

# until_it COMMAND..: waits for that.
until_it() {
    local end=$((SECONDS + patience))
    until "$@"; do
        sleep 0.02
        [[ $SECONDS -lt $end ]] || { fail "this never came: $*"; return 0; }
    done
}

# After a first answer from the disk, the session compiles everything. Until that is done, a process answers each edit (see
# `meanwhile`), and from then on the session does. A case that is about the session itself has to wait for that moment.
# How long it takes depends on what else the machine does, and the session prints nothing then. No process may start
# meanwhile, since nothing is edited.
taken_over() {
    local end=$((SECONDS + patience))
    until is_at_rest; do
        if has_ended || [[ $SECONDS -ge $end ]]; then
            fail 'the session never came to the end of its first build of everything'
            exit 1
        fi
        sleep 0.02
    done
    [[ $(answer 0.3) == none ]] || fail 'it answers again without an edit'
    started 0
}

# Whether the session has nothing left to do but wait. A thread that compiles is running, or waits for one that is or for the
# disk. So once all threads sleep at the same moment, and no process works for the session, that is over. Each thread is
# looked at twice, since they can't all be seen at once: one that has run in between has another count of its turns, or of its
# time on a Mac. A thread that waits for a busy processor doesn't count as asleep.
#
# There has to be a second such moment, and the thread that serves the edits must have run in between. It is the second one,
# since the first starts it before any other and then only waits for its end. It wakes by itself only while it waits for the
# next edit. That is after it has compared its answer with the one that a process gave.
#
# So no case here makes an edit just before that, which can get two answers, the first about the text before it. This is a
# known fault of the session: row B21 of docs/known-problems.csv.
is_at_rest() {
    is_idle && python3 - "$server" << 'END'
import ctypes, os, struct, sys, time

server = int(sys.argv[1])
tasks = f"/proc/{server}/task"
if os.path.isdir("/proc/self/task"):
    def sleepers():
        found = []
        for thread in sorted(os.listdir(tasks), key=int):
            with open(f"{tasks}/{thread}/status") as file:
                it = dict(line.split(":", 1) for line in file)
            if it["State"].split()[0] != "S":
                return None
            found.append((thread, it["voluntary_ctxt_switches"], it["nonvoluntary_ctxt_switches"]))
        return found
else:
    LIST, INFO, WAITING = 6, 5, 3  # PROC_PIDLISTTHREADS, PROC_PIDTHREADINFO and TH_STATE_WAITING
    system, threads, info = ctypes.CDLL(None), (ctypes.c_uint64 * 1000)(), ctypes.create_string_buffer(112)

    def sleepers():
        found = []
        size = system.proc_pidinfo(server, LIST, ctypes.c_uint64(0), threads, ctypes.sizeof(threads))
        for thread in threads[:max(size, 0) // 8]:
            if system.proc_pidinfo(server, INFO, ctypes.c_uint64(thread), info, len(info)) != len(info):
                return None
            user, kernel, _, _, state = struct.unpack_from("QQiii", info)
            if state != WAITING:
                return None
            found.append((thread, user, kernel))
        return found

earlier, end = None, time.monotonic() + 1
while time.monotonic() < end:
    try:
        found = sleepers()
        if found and len(found) > 1 and found == sleepers():
            if earlier and found[1] != earlier:
                raise SystemExit(0)
            earlier = earlier or found[1]
    except (ProcessLookupError, FileNotFoundError):
        pass  # a thread ended in between
    time.sleep(0.002)
raise SystemExit(1)
END
}

has_ended() { ! kill -0 $server 2> /dev/null; }
is_idle() { [[ -z $(children | tr -d ' \n') ]]; }
has_saved() { [[ $(lists kept | wc -l) == "$1" ]] && is_idle; }
has_begun() { [[ $(lists kept | wc -l) -ge $1 ]]; }
has_said() { grep -qF -- "$1" with.said; }
is_building() { [[ ! -e with ]]; } # each build first takes the old program away
is_another() { [[ $(stems) != "$(< before)" ]]; }

# put FILE TEXT: writes it all at once, for whoever watches.
put() {
    echo "$2" > new
    mv new "$1"
}

# edit [FILE]: puts the files in place that an edit has changed, or this one alone, each by a rename. So one that changes a
# single file is seen at once.
edit() {
    local file
    rm -rf next
    mkdir -p next/part
    (cd next; sources)
    for file in ${1:-$(cd next; find . -type f)}; do
        cmp -s "next/$file" "$file" || mv "next/$file" "$file"
    done
    rm -rf next
}

# twins FIRST SECOND: the module's file has the first number at once, and the second one after `twin second`. Both come through
# one mapping of the file. A system gives a file a new time for the first write through one, but not for those that follow, so
# the second number changes neither the file's size nor any of its times. After `twin done`, `alike` is 1 if that was still so
# by then. The system may have written the file to the disk in between, and then the time is another one after all.
twins() {
    alike=0
    rm -f first second written done alike
    python3 - part.rt "$@" << 'END' &
import mmap, os, sys, time

path, first, second = sys.argv[1], sys.argv[2].encode(), sys.argv[3].encode()


def state():
    it = os.stat(path)
    return it.st_ino, it.st_size, it.st_mtime_ns, it.st_ctime_ns


def wait_for(name):
    while not os.path.exists(name):
        time.sleep(0.001)


with open(path, "r+b") as file, mmap.mmap(file.fileno(), 0) as text:
    at = text.find(b"}") - 2
    text[at : at + 1] = first
    os.utime(path)
    open("first", "w").close()
    wait_for("second")
    before = state()
    text[at : at + 1] = second
    if time.time() - before[3] / 1e9 > 2:
        os.utime(path)  # by now, its time would rightly count for more than its text
    open("written", "w").close()
    wait_for("done")
    is_alike = state() == before
with open("alike.new", "w") as file:
    file.write(str(int(is_alike)))
os.rename("alike.new", "alike")
END
    until_it test -e first
}

twin() {
    : > "$1"
    if [[ $1 == second ]]; then
        until_it test -e written
    else
        until_it test -e alike
        alike=$(< alike)
    fi
}

# answer [SECONDS]: the next answer, or `none`. Only a wait in which none may come says how long it is.
answer() {
    local word
    if read -r -t "${1:-$patience}" word <&"$output"; then
        echo "${EPOCHREALTIME/,/.}" > answered
        echo "$word"
    else
        echo none
    fi
}

# What the session has said since the last time, but for what it says of itself and of a second run.
says_now() {
    tail -c +$(($(wc -c < with.read) + 1)) with.said | grep -v '^note: .*this session\|^note: this build ran' || true
    cp with.said with.read
}

# built [NUMBER]: the session has to answer once, as a new process does.
#
# On a busy machine the comparison alone can take longer than the five seconds after which a session that watches saves its
# crates. So where such a save is due, NUMBER says how many processes have started since the last time, and they are counted
# before that. One that comes during the comparison has to be that save, and counts for the next `started`.
built() {
    local found
    found=$(answer)
    if [[ $# != 0 ]]; then
        answers_once
        started "$1"
    fi
    as_new "$found"
    answers_once
    [[ $# == 0 ]] || only_the_save
}

# as_new ANSWER: compares that, what the session says and its program with what a new process gives.
as_new() {
    local expected=ok
    run empty without --disk-cache=off
    [[ $(< without.status) == 0 ]] || expected=failed
    [[ $1 == "$expected" ]] || fail "it answers '$1', and not '$expected'"
    diff <(says_now) <(said without) || fail 'it says something else than a new process'
    [[ $(does with) == "$(does without)" ]] || fail "its program gives $(does with), and a new one $(does without)"
}

# answers_once [SECONDS]: no other answer may come within that time. A second one may also come later. Then it would stand in
# for the next one that is lost. So each edit that comes after a while has to look for one before it, and so does `end`.
answers_once() {
    local found
    found=$(answer "${1:-0.3}")
    [[ $found == none ]] || fail "it answers a second time, with '$found'"
}

# The same after an edit, whether the session watches or waits for a line.
rebuilt() {
    answers_once 0.01
    edit
    [[ $way == --watch ]] || echo >&"$input"
    built "$@"
}

# The save that is due after the last answer, and no other process.
one_save() {
    sleep 7
    until_saved has_started 1
    until_it is_idle
    started 1
}

# How many seconds after an answer the save that is due then may begin at most.
#
# It is due after five, and the session counts them from when it has printed the answer. It begins the save at its next look at
# the files. Between two looks it pauses for at most 8 s, if the one before was slow. That leaves 2 s for the look itself, so a
# later save is a fault unless the machine stands still. Most begin at once: on ARM64 Linux, with two other tests beside it,
# each save of a few crates was over 5.1 to 7.1 s after the answer, in 9 runs.
#
# On a Mac the longest pause takes 40 to 50 s, since each of its 2000 sleeps of 4 ms takes 20 to 25. That is a fault of the
# session, and not one that this test looks for, but it hides here each save that is late by less. On a Mac with 8 processors
# and 12 other programs at work, sessions began their saves 47 to 51 s after the program, in 8 of 8 runs.
latest=15
[[ $(uname) != Darwin ]] || latest=75

# until_saved COMMAND..: waits for what the save after the last build brings, and checks when that save began. Once it has, it
# is small work, so this doesn't wait as long as for an answer. The longest, of 31 crates, was over 8.1 s after the answer.
until_saved() {
    patience=$((latest + 45)) until_it "$@"
    only_the_save
}

# Each process that has started since the last count has to be the save that is due after the last build. So there is one at
# most, and it has begun neither sooner than five seconds after that build nor later than `latest` after its answer.
#
# The first goes by the time of the program, which the session writes before it answers. That time and ours are from the same
# clock of the system. A file gets it as of the clock's last tick, at most 10 ms before, and a coarse file system rounds it down
# further. We may also see a process late. All of that makes the pause longer here, never shorter. Only the session counts by
# another clock, one that nobody can set. The two drift apart by at most 0.05%, which is 2.5 ms in five seconds, and this allows
# 10. If the answer comes long after the program, then a save can be too soon by as much, and nobody notices.
#
# The second goes by when `answer` got it. That may be late too, and then this allows more than it has to, never less.
only_the_save() {
    local wrong built
    built=$(stat -c %.3Z with)
    wrong=$(tail -n +$((starts + 1)) seen_at | awk -v built="$built" -v answered="$(< answered)" -v latest=$latest '
        { after = $1 - built; later = $1 - answered }
        NR > 1 || $2 != "save" && $2 != "?" || after < 4.99 || later > latest { wrong = 1 }
        { all = all sprintf("%s `%s` %.3f s after the program and %.3f after the answer", sep, $2, after, later); sep = "," }
        END { if (wrong) print all }')
    [[ -z $wrong ]] || fail "it started$wrong, and one save is due, after 5 s and at most $latest after the answer"
}

# Reads the times of files, and prints how long after the last build those were that came too soon for a save.
too_soon() { awk -v built="$(stat -c %.3Z with)" '$1 - built < 4.99 { printf "%s%.3f", sep, $1 - built; sep = " and " }'; }

# The crates that have files now.
saved() {
    local name
    for name in low mid up side app; do [[ -z $(list_of $name) ]] || echo $name; done | xargs
}

# says_once TEXT
says_once() {
    [[ $(grep -cF -- "$1" with.said) == 1 ]] || fail "it says $(grep -cF -- "$1" with.said) times: $1"
}

# A new process finds the files of all crates, and they are those that it would make itself.
all_kept() {
    title="a new process after $title"
    check 1
}

# When a process has answered first, a session that waits for a line leaves its program alone until then. Compare the
# bytes too. On a Mac the name of the program is in it.
from_disk() {
    local program_name=with
    rm -rf empty
    mkdir empty
    run empty fresh --disk-cache=on
    cmp with fresh || fail 'the first program differs from one built with an empty cache'
    [[ $(runs with) == "$1" ]] || fail "its first build ran $(runs with) times"
}

first_answer() {
    local way=--incremental
    title='fewer than half of the crates have files'
    rm -rf kept/.cache
    check 1 app low mid up
    rm "$(list_of mid)" "$(list_of up)" "$(list_of app)"
    begin "$way" --disk-cache=on
    built
    started 1
    [[ $(saved) == low ]] || fail "it has already kept '$(saved)'"
    end
    [[ $(< with.status) == 0 ]] || fail 'it failed at the end'
    all_kept

    title='exactly half of the crates have files'
    rm "$(list_of up)" "$(list_of app)"
    stems > before
    begin "$way" --disk-cache=on
    built
    started 1
    from_disk 1
    stems > after
    [[ $(written) == 'app up' ]] || fail "it wrote '$(written)' before the first answer"
    end
    all_kept

    title='an edit while the session was away'
    at[app.private]=7
    stems > before
    begin "$way" --disk-cache=on
    built
    started 1
    from_disk 1
    stems > after
    [[ $(written) == app ]] || fail "it wrote '$(written)' before the first answer"
    taken_over
    at[app.private]=8; rebuilt
    started 0
    end
    all_kept

    title='damaged bodies before the first answer'
    flip "$(file_of mid rtb)" 0
    sign "$(list_of mid)"
    begin "$way" --disk-cache=on
    built
    started 1
    from_disk 2
    end
    check 1 app low mid up

    title='a mistake in the first text, and the same answer when the session takes over'
    way=--watch at[mistake]=mid
    begin "$way" --disk-cache=on
    built
    started 1
    [[ ! -e with ]] || fail 'the mistake left a program'
    taken_over
    stems > before
    at[mistake]= at[mid.private]=6; rebuilt 0
    until_saved is_another
    until_it is_idle
    started 1
    stems > after
    [[ $(written) == mid ]] || fail "it wrote '$(written)', and not mid"
    end TERM
    all_kept
}

# Once all the sources fit, the helper reads low.rt once, to compare its text. The session reads it next.
# Hold that read open while later edits and processes have the usual file again. A built interface would
# also be opened to check the versions, and changing its inode would force the helper to retry.
hold_build() {
    rm -f reading
    sources
    mv low.rt original.rt
    mkfifo low.rt again.rt
    prepared=yes begin --incremental --disk-cache=on "$@"
    (
        exec 3> low.rt
        cat original.rt >&3
        mv -f again.rt low.rt
        exec 3>&-
        exec 3> low.rt
        mv -f original.rt low.rt
        touch reading
        while [[ ! -e go ]]; do sleep 0.01; done
        if [[ $(< go) == on ]]; then cat low.rt >&3; fi
    ) &
    writer=$!
    until_it test -e reading
    if [[ ! -e reading ]]; then kill "$writer"; exit 1; fi
    built
    started 1
}

release_build() {
    echo "$1" > next_step
    mv next_step go
    wait "$writer"
    rm go
}

# Set the caller's number to the peak of a full small build plus 16 MiB. A session still waiting
# for its source has touched only part of the executable. On ARM64 Linux its file-backed pages
# alone can later exceed a limit based on that early reading, even after the sources are gone.
measure_small_build() {
    title='how much the small program needs'
    begin --incremental --disk-cache=off
    built
    number=$(awk '/^VmHWM:/ { print $2 * 1024 + 16777216 }' "/proc/$server/status")
    end
}

# Cross the 16 MiB margin with an edit of fixed size. A watch rereads a recent file.
# Use more than 64 MiB so the heap won't keep that read's freed buffer for a later
# allocation (library/heap/src/alloc/kept.rt). The test looks for a live copy.
comment_bytes=$((72 << 20))

# At a handover the session holds more and more copies of the edit, until it notices that it is past the limit. Linux can
# report a peak that is up to 1.5 MiB too low: VmHWM takes in the exact sum of the pages only while it is read, and before that
# a sum without the last 31 pages of each of 4 processors and each of 3 kinds. So no number of copies may end near the limit.
# With 72 MiB three copies end at 244 MiB on ARM64 Linux, where the limit is between 240 and 254. In 31 runs the peak was 0.0
# to 4.0 MiB past it, and once it read 0.2 MiB less. With 96 MiB two copies end at 220 MiB there and three at 316, so each
# stays at least 20 MiB away from it. Nobody has measured this on x86-64 yet.
handover_bytes=$((96 << 20))

# large_comment [BYTES]: a comment of that size.
large_comment() {
    printf '//'
    head -c "${1:-$comment_bytes}" /dev/zero | tr '\0' ' '
    echo
}

below_limit() {
    awk -v limit="$number" '/^VmHWM:/ { peak = $2 * 1024 }
        END { exit !(peak > 0 && peak < limit) }' "/proc/$server/status" &&
        ! has_said 'this session has reached its limit'
}

# Count mapped files against the total. Even one copy of the edit in anonymous
# memory or swap must fail the second check, both at handover and when idle.
released_memory() {
    awk -v limit="$number" -v edit="$comment_bytes" -v cap="${1:-$comment_bytes}" '
        BEGIN { peak = held = files = swapped = -1 }
        /^VmHWM:/ { peak = $2 * 1024 }
        /^VmRSS:/ { held = $2 * 1024 }
        /^VmSwap:/ { swapped = $2 * 1024 }
        /^RssFile:/ { files = $2 * 1024 }
        END {
            total = held + swapped
            if (peak > limit && held > 0 && swapped >= 0 && files >= 0 && files <= held &&
                total < limit && total - files < edit && total - files < cap) exit 0
            print "peak", peak, "limit", limit, "held", held, "swap", swapped, "file-backed", files, "edit", edit, "cap", cap
            exit 1
        }
    ' "/proc/$server/status"
}

# A reading during a watch poll can include the file just read. Let a poll finish
# without sending any request. Fail if no reading shows that the memory went back.
idle_memory() {
    local tries=0
    if [[ $way == --watch ]]; then
        while ((tries < 50)); do
            released_memory > /dev/null && return 0
            [[ $(answer 0.1) == none ]] || fail 'it answered while idle'
            tries=$((tries + 1))
        done
    fi
    released_memory
}

meanwhile() {
    local way=--incremental signal writer limit status number
    # `watched_meanwhile` has the same for a session that watches.
    title='an edit while the session compiles everything, which a process answers'
    hold_build
    from_disk 1
    at[app.private]=2; rebuilt
    started 1
    title+=', one with a mistake'; at[mistake]=up; rebuilt
    started 1
    title+=', and one without it'; at[mistake]= at[low.private]=6; rebuilt
    started 1
    title+=', and then one that the session answers'
    release_build on
    taken_over
    at[app.private]=3; rebuilt
    started 0
    end
    all_kept

    for signal in '' INT KILL; do
        title="the end during the first build, by ${signal:-the end of input}"
        hold_build
        if [[ -d /proc/self/task ]]; then limit=$(awk '/^VmHWM/ { print $2 * 1400 }' /proc/$server/status); fi
        cp with first
        end "$signal"
        release_build stop
        case $signal in
            '') status=0 ;;
            INT) status=130 ;;
            KILL) status=137 ;;
        esac
        [[ $(< with.status) == "$status" ]] || fail "it ended with $(< with.status), and not $status"
        cmp with first || fail 'the program changed at the end'
        all_kept
    done

    [[ -d /proc/self/task ]] || return 0
    title='the session has room for itself, but not for another process too'
    hold_build --session-memory="$limit"
    at[app.private]=4; edit
    echo >&"$input"
    [[ $(answer 1) == none ]] || fail 'it answered while there was not enough room'
    started 0
    release_build on
    built
    end

    # Only the session's second read gets the large comment. With no line to read, it must give
    # the memory back and keep the first answer in place before we ask for the next one.
    all_kept
    measure_small_build
    title='past the limit while the first answer waits for a line'
    hold_build --session-memory="$number"
    below_limit || fail 'the first build reached the limit before the edit'
    cp with first
    cp low.rt small.rt
    { echo; large_comment "$handover_bytes"; } >> low.rt
    release_build on
    until_it has_said 'this session has reached its limit'
    [[ $(answer 0.3) == none ]] || fail 'a handover without a line gave another answer'
    cmp with first || fail 'a handover without a line changed the program'
    # Also keep the earlier bound on the pages left after subtracting file mappings.
    released_memory "$((limit + (32 << 20)))" || fail 'the warm build did not cross the limit and release its memory'
    started 0
    mv small.rt low.rt
    at[app.private]=5; rebuilt
    started 1
    says_once 'this session has reached its limit'
    end
    [[ $(< with.status) == 0 ]] || fail 'it failed after giving up the warm build'
}

# Until a session has compiled everything, a process answers each edit, also if the session watches or the edit has a mistake.
# Nothing can hold the build of one that watches, since it reads no pipe. So its build is long, and the edit comes right after
# the first answer. Should the build be over by then all the same, the session answers by itself, which is right too. Then
# there is another turn.
watched_meanwhile() {
    local it turn found count mistake way=--watch threads=1
    title='a crate of many functions'
    at[low.more]=$(for ((it = 0; it < 3000; it++)); do
        echo "pub fn g$it(n: u32) -> u32 { let mut it = n; while it > 2 { if it % 3 == 1 { it -= 1 } it = it / 3 + $it; if it < 200 { return it + n % 7; } } it }"
    done)
    check 1 any
    for mistake in '' up; do
        for turn in 1 2 3 4 5; do
            title="an edit${mistake:+ with a mistake} while a session that watches compiles everything, turn $turn"
            begin --watch --disk-cache=on
            [[ $(answer) == ok ]] || fail 'it fails'
            started 1
            says_now > /dev/null
            answers_once 0.01
            # Each edit here changes one file, so the session can't see only a part of it.
            if [[ -n $mistake ]]; then at[mistake]=$mistake; else at[app.private]=$((${at[app.private]} % 5 + 2)); fi
            edit
            found=$(answer)
            sleep 0.1
            count=$(($(all_started) - starts))
            [[ $count -le 1 ]] || fail "it started $count processes for one edit"
            as_new "$found"
            answers_once
            if [[ $count == 1 ]]; then
                started 1
                title+=', and then one that the session answers'
                taken_over
                if [[ -n $mistake ]]; then at[mistake]=; else at[app.private]=$((${at[app.private]} % 5 + 2)); fi
                rebuilt 0
            fi
            at[mistake]=
            end TERM
            [[ $count == 0 ]] || break
        done
        [[ $count == 1 ]] || fail 'the session was always done before it saw the edit'
    done
    at[low.more]=
}

# Cross the threshold on a small edit with a large comment. The reading may come before the
# answer or just after it. In either case the session must let go before we send another request.
idle_limit() {
    [[ -d /proc/self/task ]] || return 0
    local way number before first=$rattle found expected by_process all
    measure_small_build
    for way in --incremental --watch; do
        title="the ordinary wait after a build with $way, above the memory limit"
        if [[ $way == --watch ]]; then
            copy_compiler "$PWD/after-limit"
            rattle=$PWD/after-limit
        fi
        begin "$way" --disk-cache=off --session-memory="$number"
        built
        started 0
        before=$(does with)
        below_limit || fail 'the small build reached the limit before the edit'
        if [[ $way == --watch ]]; then chmod 644 after-limit; fi
        cp app.rt longer
        { echo; large_comment; } >> longer
        mv longer app.rt
        if [[ $way == --incremental ]]; then
            printf '\npart of the next request' >&"$input"
            built
        else
            # The first helper cannot start, even if the large edit itself needed one.
            # When the sampler is late, the session finishes that edit on its own.
            found=$(answer)
            if [[ $found == ok ]]; then
                [[ $(does with) == "$before" ]] || fail 'the comment changed the program'
                says_now > /dev/null
                until_it has_said 'this session has reached its limit'
                answers_once 0.01
                put low.txt 8
                found=$(answer)
            fi
            [[ $found == failed ]] || fail 'it said nothing when the first process could not start'
            says_once "error: the compiler can't start itself again"
            says_now > /dev/null
            [[ $(answer 0.5) == none && ! -e with ]] || fail 'it repeated the failure or left an old program'
            chmod 755 after-limit
        fi
        until_it has_said 'this session has reached its limit'
        [[ $(answer 0.3) == none ]] || fail 'it answered without a request'
        idle_memory || fail 'the session did not cross the limit and release its memory while idle'
        answers_once 0.01
        put low.txt 9
        if [[ $way == --incremental ]]; then echo >&"$input"; fi
        built
        [[ $(does with) != "$before" ]] || fail 'it missed an edit of an included file'
        says_once 'this session has reached its limit'
        if [[ $way == --watch ]]; then end TERM; else end; fi
        rattle=$first
    done
    rm -f after-limit

    # A late reading must not cancel the save that was due after an answer.
    for way in --incremental --watch; do
        title="a save due after an idle memory release with $way"
        rm -rf kept/.cache
        begin "$way" --disk-cache=on --session-memory="$number"
        built 1
        expected='app low mid up'
        if [[ $way == --watch ]]; then
            # The save of the first build comes before the edit. So what is written from then on is from the one in question.
            until_saved has_saved 4
            started 1
            expected=app
        fi
        stems > before
        cp app.rt longer
        { echo; large_comment; } >> longer
        answers_once 0.01
        mv longer app.rt
        if [[ $way == --incremental ]]; then echo >&"$input"; fi
        found=$(answer)
        # If the session was past its limit before it could answer, a process has made this build, and saved for itself.
        # Otherwise the one save comes later: after five seconds in a session that watches, or else at the end of its input.
        sleep 0.1
        by_process=$(tail -n +$((starts + 1)) seen_at | grep -c ' build$' || true)
        all=$((starts + 1)) starts=$((starts + by_process))
        as_new "$found"
        answers_once
        until_it has_said 'this session has reached its limit'
        if [[ $way == --watch ]]; then
            until_saved is_another
            until_it is_idle
            only_the_save
            end TERM
        else
            started 0
            end
            [[ $(< with.status) == 0 ]] || fail 'the session failed at the end of its input'
        fi
        found=$(cut -d ' ' -f 2 seen_at | xargs)
        [[ $(all_started) == "$all" ]] || fail "it started $(all_started) processes in all ($found), and not $all"
        # This has to come before the next process, which would make again what is missing.
        stems > after
        [[ $(lists kept | wc -l) == 4 && $(written) == "$expected" ]] ||
            fail "the session gave up the pending save: what was written is '$(written)', and not '$expected'"
        says_once 'this session has reached its limit'
        run kept with --disk-cache=on
        run empty without --disk-cache=off
        cmp with without || fail 'using the save after the last request gives another program'
    done

    title='a missing include when the session lets go'
    begin --watch --disk-cache=off --session-memory="$number"
    built
    started 0
    {
        sed 's/"low.txt"/"later.txt"/' low.rt
        large_comment
    } > longer
    mv longer low.rt
    built
    [[ $(< without.status) != 0 ]] || fail 'it accepted the missing include'
    until_it has_said 'this session has reached its limit'
    [[ $(answer 0.5) == none ]] || fail 'it repeated the failure without an edit'
    put later.txt 9
    built
    [[ -x with ]] || fail 'adding the missing include gave no program'
    end TERM
    rm later.txt

    # Only resolving the macro tells the loader that it has to try top/d.rs.
    title='a missing module named by an expansion when the session lets go'
    at[low.more]='#[macro_export] macro_rules! first { ($name:ident) => { mod $name; }; }'
    at[app.more]='mod top;'
    mkdir top
    put top.rs 'pub fn get() -> u8 { 1 }'
    begin --watch --disk-cache=off --session-memory="$number"
    built
    started 0
    {
        echo 'low::first!(d); pub fn get() -> u8 { d::get() }'
        large_comment
    } > longer
    mv longer top.rs
    built
    [[ $(< without.status) != 0 ]] || fail 'it accepted the missing module'
    until_it has_said 'this session has reached its limit'
    [[ $(answer 0.5) == none ]] || fail 'it repeated the failure without an edit'
    put top/d.rs 'pub fn get() -> u8 { 8 }'
    built
    [[ -x with ]] || fail 'adding the missing module gave no program'
    end TERM
    rm top/d.rs top.rs
    rmdir top
    at[app.more]= at[low.more]=
}

# A file appears after the cached helper has started but before the session can publish its program.
# The in-memory handover must leave it where it is, without giving a second answer.
newer_at_handover() {
    local way=--watch
    title='the first process finds a newer file at the output'
    sources
    run kept fresh --disk-cache=on
    [[ -x fresh ]] || fail 'could not fill the cache'
    mv low.rt original.rt
    mkfifo low.rt
    prepared=yes begin --watch --disk-cache=on
    (
        exec 3> low.rt
        mv -f original.rt low.rt
        put with newer
        cat low.rt >&3
    ) &
    wait_for_writer "$!" "$server"
    [[ $(answer) == failed ]] || fail 'the first process replaced another file'
    started 1
    says_once "error: can't write with:"
    says_now > /dev/null
    [[ $(answer 2) == none ]] || fail 'another answer without an edit'
    [[ $(< with) == newer ]] || fail 'the handover removed or changed the newer file'
    rm with
    ln -s no_such_program with
    at[app.private]=$(("${at[app.private]}" % 5 + 2))
    rebuilt
    [[ ! -L with && ! -e no_such_program ]] || fail 'a build followed a dangling output link'
    end TERM
}

# A directory can get in the way between a good build and the next edit. Keep any other name for
# the old program, the directory and its contents, and a file that somebody else has since written.
blocked_partial() {
    local kind old=${at[app.private]}
    for kind in linked replaced; do
        title="a directory at the partial name, with the program $kind"
        at[app.private]=1
        begin --incremental --disk-cache=off
        built
        mkdir with.partial
        echo kept > with.partial/marker
        if [[ $kind == linked ]]; then ln with earlier; else put with another; fi
        at[app.private]=2; edit
        echo >&"$input"
        [[ $(answer) == failed ]] || fail 'it accepted the failed move'
        says_once "error: can't move with:"
        [[ $(< with.partial/marker) == kept ]] || fail 'it changed the directory'
        if [[ $kind == linked ]]; then
            [[ ! -e with && -x earlier && $(does earlier) == "$(does without)" ]] || fail 'it left or damaged the program'
            rm earlier
        else
            [[ $(< with) == another ]] || fail 'it removed an unrelated file'
            rm with
        fi
        says_now > /dev/null
        rm with.partial/marker
        rmdir with.partial
        answers_once 0.01
        echo >&"$input"
        built
        end
        [[ $(< with.status) == 0 ]] || fail 'it never recovered from the failed move'
    done
    at[app.private]=$old
}

# The helper only needs a numbered file. The session needs the unnumbered one for the next edit.
# When it takes over, report both its own build error and the failed move, and take the helper's program away.
both_errors() {
    title='a blocked partial name at handover and a failed move'
    rm -rf kept/.cache
    at[low.more]='#[inline(never)] pub fn large(n: usize) -> u8 { let all = [[1u8; 1 << 40]; 1 << 30]; all[n][n] }'
    check 1 app low mid up
    # The unused function is no obstacle to either build.
    begin --watch --disk-cache=off
    built
    end TERM
    mkdir with.partial
    echo kept > with.partial/marker
    begin --watch --disk-cache=off
    [[ $(answer) == failed ]] || fail 'the in-memory build ignored the blocked name'
    says_once 'error: this session needs with.partial for its previous program'
    [[ ! -e with ]] || fail 'it published a program after a failed build'
    cp with.said refused
    end TERM
    begin --watch --disk-cache=on
    [[ $(answer) == ok && $(answer) == failed ]] || fail 'it missed an answer at handover'
    says_once "error: can't move with:"
    diff <(cat fresh.said refused) <(grep -vF "error: can't move with:" with.said) || fail 'it lost a build diagnostic'
    [[ ! -e with && -d with.partial && $(< with.partial/marker) == kept ]] || fail 'it left the program or changed the directory'
    started 1
    end TERM
    rm with.partial/marker
    rmdir with.partial
    at[low.more]=
}

# A helper compiles the joined program from the cache. A session compiles even a function that has
# no callers yet. A fallback note for that function should lead to a second answer at handover.
different_notes() {
    title='the same note in both builds'
    rm -rf kept/.cache
    at[low.more]=$deep at[app.private]='low::dive(1)' options=(--notes)
    check 1 app low mid up
    begin --watch --disk-cache=on
    built
    started 1
    end TERM

    title='only the in-memory session reaches the fallback'
    at[app.private]=1
    check 1 app
    if grep -qF 'low::deep' fresh.said; then fail 'the joined build reached an unused function'; fi
    begin --watch --disk-cache=off
    [[ $(answer) == ok ]] || fail 'the session failed the reference build'
    grep -qF 'low::deep' with.said || fail 'there is no different note to compare'
    [[ $(answer 0.3) == none ]] || fail 'a single build gave two answers'
    cp with.said full.said
    end TERM
    begin --watch --disk-cache=on
    [[ $(answer) == ok && $(answer) == ok ]] || fail 'it missed a difference in the two answers'
    [[ $(answer 0.3) == none ]] || fail 'it answered a third time'
    diff <(cat fresh.said full.said) with.said || fail 'the session did not give both sets of notes in order'
    [[ $(does with) == "$(does fresh)" ]] || fail 'the program changed with the note'
    started 1
    end TERM
}

# What a session keeps while nobody edits.
pauses() {
    local found mark early
    title='a session that watches'
    rm -rf kept/.cache
    begin --watch --disk-cache=on
    found=$(answer)
    started 1
    [[ -z $(lists kept) ]] || fail 'it writes files before anybody has paused'
    cp with first
    mark=$(stat -c '%i %Z' with)
    as_new "$found"
    answers_once
    until_saved has_saved 4
    started 1
    early=$(lists kept | xargs stat -c %.3Z | too_soon)
    [[ -z $early ]] || fail "it writes files $early seconds after a build"
    [[ $(stat -c '%i %Z' with) == "$mark" ]] && cmp with first || fail 'the save has changed the program'
    title='an edit in a session'
    stems > before
    at[mid.private]=6; rebuilt
    until_saved is_another
    until_it is_idle
    stems > after
    [[ $(written) == mid ]] || fail "it wrote '$(written)', and not mid"
    started 1
    title='nothing is edited any more'
    sleep 7
    started 0
    title='a session that was interrupted'; end INT
    all_kept

    title='a session with a mistake'
    begin --watch --disk-cache=on
    built
    started 1
    taken_over
    at[mistake]=up; rebuilt
    sleep 7
    started 0
    title='the mistake is gone'
    at[mistake]= at[up.private]=4; rebuilt
    one_save
    end KILL
    all_kept

    title='a session that lines tell when to build'
    local way=--incremental
    begin --incremental --disk-cache=on
    built
    started 1
    taken_over
    at[low.private]=3; rebuilt
    started 0
    # A file that was young when the session read it is read again in any case, and after this line none is any more.
    title='an edit of an old file, in a session that lines tell when to build'
    answers_once 4
    echo >&"$input"
    built
    at[low.private]=6; rebuilt
    started 0
    end
    [[ $(< with.status) == 0 && $(does with) == "$(does without)" ]] || fail 'its end has changed the program'
    all_kept
    title='one whose last build failed'
    begin --incremental --disk-cache=on
    built
    started 1
    taken_over
    at[mistake]=low; rebuilt
    started 0
    end
    [[ $(< with.status) == 1 ]] || fail "it ends with $(< with.status)"
    # With one thread, `side` comes after the mistake.
    title='a mistake that nobody has told the session of'
    rm -rf kept/.cache
    threads=1 at[mistake]= at[order]='low mid up side app'
    begin --incremental --disk-cache=on
    built
    started 1
    at[mistake]=mid; edit
    end
    [[ $(< with.status) == 0 && $(saved) == 'low side' ]] || fail "it ends with $(< with.status), and has kept '$(saved)'"
    threads=4 at[mistake]= at[order]='low mid up app'

    title='a session that nobody told to keep anything'
    way=--watch
    rm -rf kept/.cache
    begin --watch
    built
    at[low.private]=4; rebuilt
    sleep 7
    started 0
    end TERM
    [[ ! -e kept/.cache ]] || fail 'it wrote something'
}

# Even an uncalled function the backend refuses has MIR, which the saver should keep.
in_vain() {
    local size big=$crates/33333333333333333333333333333333
    local large='pub fn large(n: usize) -> u8 { let all = [[1u8; 1 << 40]; 1 << 30]; all[n][n] }'
    title='a function that only the backend refuses'
    rm -rf kept/.cache
    at[order]='low mid up side app'
    at[mid.more]=$large
    begin --watch --disk-cache=on
    built 1
    until_saved has_saved 5
    sleep 6
    started 1
    [[ $(saved) == 'low mid up side app' ]] || fail "it has kept '$(saved)'"
    title='the function is gone'
    stems > before
    at[mid.more]=; rebuilt
    until_saved is_another
    until_saved has_saved 5
    stems > after
    [[ $(written) == 'app mid up' ]] || fail "it wrote '$(written)' after removing an exported function"
    started 1
    end TERM
    all_kept
    size=$(du -sb $crates | cut -f 1)
    title='a function that only the backend refuses, with one thread'
    rm -rf kept/.cache
    threads=1 at[mid.more]=$large
    begin --watch --disk-cache=on
    built 1
    until_saved has_saved 5
    [[ $(saved) == 'low mid up side app' ]] || fail "it has kept '$(saved)'"
    end TERM
    all_kept
    threads=4 at[mid.more]=

    title='a cache that is too small'
    rm -rf $crates/*
    mkdir $big
    echo x > $big/list
    truncate -s $(((5 << 30) - size / 2)) $big/0000000000000000.rts
    touch -d tomorrow $big/list
    begin --watch --disk-cache=on
    built 1
    until_saved has_said 'this session keeps no more of it there'
    [[ $(lists kept | wc -l) -lt 6 ]] || fail 'the cache has room for all of it'
    started 1
    at[low.private]=5; rebuilt
    sleep 7
    started 0
    says_once "note: the disk cache can't hold all of this program, so this session keeps no more of it there"
    end TERM
    at[order]='low mid up app'
    rm -rf kept/.cache
}

# A damaged file that no mark shows. One save finds it, and no later one.
damaged() {
    title='a damaged file below an edit'
    check 1 app low mid up
    begin --watch --disk-cache=on
    built
    started 1
    taken_over
    sleep 7
    started 0
    flip "$(file_of low rti)" $(($(stat -c %s "$(file_of low rti)") / 2))
    sign "$(list_of low)"
    at[mid.private]=7; rebuilt
    one_save
    [[ -z $(list_of low) ]] || fail 'the damaged file still has a list'
    at[mid.private]=8; rebuilt
    until_saved has_saved 4
    started 1
    end TERM
    all_kept
}

# A program whose save takes some seconds with one thread, and an edit in the middle of it. It replaces the sources, so it
# comes last.
long_program() {
    local crate it plain during before=0 threads=1
    write_app() {
        echo "#![allow(unproved_code)] fn main() -> u8 { (c39::all(5) % 50) as u8 + ${at[app.private]} }"
    }
    sources() {
        local function
        for ((crate = 10; crate < 40; crate++)); do
            {
                echo '#![allow(unproved_code)]'
                for ((function = 0; function < 120; function++)); do
                    echo "pub fn f$function(n: u32) -> u32 { let mut it = n; while it > $crate { if it % 3 == 1 { it -= 1 } it = it / 3 + $function; if it < 200 { return it + n % 7; } } it }"
                done
                if ((crate > 10)); then echo "pub fn all(n: u32) -> u32 { c$((crate - 1))::all(n) + f1(n) }"; else echo 'pub fn all(n: u32) -> u32 { f2(n) }'; fi
            } > c$crate.rt
        done
        write_app > app.rt
    }
    words() {
        echo c10=c10.rt,core
        for ((crate = 11; crate < 40; crate++)); do echo c$crate=c$crate.rt,core,c$((crate - 1)); done
        echo app=app.rt,core,c39
    }
    # Gives how many milliseconds the answer to an edit takes. It fails if that isn't `ok`, or if there is one before the edit.
    timed() {
        local start found
        [[ $(answer 0.01) == none ]] || return 1
        at[app.private]=$1
        # Remaking and comparing all 31 files here can let the save finish before the edit.
        write_app > next-app.rt
        mv -f next-app.rt app.rt
        start=$(date +%s%N)
        found=$(answer)
        echo $((($(date +%s%N) - start) / 1000000))
        [[ $found == ok ]]
    }

    title='an edit during a save'
    rm -rf kept/.cache
    begin --watch --disk-cache=on
    [[ $(answer) == ok ]] || fail 'it fails'
    started 1
    plain=$(timed 11) || fail 'edit 11 fails, or there was another answer before it'
    for it in 12 13; do
        until_saved has_begun $((before + 3))
        during=$(timed $it) || fail "edit $it fails, or there was another answer before it"
        answers_once 0.5
        is_idle || fail 'the save goes on after the edit'
        stems > before$it
        before=$(lists kept | wc -l)
        echo "an edit takes $plain ms, and during a save, which had written $before of 31 crates by then, $during ms"
        [[ $before -lt 31 ]] || fail 'the save was over before the edit'
        [[ $during -lt $((plain + 700)) ]] || fail 'the edit waited for the save'
        started 1
    done
    title='a save that is killed'
    until_saved has_begun $((before + 3))
    it=$(children)
    [[ -n $it ]] || { fail "the save ended before the signal, after $before crates were already saved"; exit 1; }
    kill -9 $it
    sleep 7
    started 1
    says_once "note: what keeps this session's crates on the disk ended early, signal: 9 (SIGKILL)"
    timed 14 > /dev/null || fail 'edit 14 fails, or there was another answer before it'
    title='the end of all these saves'
    until_saved has_saved 31
    started 1
    stems > after
    for it in 12 13; do [[ -z $(comm -23 before$it after) ]] || fail 'a later save made a crate again that was written'; done
    title='a session that is killed during a save'
    rm -rf $crates/*
    at[app.private]=15
    answers_once 0.01
    edit
    [[ $(answer) == ok ]] || fail 'it fails'
    until_saved has_begun 3
    it=$(children)
    end KILL
    before=$(lists kept | wc -l)
    sleep 1
    ! kill -0 $it 2> /dev/null || fail 'the save goes on without its session'
    # It may be done with one more, and by itself it would be done with all of them.
    during=$(lists kept | wc -l)
    [[ $before -lt 25 ]] || fail 'the save was over too soon for this case'
    [[ $during -le $((before + 1)) ]] || fail "the save went on without its session, from $before crates to $during"
    title='a new process after that'
    run kept with --disk-cache=on
    run empty without --disk-cache=off
    [[ $(runs with) == 1 && $(does with) == "$(does without)" ]] || fail 'it finds something wrong'
}

# library CRATE BELOW..: makes its files by the single steps.
library() {
    local it below=(--crate-name "$1") exports=()
    for it in "${@:2}"; do below+=(--interface $it.rti --codegen-interface $it.rtc) exports+=($it.rtg); done
    "$rattle" interface "${below[@]}" --output $1.rti --codegen-output $1.rtc $1.rt
    "$rattle" bodies "${below[@]}" --output $1.rtb --export-output $1.rtg $1.rt
    "$rattle" object --crate-name $1 --output $1.rts $1.rtb "${exports[@]}"
}

outer() {
    echo "#![allow(unproved_code)] pub fn outside(n: u8) -> u8 { n + $1 } pub fn open_to_all<T: Copy>(_it: T) -> u8 { $1 }" > outer.rt
    library outer core
}

# past WAY CACHE OPTION..: a session that is over its limit from the start. CACHE says what its first build finds there.
past() {
    local way=$1 cache=$2 found number seconds=0 names=${at[app.names]}
    outer 1
    given=(core=core.rti outer=outer.rti,core) at[app.names]=core,outer,low,mid,up
    rm -rf kept/.cache
    if [[ $cache != empty ]]; then
        sources
        run kept with --disk-cache=on
    fi
    if [[ $cache == damaged ]]; then
        flip "$(file_of mid rtb)" 0
        sign "$(list_of mid)"
    fi
    title="past the limit with $* and a cache that is $cache"
    begin "$way" --session-memory=1 "${@:3}"
    built
    started 1
    says_once 'note: this session has reached its limit of 0 MiB'

    title+=': an edit'; at[low.private]=$((${at[low.private]} % 7 + 2)); rebuilt
    title+=', an included file'; at[low.text]=$((${at[low.text]} % 9 + 1)); rebuilt
    title+=', a module that is missing'; at[low.more]='mod fresh; pub fn from_it() -> u8 { fresh::it() }'; rebuilt
    title+=', one with a mistake'; put fresh.rt 'pub fn it() -> u8 { "" }'; rebuilt
    title+=', and without it'; put fresh.rt 'pub fn it() -> u8 { 1 }'; rebuilt
    title+=', both files of a module'; mkdir fresh; put fresh/mod.rs 'pub fn it() -> u8 { 2 }'; rebuilt
    title+=', one of them again'; rm -r fresh; rebuilt
    title+=', a module that is gone'; rm fresh.rt; rebuilt
    title+=', and there again'; put fresh.rt 'pub fn it() -> u8 { 3 }'; rebuilt
    title+=', and not needed any more'; at[low.more]=; rebuilt
    # For the compiler, a folder is as good as no file, so nothing has changed.
    title+=', a folder where a file was looked for'
    mkdir part.rs
    found=$(answer 1.5)
    [[ $found == none ]] || fail "it answers '$found', though nothing has changed for it"
    rmdir part.rs
    number=10
    if [[ $(id -u) != 0 ]]; then
        title+=', a file that nobody may read'; chmod 000 part.rt; at[low.path]=/dev/null; rebuilt
        title+=', and one that can be read again'; chmod 644 part.rt; at[low.path]=part.rt; rebuilt
        number=$((number + 2))
    fi
    started $number
    [[ $cache != damaged ]] || seconds=1
    [[ $(runs with) == $((1 + seconds)) ]] || fail "$(($(runs with) - 1)) of its builds ran twice, and not $seconds"
    if [[ ${3-} == --disk-cache=off ]]; then number=0; else number=4; fi
    [[ $(lists kept | wc -l) == $number ]] || fail "$(lists kept | wc -l) crates have files, and not $number"

    # Its files change one after the other, so there may be more builds than one.
    title+=', another library'
    outer 2
    [[ $way == --watch ]] || echo >&"$input"
    reached
    end TERM
    rm -f fresh.rt
    given=(core=core.rti) at[app.names]=$names
}

# Waits through the builds that see only a part of a change, until the program does what a new one does. At least one has to
# answer.
reached() {
    local tries=0 found
    [[ $(answer) != none ]] || fail 'it never answers'
    run empty without --disk-cache=off
    until [[ $(does with) == "$(does without)" ]]; do
        found=$(answer)
        tries=$((tries + 1))
        [[ $found != none && $tries -lt 9 ]] || { fail "its program gives $(does with), and a new one $(does without)"; return 0; }
    done
    while [[ $(answer 0.5) != none ]]; do :; done
    cp with.said with.read
}

# What is written while a process builds may be too late for that one. Then the session builds again.
late() {
    local turn
    title='files that change during a build'
    begin --watch --session-memory=1
    built
    for turn in 1 2 3 4 5 6 7 8 9; do
        title="a file that changes during a build, turn $turn"
        at[app.private]=$((turn + 10)); edit
        sleep 0.0$turn
        at[app.private]=$((turn + 20)); edit
        reached
        # Two texts of one length, within a tick of the clock.
        title="a file that is written twice at once, turn $turn"
        echo $turn > low.txt; echo $((turn - 1)) > low.txt
        at[low.text]=$((turn - 1))
        reached
    done
    end TERM
    at[app.private]=1 at[low.text]=5
}

# A build whose text is gone when it ends has no answer, and nobody hears of an error or a note in that text. The session stands
# still while the text is replaced, so no machine is too fast for this.
gone() {
    local it turn alike number=1 threads=1
    # long [TEXT]: an edit whose build takes a while, with this text besides.
    long() {
        number=$((number + 1))
        at[low.more]=$(for ((it = 0; it < 6000; it++)); do
            echo "pub fn g$it(n: u32) -> u32 { let mut it = n; while it > $number { if it % 3 == 1 { it -= 1 } it = it / 3 + $it; if it < 200 { return it + n % 7; } } it }"
        done; echo "${1-}")
    }
    # The session has begun to build, and stands still.
    caught() {
        until_it is_building
        kill -STOP $server
        [[ $(answer 0.01) == none ]] || fail 'this program is too small for the case'
    }
    freed() { kill -CONT $server; built; }
    title='a crate of many functions'
    long
    begin --watch
    built

    title='an edit during a build'
    long; edit; caught
    at[low.private]=3; edit; freed
    title='an edit during a build that is about to fail'
    long; at[mistake]=low; edit; caught
    at[low.private]=4 at[mistake]=; edit; freed
    title='two files that belong together, and the session has seen only the first'
    long; at[low.field]=other; edit low.rt; caught
    edit; freed

    title='a second file for a module, during a build'
    long; edit; caught
    mkdir part; put part/mod.rs 'pub fn piece() -> u8 { 8 }'; freed
    title+=', and it is gone again'; rm -r part; built
    title='a file that goes during a build'
    long; edit; caught
    rm part.rt; freed
    title+=', and is there again'; edit; built
    title='a module in a folder'
    mkdir part; rm part.rt; at[low.path]=part/mod.rs; edit; reached
    title='a folder that goes and comes back during a build'
    long; edit; caught
    mv part away; mv away part; freed
    title='a folder that goes during a build'
    long; edit; caught
    mv part away; freed
    title+=', and comes back'; mv away part; built
    title='a module in a file again'
    rm -r part; at[low.path]=part.rt; edit; reached

    # The first answer and the next write through the mapping have to fit in one file-clock interval.
    # The next case puts the long build back and stops it before that write.
    title='a short build between writes through one mapping'
    at[low.more]=; edit low.rt; built
    alike=0
    for ((turn = 1; turn <= 5 && alike == 0; turn++)); do
        title="a text of the same size and times, turn $turn"
        twins 2 3
        [[ $(answer) == ok ]] || fail 'it fails with the first text'
        says_now > /dev/null
        answers_once 0.1
        twin second; at[low.part]=3; built
        twin done
    done
    [[ $alike == 1 ]] || fail 'each text had a time of its own'
    alike=0
    for ((turn = 1; turn <= 5 && alike == 0; turn++)); do
        title="a text of the same size and times as the one that a build has read, turn $turn"
        kill -STOP $server
        long; edit low.rt; twins 4 5
        kill -CONT $server
        caught
        twin second; at[low.part]=5; freed
        twin done
    done
    [[ $alike == 1 ]] || fail 'each text had a time of its own'

    if [[ -d /proc/self/task ]]; then
        title='a file that changes all the time'
        at[low.more]=; edit; built
        while :; do echo 1 > low.txt; echo 2 > low.txt; done &
        it=$!
        sleep 0.3
        number=$(used)
        sleep 2
        number=$(($(used) - number))
        kill $it
        wait $it 2> /dev/null || true
        [[ $number -lt 150 ]] || fail "it worked for $number hundredths of a second in two seconds"
        while [[ $(answer 0.5) != none ]]; do :; done
        at[low.text]=6; edit; reached
    fi

    title='a file that gets a different text on every write'
    # The preceding case already removed the functions on Linux. Change the included text on both systems.
    at[low.more]='' at[low.text]=4; edit; built
    # No two of its texts are the same, so each build is late.
    (number=0; while :; do echo $((number++)) > low.txt; done) &
    it=$!
    sleep 0.3
    number=$(used)
    sleep 2
    number=$(($(used) - number))
    kill $it
    wait $it 2> /dev/null || true
    [[ $number -lt 120 ]] || fail "it worked for $number hundredths of a second in two seconds"
    while [[ $(answer 0.5) != none ]]; do :; done
    at[low.text]=6; edit; reached
    end TERM

    title='a note about a function that is gone'
    options=(--notes)
    begin --watch
    [[ $(answer) == ok ]] || fail 'it fails'
    # This edit adds both a function and its caller. Installing the caller first can give a perfectly valid
    # error about the missing function before the second rename. Let the watcher see the pair together.
    restore_note() {
        long "$deep"; at[app.private]='low::dive(1)'
        kill -STOP "$server"
        edit
        kill -CONT "$server"
    }
    restore_note; caught
    long; at[app.private]=1; edit
    kill -CONT $server
    [[ $(answer) == ok ]] || fail 'it fails after the edit'
    ! grep -q 'low::deep' with.said || fail 'it says something of a text that is gone'
    answers_once
    title+=', and there again'
    restore_note
    [[ $(answer) == ok ]] || { tail -20 with.said; fail 'it fails'; }
    grep -q 'low::deep' with.said || fail 'there is no note to look for'
    end TERM
    options=() at[low.more]= at[low.field]=second at[low.part]=1 at[low.text]=5 at[app.private]=1
}

# Only a Mac links just what the program reaches on every edit. Change only the caller.
links_again() {
    [[ $(uname -s) == Darwin ]] || return 0
    local threads=1 way=--incremental
    local before=${at[low.more]} initial=${at[app.private]}
    title='an unused function on a Mac whose definition is missing'
    at[low.more]='unsafe extern "Rattle" { pub safe fn missing() -> u8; }
#[inline(never)] pub fn calls_missing() -> u8 { missing() }'
    begin "$way" --disk-cache=off
    built
    [[ -x with ]] || fail 'there is no program before the edit'

    title='the same function reached by an edit in another crate'
    at[app.private]='low::calls_missing()'
    rebuilt
    [[ ! -e with ]] || fail 'there is still a program after a link error'
    # built compared just this edit's diagnostics with those of the fresh build.
    grep -q 'no object defines .*missing' without.said || fail 'there is no link error'

    title='the undefined function is out of reach again'
    at[app.private]=$initial
    rebuilt
    [[ -x with ]] || fail 'the program did not come back'
    started 0
    end
    at[low.more]=$before
}

# How long the session has worked so far, in hundredths of a second.
used() {
    if [[ -d /proc/self/task ]]; then awk '{ print $14 + $15 }' /proc/$server/stat
    else ps -o time= -p $server | awk -F '[:.]' '{ print ($1 * 60 + $2) * 100 + $3 }'; fi
}

# Its first function has a note.
deep='pub fn deep<T: Copy>(n: u8, it: T) -> u8 { if n == 0 { 0 } else { deep(n - 1, (it, it)) } }
pub fn dive(n: u8) -> u8 { deep(n, n) }'

# The notes of a build come once, and so does what the session says of itself.
said_once() {
    local way number
    at[low.more]=$deep at[app.private]='low::dive(1)' options=(--notes)
    for way in --watch --incremental; do
        title="notes in the first build of a session with $way"
        rm -rf kept/.cache
        begin $way --session-memory=1 --disk-cache=off
        built
        [[ $(grep -c 'low::deep' with.said) -gt 0 ]] || fail 'there is no note to look for'
        at[low.private]=7; rebuilt
        end TERM
        says_once 'from nothing, since the disk cache is off'
        [[ ! -e kept/.cache ]] || fail 'it wrote something'
        # It compiles each crate by itself, so it may have more notes than a new process, but each of them once.
        title="notes in a session with $way that is within its limit"
        begin $way
        [[ $(answer) == ok ]] || fail 'it fails'
        [[ $(grep -c 'low::deep' with.said) -gt 0 ]] || fail 'there is no note to look for'
        [[ -z $(sort with.said | uniq -d) ]] || fail "it says twice: $(sort with.said | uniq -d)"
        end TERM
    done
    options=() at[low.more]= at[app.private]=1

    title='a program of one crate'
    echo '#![allow(unproved_code)] fn main() -> u8 { 7 }' > alone.rt
    at[order]=alone at[start]=alone
    begin --watch --session-memory=1 --disk-cache=on
    built
    end TERM
    says_once 'note: this session uses no disk cache, since it has only one crate to compile'
    says_once 'a new process makes each build, from nothing, since it has only one crate to compile'
    at[order]='low mid up app' at[start]=app

    [[ -d /proc/self/task ]] || return 0
    title='a session just within its limit'
    way=--watch
    begin --watch
    built
    number=$(awk '/^VmHWM/ { print $2 * 1400 }' /proc/$server/status)
    end TERM
    rm -rf kept/.cache
    begin --watch --disk-cache=on --session-memory=$number
    built 1
    until_saved has_saved 4
    at[low.private]=9; rebuilt 1
    ! grep -q 'has reached its limit' with.said || fail 'what the save needs counts as its own'
    end TERM
}

# A cache that is of no use. The session says why, and only once.
of_no_use() {
    local long
    export XDG_CACHE_HOME=/dev/null/none
    title='a session within its limit whose cache has no place'
    begin --watch --disk-cache=on
    built 1
    until_saved has_said 'this session uses no disk cache, since it can'
    started 1
    at[low.private]=6; rebuilt
    one_save
    says_once 'note: this session uses no disk cache, since it can'
    end TERM
    title='one past its limit'
    begin --watch --session-memory=1
    built
    at[low.private]=5; rebuilt
    started 2
    says_once 'note: this session uses no disk cache, since it can'
    end TERM
    unset XDG_CACHE_HOME

    # A save on the end of input has to finish even when its one error is longer than a pipe.
    title='a long path in the last save'
    long=$(printf '/%098304d' 0)
    XDG_CACHE_HOME=$long begin --incremental --disk-cache=on
    built
    end
    [[ $(< with.status) == 0 ]] || fail 'the failed save prevented a clean exit'
    says_once 'this session uses no disk cache, since'
    python3 - "$long" << 'END'
import sys
if (sys.argv[1] + "/rattled/crates").encode() not in open("with.said", "rb").read():
    raise SystemExit("it left out part of the path")
END
}

# A process that was left behind gives no program its name, and nothing of it goes on.
left_behind() {
    local turn signal it
    for turn in 1 2 3 4 5 6 7 8 9; do
        signal=KILL
        ((turn % 2)) || signal=INT
        title="a session that ends by $signal during a build, turn $turn"
        rm -rf kept/.cache
        begin --watch --session-memory=1
        built
        at[low.generic]=$((turn % 3 + 2)); edit
        sleep 0.0$turn
        it=$(children)
        may_answer=yes end $signal
        echo newer > newer
        mv newer with
        sleep 0.7
        [[ $(< with) == newer ]] || fail 'a process that was left behind has put its program there'
        for it in $it; do ! kill -0 $it 2> /dev/null || fail 'a process goes on without its session'; done
        rm -f with
    done
    at[low.generic]=2
}

# The file of the compiler becomes another program while a session runs.
replaced() {
    local first=$rattle found other mistake turn alike problem partial
    copy_compiler "$PWD/own"
    next() { at[mid.private]=$((${at[mid.private]} % 5 + 2)); }
    for other in 'exit 0' 'printf "compiler 00-other\0"; sleep 1' 'kill -9 $$'; do
        rattle=$PWD/own
        title="a compiler that was replaced by one that does '$other', past the limit"
        begin --watch --session-memory=1
        built
        mv own true_one
        printf '#!/bin/sh\n%s\n' "$other" > own
        chmod +x own
        next
        if [[ $other == kill* ]]; then
            edit
            [[ $(answer) == failed ]] || fail 'it says nothing of a process that was killed'
            says_once 'error: the process that built this ended early, signal: 9 (SIGKILL)'
            says_now > /dev/null
            [[ $(answer 1) == none ]] || fail 'it builds again and again'
            mv true_one own
            next; rebuilt
            title='a compiler that nobody may start for a while'
            chmod 644 own
            next; edit
            [[ $(answer) == failed ]] || fail 'it says nothing of a process that never began'
            says_once "error: the compiler can't start itself again"
            says_now > /dev/null
            chmod 755 own
            next; rebuilt
            end TERM
        else
            edit
            [[ $(answer 20) == none ]] || fail 'it goes on with another compiler'
            says_once "error: this session can't go on, since another program is at "
            end
            [[ $(< with.status) == 1 ]] || fail "it ends with $(< with.status)"
            mv true_one own
        fi
    done
    title='a compiler that was replaced before a save'
    rm -rf kept/.cache
    begin --watch --disk-cache=on
    found=$(answer)
    started 1
    mv own true_one
    printf '#!/bin/sh\nexit 0\n' > own
    chmod +x own
    rattle=$PWD/true_one
    as_new "$found"
    answers_once
    one_save
    until_it has_said 'keeps no more on the disk'
    says_once 'note: this session keeps no more on the disk, since another program is at '
    next; rebuilt
    sleep 7
    started 0
    says_once 'keeps no more on the disk'
    end TERM

    # This one is done with everything, and then waits for as long as `held` is there.
    mv true_one own
    rattle=$PWD/own
    begin --watch --session-memory=1
    built
    mv own true_one
    cat > own << 'END'
#!/bin/sh
here=${0%/*}
"$here/true_one" "$@" > "$here/told.$$"
status=$?
cat "$here/told.$$"
if [ -e "$here/hold" ]; then
    tr '\0' '\n' < "$here/told.$$" | awk '$1 == "ready" { print $2 }' > "$here/ready"
    mv "$here/hold" "$here/held"
fi
while [ -e "$here/held" ]; do sleep 0.01; done
look=$(tr '\0' '\n' < "$here/told.$$" | grep '^look ' | head -n 1)
[ ! -e "$here/once" ] || printf 'look 7 1 7 %s\0%s\0' "$(echo "$look" | cut -d ' ' -f 5-)" "$look"
rm -f "$here/once" "$here/told.$$"
if [ -e "$here/late" ]; then
    case $(cat "$here/late") in exit) exit 17 ;; signal) kill -9 "$$" ;; esac
fi
exit $status
END
    chmod +x own
    started 1

    # The real compiler has finished, but the session has yet to hear how its process ended.
    for problem in exit signal replacement newer; do
        title="a finished program before the helper exits, $problem"
        echo "$problem" > late
        : > hold
        next; edit
        until_it test -e held
        [[ ! -e with ]] || fail 'the helper published its program before exiting'
        [[ $(< ready) =~ ^[0-9]+$ ]] || { fail 'no numbered file was ready'; exit 1; }
        partial=with.$(< ready).partial
        [[ -s $partial ]] || fail 'there is no complete file to publish'
        case $problem in
            replacement) put "$partial" another ;;
            newer) put with newer ;;
        esac
        rm held
        [[ $(answer) == failed ]] || fail 'the session accepted a failed or replaced program'
        rm late
        if [[ $problem == newer ]]; then
            [[ $(< with) == newer ]] || fail 'it changed a newer output'
            rm with
        else
            [[ ! -e with ]] || fail 'a failed build left a program'
        fi
        if [[ $problem == replacement ]]; then
            [[ $(< "$partial") == another ]] || fail 'it changed an unrelated file'
            rm "$partial"
        else
            [[ ! -e $partial ]] || fail 'it left its own numbered file'
        fi
        started 1
        says_now > /dev/null
        next; rebuilt
        started 1
    done

    for mistake in '' mid; do
        title="an edit after a process has read everything${mistake:+ and found a mistake}"
        : > hold
        at[mistake]=$mistake; next; edit
        until_it test -e held
        at[mistake]=; next; edit
        rm held
        built
        started 2
    done
    alike=0
    for ((turn = 1; turn <= 5 && alike == 0; turn++)); do
        title="a text of the same size and times as the one that a process has read, turn $turn"
        : > hold
        twins 2 3
        until_it test -e held
        twin second; at[low.part]=3
        rm held
        built
        twin done
        started 2
    done
    [[ $alike == 1 ]] || fail 'each text had a time of its own'
    title='a process that finds two texts in one file, and then the first one again'
    : > once
    next; rebuilt
    started 2
    end TERM

    # Linux can start a file that has no name any more, but only as long as somebody has it open.
    if [[ -d /proc/self/fd ]]; then
        title='a compiler that can not start itself, and so has nothing to watch'
        cp "$first" gone
        exec 9< gone
        rm gone
        rattle=/proc/self/fd/9
        begin --watch --session-memory=1
        [[ $(answer) == failed ]] || fail 'it says nothing of a process that never began'
        says_once "error: the compiler can't start itself again"
        end
        [[ $(< with.status) == 1 ]] || fail "it ends with $(< with.status)"
        exec 9<&-
    fi
    rattle=$first
}

# A probe with the wrong name only asks this compiler for its own.
helper_name() {
    "$rattle" build --unproved --incremental --for-session=first:probe --crate-name app --output with \
        "${given[@]}" $(words) | tr '\0' '\n' | sed -n 's/^compiler //p'
}

# Asking only for a save never builds a program, even if the cache is off.
save_only() {
    title='a save with the cache switched off'
    sources
    echo keep > untouched
    python3 - "$rattle" "$(helper_name)" "${given[@]}" $(words) << 'END'
import subprocess, sys

_, compiler, name, *crates = sys.argv
command = [compiler, "build", "--unproved", "--incremental", "--disk-cache=off",
           "--for-session=save:" + name, "--crate-name", "app", "--output", "untouched", *crates]
child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
try:
    status = child.wait(timeout=20)  # keep the helper's input open until it exits
    said, errors = child.stdout.read(), child.stderr.read()
    if status or errors or not said.startswith(b"compiler " + name.encode() + b"\0") or b"ready " in said:
        raise SystemExit(f"a save made a build or failed: {status}, {said!r}, {errors!r}")
finally:
    child.kill()
    child.wait()
END
    [[ $(< untouched) == keep ]] || fail 'it changed the program'
    ! compgen -G 'untouched.*.partial' > /dev/null || fail 'it made a partial program'
}

# Once the helper has linked, a failed note is no reason to build a second time.
failed_note() {
    title='a note after a successful link'
    sources
    mkdir note-home
    HOME="$PWD/note-home" python3 - "$rattle" "$(helper_name)" "${given[@]}" $(words) << 'END'
import os, pathlib, subprocess, sys, tempfile

_, compiler, name, *crates = sys.argv
command = [compiler, "build", "--unproved", "--incremental", "--disk-cache=on",
           "--for-session=build:" + name, "--crate-name", "app", "--output", "note", *crates]
# A closed descriptor can silently discard a diagnostic. Give it a pipe that returns EAGAIN instead.
reader, writer = os.pipe()
with os.fdopen(reader, "rb"), os.fdopen(writer, "wb") as errors, tempfile.TemporaryFile() as said:
    os.set_blocking(writer, False)
    for data in (b"x" * 4096, b"x"):
        try:
            while os.write(writer, data):
                pass
        except BlockingIOError:
            pass
    child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=said, stderr=errors)
    try:
        status = child.wait(timeout=20)
        said.seek(0)
        replies = said.read().split(b"\0")
    finally:
        child.kill()
        child.wait()
ready = [frame for frame in replies if frame.startswith(b"ready ")]
if status != 1 or len(ready) != 1 or any(frame.startswith((b"closed ", b"retried ")) for frame in replies):
    raise SystemExit(f"expected one link and a failed note: {status}, {replies!r}")
pathlib.Path(f"note.{int(ready[0].split()[1])}.partial").unlink()
END
}

# Make the helper wait while reading a module. A killed process can't flush on exit, so its report
# of the root file has to be in the pipe already.
flushed() {
    title='the last look before a signal'
    sources
    mv part.rt saved-part
    # This dev build reads core.rts. Even an unused pipe at the baseline name must not stop it.
    mkfifo part.rt core.rto
    python3 - "$rattle" "$(helper_name)" "${given[@]}" $(words) << 'END'
import os, select, subprocess, sys, time

_, compiler, name, *crates = sys.argv
command = [compiler, "build", "--unproved", "--watch", "--threads=1", "--disk-cache=off",
           "--for-session=build:" + name, "--crate-name", "app", "--output", "with", *crates]
child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
try:
    deadline = time.monotonic() + 20
    data = b""
    while not any(frame.startswith(b"look ") and frame.endswith(b" low.rt") for frame in data.split(b"\0")[:-1]):
        if not select.select([child.stdout], [], [], max(0, deadline - time.monotonic()))[0]:
            raise SystemExit("the helper did not flush its look at low.rt")
        block = os.read(child.stdout.fileno(), 4096)
        if not block:
            raise SystemExit("the helper ended before it read the module")
        data += block
finally:
    child.kill()
    child.wait()
END
    rm part.rt core.rto
    mv saved-part part.rt
}

# More names than a pipe holds at once.
many_files() {
    local way it long=a_module_with_a_name_so_long_that_a_thousand_of_them_fill_more_than_a_pipe
    title='a crate of a thousand files'
    for ((it = 0; it < 1000; it++)); do echo "pub fn it() -> u16 { $it }" > ${long}_$it.rt; done
    at[low.more]=$(for ((it = 0; it < 1000; it++)); do echo "mod ${long}_$it;"; done)
    for way in --watch --incremental; do
        begin $way --session-memory=1
        built
        at[low.private]=$((${#way} % 5 + 2)); rebuilt
        end TERM
    done
    at[low.more]=
    rm ${long}_*
}

case ${!#} in
    within) links_again; failed_note; pauses; in_vain; damaged; said_once; of_no_use; save_only; gone; long_program ;;
    first) first_answer; meanwhile; watched_meanwhile; idle_limit; newer_at_handover; blocked_partial; both_errors; different_notes ;;
    past)
        past --watch empty
        past --watch full
        past --watch damaged
        past --watch empty --disk-cache=off
        past --incremental empty
        past --incremental damaged
        late
        left_behind
        replaced
        flushed
        many_files
        ;;
    *) echo 'the last argument is within, first or past'; exit 1 ;;
esac
trap - EXIT
echo "$failures cases failed, after $SECONDS seconds"
exit $((failures > 0))
