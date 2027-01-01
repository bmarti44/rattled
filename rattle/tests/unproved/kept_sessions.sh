#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Checks what a session does with the cache on the disk. With `--disk-cache=on` it has its crates kept there while nothing is
# edited, so that the next new process finds them. Past its limit of memory, a new process makes each of its builds. After
# each edit it has to answer once, with what a new process without a cache says, and with a program that does the same. Each
# process that it starts is written down with its purpose, since one too many would hide what a case looks for. The last
# argument is `within`, `first` or `past`.
source "$(dirname "$0")/kept_crates.sh"

starts=0 input= output= server= alive= mode= ended= way=--watch held=()
trap 'status=$?
    [[ -z $server ]] || kill -9 $(children) $server 2> /dev/null || true
    [[ ${#held[@]} == 0 ]] || end_held
    [[ $status == 0 ]] || echo "it ended in the case '"'\$title'"', with the status $status"' EXIT

# A session starts each of its processes by the path that it had itself when it began. While these tests run, another file is at
# that path, the recorder: it writes down when it was started and what for, and then becomes the compiler. So each process is in
# `helpers` before it can do anything, with its time, its purpose and its number, however busy the machine is. Whoever sees what
# it did can rely on that, and so can whoever looks once all of them have ended. Only a process that is killed before the
# recorder has come that far leaves no line, and that was no compiler yet.
#
# The session itself has to begin as the compiler. On Linux that one has a file without a name. The system gives its path with
# ` (deleted)` at the end, and the recorder is at just that path. A Mac can't start such a file. There the session's own file is
# at the path until the system has made the process from it, which then stands still (see `standing`).
#
# A Mac checks a file of a program before it starts that for the first time, at just that path. For the compiler this takes
# some seconds, so the files of the next two sessions are made and checked while a case goes on.
make_ready() {
    local number
    for ((number = 1; ; number++)); do
        while [[ $(compgen -G 'session/*/ready' | wc -l) -ge 2 ]]; do
            kill -0 $$ 2> /dev/null || return 0
            sleep 0.1
        done
        mkdir session/$number
        ln -s ../rattle.dylib session/$number/rattle.dylib
        /bin/cp -c session/whole session/$number/rattle
        session/$number/rattle --version > /dev/null 2>&1 || true
        : > session/$number/ready
    done
}
if [[ -d /proc/self/fd ]]; then
    copy_compiler "$PWD/session"
    exec {nameless}< session
    rm session
    again="$PWD/session (deleted)"
else
    mkdir session
    copy_compiler "$PWD/session/whole"
    sessions=0
    make_ready &
    disown
fi

# becomes [COMMAND]: the file at the session's path writes a start down, and then does that, or is the compiler in use.
#
# For a save it takes the time from the system, since this process may have had to wait for a processor until it came to that.
# Linux says it to 10 ms, as the ticks between the start of the machine and that of the process, and a Mac to the microsecond.
#
# If it can't write a start down, it says that in the pipe `alive`, where `settle` finds it, and does nothing else.
#
# If there is a file `held_back`, a save stands still before it begins, and then gives way to everything else (see `hold_save`).
becomes() {
    {
        printf '#!%s\nplace=%q\nstarted_at=%q\n' "$BASH" "$PWD" "$started_at"
        cat << 'END'
kind=unknown
for word; do [[ $word != --for-session=* ]] || { kind=${word#*=} kind=${kind%%:*}; }; done
began=${EPOCHREALTIME/[.,]/}
if [[ $kind == save ]]; then
    if [[ -r /proc/$$/stat ]]; then
        read -r line < /proc/$$/stat
        fields=(${line##*) })
        while :; do
            from=${EPOCHREALTIME/[.,]/}
            read -r up _ < /proc/uptime
            now=${EPOCHREALTIME/[.,]/}
            ((now - from > 5000)) || break
        done
        began=$((now - (10#${up/./} - fields[19]) * 10000))
    else
        began=$(python3 -c "$started_at" $$)
    fi
fi
[[ $began =~ ^[0-9]+$ ]] &&
    printf '%d.%06d %s %d\n' $((began / 1000000)) $((began % 1000000)) "$kind" $$ >> "$place/helpers" ||
    { echo 'the start of a process could not be written down' > "$place/alive"; exit 1; }
if [[ $kind == save && -e $place/held_back ]]; then
    renice -n 19 $$ > /dev/null 2>&1
    kill -STOP $$
fi
END
        echo "${1:-exec $(printf %q "$rattle") \"\$@\"}"
    } > recorder
    chmod +x recorder
    mv -f recorder "$again"
}

# On a Mac: when that process was started, in microseconds. With PROC_PIDTBSDINFO the system gives it as the last two numbers.
started_at='
import ctypes, sys

info = (ctypes.c_uint64 * 17)()
size = ctypes.CDLL(None).proc_pidinfo(int(sys.argv[1]), 3, ctypes.c_uint64(0), info, ctypes.sizeof(info))
print(info[15] * 1000000 + info[16] if size == ctypes.sizeof(info) else "unknown")
'

# On a Mac: turns this process into that program, which stands still before its first instruction.
standing='
import ctypes, os, signal, sys

for ignored in (signal.SIGPIPE, signal.SIGXFSZ):
    signal.signal(ignored, signal.SIG_DFL)  # Python ignores them, and a program inherits that
SETEXEC, START_SUSPENDED = 0x40, 0x80
system, attributes, process = ctypes.CDLL(None), ctypes.c_void_p(), ctypes.c_int()
system.posix_spawnattr_init(ctypes.byref(attributes))
system.posix_spawnattr_setflags(ctypes.byref(attributes), ctypes.c_short(SETEXEC | START_SUSPENDED))
words = [os.fsencode(it) for it in sys.argv[1:]]
settings = [name + b"=" + value for name, value in os.environb.items()]
words, settings = ((ctypes.c_char_p * (len(it) + 1))(*it, None) for it in (words, settings))
sys.exit(os.strerror(system.posix_spawn(ctypes.byref(process), words[0], None, ctypes.byref(attributes), words, settings)))
'
is_standing() {
    local state
    if [[ -d /proc/self/task ]]; then
        state=$(cat /proc/$1/stat 2> /dev/null) || return 1
        state=${state##*) }
    else
        state=$(ps -o state= -p $1) || return 1
    fi
    [[ $state == T* ]]
}

# begin OPTION..: starts a session, whose program is `with`. The first option says how it hears of an edit. With `plain=yes` it
# has no recorder, and `instead` is what the recorder does from the start, as for `becomes`.
begin() {
    local listed=($(words)) program=("$rattle")
    [[ ${prepared-} == yes ]] || sources
    rm -f with with.said with.status
    : > helpers
    : > with.said
    : > with.read
    [[ -p alive ]] || mkfifo alive
    if [[ ${plain-} != yes ]]; then
        if [[ -n ${nameless-} ]]; then
            becomes "${instead-}"
            program=("/proc/self/fd/$nameless")
        else
            sessions=$((sessions + 1))
            again=$PWD/session/$sessions/rattle
            until_it test -e "${again%/*}/ready"
            rm "${again%/*}/ready"
            program=(python3 -c "$standing" "$again")
        fi
    fi
    mode=$1 ended=
    # Whoever reads `alive` comes to its end once the session and all of its processes are gone, since each of them has it open.
    # Without a terminal, bash has what it starts in the background ignore an interrupt.
    coproc SESSION {
        exec {alive}> alive
        exec env --default-signal=INT HOME="$PWD/kept" "${program[@]}" build --unproved --threads $threads "$@" \
            "${options[@]}" --crate-name ${at[start]} --output with "${given[@]}" "${listed[@]}" 2> with.said
    }
    server=$SESSION_PID input=${SESSION[1]}
    # Bash closes its own end once the session has ended.
    exec {output}<&"${SESSION[0]}" {alive}< alive
    if [[ ${program[0]} == python3 ]]; then
        until_it is_standing $server
        becomes "${instead-}"
        kill -CONT $server
    fi
}

children() {
    if [[ -d /proc/self/task ]]; then
        cat /proc/$server/task/*/children 2> /dev/null || true
    else
        pgrep -P $server || true
    fi
}

has_started() { [[ $(($(wc -l < helpers) - starts)) -ge $1 ]]; }

# Reads once what the session has started since the last time: its `kinds`, as `first save`, and the `pids`. Nobody reads that
# part of the record again. So what is judged is also what is counted, and a process that comes later counts for the next time.
# Each of its saves has to be in time.
look() {
    local line lines form=$'^[0-9]+\\.[0-9]{6} (first|build|save) ([0-9]+)\n$'
    kinds=() pids=()
    mapfile -s $starts lines < helpers
    for line in "${lines[@]}"; do
        [[ $line =~ $form ]] || { fail "this is no start of a process: '$line'"; exit 1; }
        kinds+=("${BASH_REMATCH[1]}") pids+=("${BASH_REMATCH[2]}")
    done
    in_time "${lines[@]}"
}

# started KIND..: the session has started just these since the last time, or `nothing`.
started() {
    sleep 0.1
    look
    [[ ${kinds[*]:-nothing} == "$*" ]] || fail "it started '${kinds[*]:-nothing}', and not '$*'"
    starts=$((starts + ${#kinds[@]}))
}

# began KIND..: the same, but the save that is due may have begun, too, and counts for the next time.
began() {
    look
    counted "$@"
}

counted() {
    local found=${kinds[*]} expected="$*"
    [[ $expected != nothing ]] || expected=
    [[ $found == "$expected" || $found == "${expected:+$expected }save" ]] ||
        fail "it started '${found:-nothing}', and not '$*', after which only a save may be due"
    starts=$((starts + $(wc -w <<< "$expected")))
}

# times NUMBER KIND: that kind so many times.
times() {
    local it
    for ((it = 0; it < $1; it++)); do echo "$2"; done
}

# end [SIGNAL]: ends the session that way, or, without one, by the end of its input. Then none of its answers may be left. With
# `rest` a case says what it has started since the last time, by the time that all of that has ended, too: as for `started`, or
# `any`. Where a case says nothing, that is at most the save that is due.
end() {
    stop "$@"
    settle
}

stop() {
    ended=${EPOCHREALTIME/,/.}
    if [[ -n ${1-} ]]; then kill -s "$1" $server; fi
    exec {input}>&-
    until_it has_ended
    has_ended || kill -9 $server
    wait $server 2> /dev/null && echo 0 > with.status || echo $? > with.status
}

settle() {
    local status=0 left
    read -r -t $patience -u "$alive" left || status=$?
    [[ $status == 1 ]] || { fail "${left:-a process goes on without its session}"; exit 1; }
    left=$(cat <&"$output")
    exec {output}<&- {alive}<&-
    [[ -z $left || -n ${may_answer-} ]] || fail "it has answered once more, with '$left'"
    case ${rest-} in
        any) look ;; # these sessions make only builds, and one of several texts may have needed more than one
        '') began nothing ;;
        *) started $rest ;;
    esac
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
    started nothing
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

# answer [SECONDS]: the next answer, or `none`. Only a wait in which none may come says how long it is. If the time is up in the
# middle of one, that is an answer too.
answer() {
    local word= rest=
    if read -r -t "${1:-$patience}" word <&"$output" || { [[ -n $word ]] && read -r -t 10 rest <&"$output"; }; then
        word+=$rest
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

# built [KIND..]: the session has to answer once, as a new process does.
#
# On a busy machine this can take longer than the five seconds after which a session that watches saves its crates. So where
# such a save is due, this says what has started since the last time, or `nothing`. What comes after that has to be the save,
# and counts for the next `started`.
built() {
    local found
    found=$(answer)
    if [[ $# != 0 ]]; then
        answers_once
        began "$@"
    fi
    as_new "$found"
    answers_once
    [[ $# == 0 ]] || began nothing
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
# for the next one that is lost. So whoever edits after a while looks for one before any file changes, and `end` finds the rest.
answers_once() {
    local found
    found=$(answer "${1:-0.3}")
    [[ $found == none ]] || fail "it answers a second time, with '$found'"
}

# The same after an edit, whether the session watches or waits for a line.
rebuilt() {
    answers_once 0.01
    edit
    asked "$@"
}

# The same after an edit that is there already.
asked() {
    [[ $way == --watch ]] || echo >&"$input"
    built "$@"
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

# one_save [COMMAND..]: waits for the save that is due after the last answer, for what it brings, and for its end. No other
# process may start. Once it has begun it is small work, so this doesn't wait as long as for an answer. The longest, of 31
# crates, was over 8.1 s after the answer.
one_save() {
    local patience=$((latest + 45))
    until_it has_started 1
    [[ $# == 0 ]] || until_it "$@"
    until_it is_idle
    started save
}

# hold_save: waits for the save that is due, and has it stand still once it has written three crates more. So a case has all the
# time it needs while a save is in the middle of its work. It is counted, and `helper` is its process.
#
# With the file `held_back` it has stood still since it began. From there it works for 5 ms at a time, and nobody counts before
# it stands still again. It gives way to everything else. But this shell can also have to wait for a processor, and then the
# save may get past the middle, or be done. So this gives 1 once 25 of the 31 crates have files, and such a save has to come to
# its end.
hold_save() {
    local end=$((SECONDS + patience)) found wanted=$(($(lists kept | wc -l) + 3))
    patience=$((latest + 45)) until_it has_started 1
    started save
    [[ ${kinds[*]} == save ]] || exit 1
    helper=${pids[0]} held+=(${pids[0]})
    until_it stands_or_ended
    until found=$(lists kept | wc -l) && [[ $found -ge $wanted || $SECONDS -ge $end ]]; do
        kill -CONT $helper 2> /dev/null || break
        sleep 0.005
        kill -STOP $helper 2> /dev/null || break
        until_it stands_or_ended
    done
    found=$(lists kept | wc -l)
    if [[ $found -ge 25 ]]; then
        kill -CONT $helper 2> /dev/null || true
        until_it is_idle
        has_saved 31 || fail "the save ended with only $(lists kept | wc -l) of 31 crates"
        return 1
    fi
    if [[ $found -lt $wanted ]] || ! is_standing $helper; then
        fail "the save ended, or never stood in the middle of its work: $found crates have files, and $wanted were wanted"
        exit 1
    fi
}
# A session that is at fault can leave one behind that stands still.
end_held() {
    local it
    for it in "${held[@]}"; do ! is_standing $it || kill -9 $it 2> /dev/null || true; done
}
stands_or_ended() { is_standing $helper || [[ " $(children | xargs) " != *" $helper "* ]]; }

# The last edit was answered by the session itself or by one process that it started. `by` says which.
by_either() {
    look
    if [[ ${kinds[0]-} == build ]]; then
        by='a process'
        counted build
    else
        by='the session'
        counted nothing
    fi
}

# in_time LINE..: each save among these lines of the record came when one is due. In a session that watches, that is neither
# sooner than five seconds after the last build nor later than `latest` after its answer. Any other session saves once its input
# has ended.
#
# The first goes by the time of the program, which the session writes before it answers. That time and ours are from the same
# clock of the system. A file gets it as of the clock's last tick, at most 10 ms before, and a coarse file system rounds it down
# further. That makes the pause longer here, never shorter. The start of a process is right to 10 ms on Linux. Only the session
# counts by another clock, one that nobody can set. The two drift apart by at most 0.05%, which is 2.5 ms in five seconds, and
# this allows 20 for both. If the answer comes long after the program, then a save can be too soon by as much, and nobody
# notices.
#
# The second goes by when `answer` got it. That may be late too, and then this allows more than it has to, never less.
in_time() {
    local wrong built=0
    [[ ! -e with ]] || built=$(stat -c %.3Z with)
    wrong=$(printf %s "$@" | awk -v built="$built" -v answered="$(< answered)" -v latest=$latest -v mode="$mode" \
        -v ended="${ended:-0}" '
        $2 != "save" { next }
        mode == "--watch" && ($1 - built < 4.98 || $1 - answered > latest) {
            printf " %.3f s after the program and %.3f after the answer", $1 - built, $1 - answered
        }
        mode != "--watch" && (!ended || $1 - ended < -0.02) { printf " before the end of the input" }')
    [[ -z $wrong ]] || fail "it saves$wrong, and that is due after 5 s and at most $latest after the answer, or at the end"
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
    started first
    [[ $(saved) == low ]] || fail "it has already kept '$(saved)'"
    rest=save end
    [[ $(< with.status) == 0 ]] || fail 'it failed at the end'
    all_kept

    title='exactly half of the crates have files'
    rm "$(list_of up)" "$(list_of app)"
    stems > before
    begin "$way" --disk-cache=on
    built
    started first
    from_disk 1
    stems > after
    [[ $(written) == 'app up' ]] || fail "it wrote '$(written)' before the first answer"
    rest=nothing end
    all_kept

    title='an edit while the session was away'
    at[app.private]=7
    stems > before
    begin "$way" --disk-cache=on
    built
    started first
    from_disk 1
    stems > after
    [[ $(written) == app ]] || fail "it wrote '$(written)' before the first answer"
    taken_over
    at[app.private]=8; rebuilt
    started nothing
    rest=save end
    all_kept

    title='damaged bodies before the first answer'
    flip "$(file_of mid rtb)" 0
    sign "$(list_of mid)"
    begin "$way" --disk-cache=on
    built
    started first
    from_disk 2
    rest=nothing end
    check 1 app low mid up

    title='a mistake in the first text, and the same answer when the session takes over'
    way=--watch at[mistake]=mid
    begin "$way" --disk-cache=on
    built
    started first
    [[ ! -e with ]] || fail 'the mistake left a program'
    taken_over
    stems > before
    at[mistake]= at[mid.private]=6; rebuilt nothing
    one_save is_another
    stems > after
    [[ $(written) == mid ]] || fail "it wrote '$(written)', and not mid"
    cp before before_save
    rest=nothing end TERM
    all_kept
    # By now these bodies count as old ones, which `contents` leaves out. Compare those that the session has written, too.
    cp before_save before
    contents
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
    started first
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
    rest=nothing end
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
# stays at least 20 MiB away from it. On x86-64 the limit is between 129 and 135 MiB, one copy ends at 109 and two at 205.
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
    local way=--incremental signal writer limit= status number claims needs peak
    # `watched_meanwhile` has the same for a session that watches.
    title='an edit while the session compiles everything, which a process answers'
    hold_build
    from_disk 1
    at[app.private]=2; rebuilt
    started build
    title+=', one with a mistake'; at[mistake]=up; rebuilt
    started build
    title+=', and one without it'; at[mistake]= at[low.private]=6; rebuilt
    started build
    title+=', and then one that the session answers'
    release_build on
    taken_over
    at[app.private]=3; rebuilt
    started nothing
    rest=save end
    all_kept

    for signal in '' INT KILL; do
        title="the end during the first build, by ${signal:-the end of input}"
        hold_build
        if [[ -d /proc/self/task ]]; then limit=$(awk '/^VmHWM/ { print $2 * 1400 }' /proc/$server/status); fi
        cp with first
        rest=nothing end "$signal"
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

    # The limit is far more than the session will ever hold. But its first process says that it has held as much as that, and so
    # would the next one. So for as long as the session compiles everything there is no room for both, and it has to wait.
    title='an edit while the session has no room for another process'
    rm -f told
    claims="if [[ \$kind == first ]]; then
        $(printf %q "$rattle") \"\$@\" | tee \"\$place/told\" | tr '\\0\\n' '\\n\\0' |
            sed 's/^held .*/held $((1 << 40))/' | tr '\\0\\n' '\\n\\0'
        exit \${PIPESTATUS[0]}
    fi
    exec $(printf %q "$rattle") \"\$@\""
    instead=$claims hold_build --session-memory=$((1 << 40))
    at[app.private]=4; edit
    echo >&"$input"
    [[ $(answer 1) == none ]] || fail 'it answered while there was not enough room'
    started nothing
    if [[ -n ${limit-} ]]; then
        # What it has really held has to count, too. Together with the session, that would be past the real limit.
        needs=$(tr '\0' '\n' < told | sed -n 's/^held //p') peak=$(awk '/^VmHWM/ { print $2 * 1024 }' /proc/$server/status)
        echo "the first process has held $needs bytes, and the session $peak so far, where the limit is $limit"
        [[ $((needs + peak)) -gt $limit ]] || fail "the first process says that it has held only $needs bytes"
    fi
    release_build on
    built
    started nothing
    ! has_said 'has reached its limit' || fail 'it gives up, and holds less than its limit'
    rest=save end
    [[ $(< with.status) == 0 ]] || fail 'it failed at the end'
    all_kept

    [[ -d /proc/self/task ]] || return 0
    # Only the session's second read gets the large comment. With no line to read, it must give
    # the memory back and keep the first answer in place before we ask for the next one.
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
    started nothing
    mv small.rt low.rt
    at[app.private]=5; rebuilt
    started build
    says_once 'this session has reached its limit'
    rest=nothing end
    [[ $(< with.status) == 0 ]] || fail 'it failed after giving up the warm build'
}

# Until a session has compiled everything, a process answers each edit, also if the session watches or the edit has a mistake.
# Nothing can hold the build of one that watches, since it reads no pipe. So its build is long, and the edit comes right after
# the first answer. Should the build be over by then all the same, the session answers by itself, which is right too. Then
# there is another turn.
watched_meanwhile() {
    local it turn found by mistake way=--watch threads=1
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
            began first
            says_now > /dev/null
            answers_once 0.01
            # Each edit here changes one file, so the session can't see only a part of it.
            if [[ -n $mistake ]]; then at[mistake]=$mistake; else at[app.private]=$((${at[app.private]} % 5 + 2)); fi
            edit
            found=$(answer)
            by_either
            as_new "$found"
            answers_once
            if [[ $by == 'a process' ]]; then
                title+=', and then one that the session answers'
                taken_over
                if [[ -n $mistake ]]; then at[mistake]=; else at[app.private]=$((${at[app.private]} % 5 + 2)); fi
                rebuilt nothing
            fi
            at[mistake]=
            end TERM
            [[ $by == 'the session' ]] || break
        done
        [[ $by == 'a process' ]] || fail 'the session was always done before it saw the edit'
    done
    at[low.more]=
}

# Cross the threshold on a small edit with a large comment. The reading may come before the
# answer or just after it. In either case the session must let go before we send another request.
idle_limit() {
    [[ -d /proc/self/task ]] || return 0
    local way number before found expected by
    measure_small_build
    for way in --incremental --watch; do
        title="the ordinary wait after a build with $way, above the memory limit"
        begin "$way" --disk-cache=off --session-memory="$number"
        built
        started nothing
        before=$(does with)
        below_limit || fail 'the small build reached the limit before the edit'
        if [[ $way == --watch ]]; then chmod 644 "$again"; fi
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
            chmod 755 "$again"
        fi
        until_it has_said 'this session has reached its limit'
        [[ $(answer 0.3) == none ]] || fail 'it answered without a request'
        idle_memory || fail 'the session did not cross the limit and release its memory while idle'
        # So far one may have been for the large edit.
        look
        starts=$((starts + ${#kinds[@]}))
        answers_once 0.01
        put low.txt 9
        asked
        started build
        [[ $(does with) != "$before" ]] || fail 'it missed an edit of an included file'
        says_once 'this session has reached its limit'
        if [[ $way == --watch ]]; then rest=nothing end TERM; else rest=nothing end; fi
    done

    # A late reading must not cancel the save that was due after an answer.
    for way in --incremental --watch; do
        title="a save due after an idle memory release with $way"
        rm -rf kept/.cache
        begin "$way" --disk-cache=on --session-memory="$number"
        built first
        expected='app low mid up'
        if [[ $way == --watch ]]; then
            # The save of the first build comes before the edit. So what is written from then on is from the one in question.
            one_save has_saved 4
            expected=app
        fi
        stems > before
        cp app.rt longer
        { echo; large_comment; } >> longer
        answers_once 0.01
        mv longer app.rt
        if [[ $way == --incremental ]]; then echo >&"$input"; fi
        found=$(answer)
        # If the session was past its limit before it could answer, a process has made this build, and saved for itself. Then
        # nothing more is due. Otherwise the one save comes later: after five seconds in a session that watches, or else at
        # the end of its input.
        by_either
        as_new "$found"
        answers_once
        until_it has_said 'this session has reached its limit'
        if [[ $by == 'a process' ]]; then found=nothing; else found=save; fi
        echo "$title: $by has answered, and what is due then: $found"
        if [[ $way == --watch ]]; then
            [[ $found == nothing ]] || one_save is_another
            rest=nothing end TERM
        else
            started nothing
            rest=$found end
            [[ $(< with.status) == 0 ]] || fail 'the session failed at the end of its input'
        fi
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
    started nothing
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
    rest=any end TERM
    rm later.txt

    # Only resolving the macro tells the loader that it has to try top/d.rs.
    title='a missing module named by an expansion when the session lets go'
    at[low.more]='#[macro_export] macro_rules! first { ($name:ident) => { mod $name; }; }'
    at[app.more]='mod top;'
    mkdir top
    put top.rs 'pub fn get() -> u8 { 1 }'
    begin --watch --disk-cache=off --session-memory="$number"
    built
    started nothing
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
    rest=any end TERM
    rm top/d.rs top.rs
    rmdir top
    at[app.more]= at[low.more]=
}

# A file appears after the cached helper has started but before the session can publish its program.
# The in-memory handover must leave it where it is, without giving a second answer.
newer_at_handover() {
    local by way=--watch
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
    started first
    says_once "error: can't write with:"
    says_now > /dev/null
    [[ $(answer 2) == none ]] || fail 'another answer without an edit'
    [[ $(< with) == newer ]] || fail 'the handover removed or changed the newer file'
    rm with
    ln -s no_such_program with
    at[app.private]=$(("${at[app.private]}" % 5 + 2))
    rebuilt
    by_either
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
    started first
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
    started first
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
    began first
    end TERM
}

# What a session keeps while nobody edits.
pauses() {
    local found mark early
    title='a session that watches'
    rm -rf kept/.cache
    begin --watch --disk-cache=on
    found=$(answer)
    began first
    [[ -z $(lists kept) ]] || fail 'it writes files before anybody has paused'
    cp with first
    mark=$(stat -c '%i %Z' with)
    as_new "$found"
    answers_once
    one_save has_saved 4
    early=$(lists kept | xargs stat -c %.3Z | too_soon)
    [[ -z $early ]] || fail "it writes files $early seconds after a build"
    [[ $(stat -c '%i %Z' with) == "$mark" ]] && cmp with first || fail 'the save has changed the program'
    title='an edit in a session'
    stems > before
    at[mid.private]=6; rebuilt
    one_save is_another
    stems > after
    [[ $(written) == mid ]] || fail "it wrote '$(written)', and not mid"
    title='nothing is edited any more'
    sleep 7
    started nothing
    title='a session that was interrupted'; rest=nothing end INT
    all_kept

    title='a session with a mistake'
    begin --watch --disk-cache=on
    built
    started first
    taken_over
    at[mistake]=up; rebuilt
    sleep 7
    started nothing
    title='the mistake is gone'
    at[mistake]= at[up.private]=4; rebuilt
    one_save
    rest=nothing end KILL
    all_kept

    title='a session that lines tell when to build'
    local way=--incremental
    begin --incremental --disk-cache=on
    built
    started first
    taken_over
    at[low.private]=3; rebuilt
    started nothing
    # A file that was young when the session read it is read again in any case, and after this line none is any more.
    title='an edit of an old file, in a session that lines tell when to build'
    answers_once 4
    echo >&"$input"
    built
    at[low.private]=6; rebuilt
    started nothing
    rest=save end
    [[ $(< with.status) == 0 && $(does with) == "$(does without)" ]] || fail 'its end has changed the program'
    all_kept
    title='one whose last build failed'
    begin --incremental --disk-cache=on
    built
    started first
    taken_over
    at[mistake]=low; rebuilt
    started nothing
    rest=nothing end
    [[ $(< with.status) == 1 ]] || fail "it ends with $(< with.status)"
    # With one thread, `side` comes after the mistake.
    title='a mistake that nobody has told the session of'
    rm -rf kept/.cache
    threads=1 at[mistake]= at[order]='low mid up side app'
    begin --incremental --disk-cache=on
    built
    started first
    at[mistake]=mid; edit
    rest=save end
    [[ $(< with.status) == 0 && $(saved) == 'low side' ]] || fail "it ends with $(< with.status), and has kept '$(saved)'"
    threads=4 at[mistake]= at[order]='low mid up app'

    title='a session that nobody told to keep anything'
    way=--watch
    rm -rf kept/.cache
    begin --watch
    built
    at[low.private]=4; rebuilt
    sleep 7
    started nothing
    rest=nothing end TERM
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
    built first
    one_save has_saved 5
    sleep 6
    started nothing
    [[ $(saved) == 'low mid up side app' ]] || fail "it has kept '$(saved)'"
    title='the function is gone'
    stems > before
    at[mid.more]=; rebuilt
    one_save has_saved 5
    stems > after
    [[ $(written) == 'app mid up' ]] || fail "it wrote '$(written)' after removing an exported function"
    rest=nothing end TERM
    all_kept
    size=$(du -sb $crates | cut -f 1)
    title='a function that only the backend refuses, with one thread'
    rm -rf kept/.cache
    threads=1 at[mid.more]=$large
    begin --watch --disk-cache=on
    built first
    one_save has_saved 5
    [[ $(saved) == 'low mid up side app' ]] || fail "it has kept '$(saved)'"
    rest=nothing end TERM
    all_kept
    threads=4 at[mid.more]=

    title='a cache that is too small'
    rm -rf $crates/*
    mkdir $big
    echo x > $big/list
    truncate -s $(((5 << 30) - size / 2)) $big/0000000000000000.rts
    touch -d tomorrow $big/list
    begin --watch --disk-cache=on
    built first
    one_save has_said 'this session keeps no more of it there'
    [[ $(lists kept | wc -l) -lt 6 ]] || fail 'the cache has room for all of it'
    at[low.private]=5; rebuilt
    sleep 7
    started nothing
    says_once "note: the disk cache can't hold all of this program, so this session keeps no more of it there"
    rest=nothing end TERM
    at[order]='low mid up app'
    rm -rf kept/.cache
}

# A damaged file that no mark shows. One save finds it, and no later one.
damaged() {
    title='a damaged file below an edit'
    check 1 app low mid up
    begin --watch --disk-cache=on
    built
    started first
    taken_over
    sleep 7
    started nothing
    flip "$(file_of low rti)" $(($(stat -c %s "$(file_of low rti)") / 2))
    sign "$(list_of low)"
    at[mid.private]=7; rebuilt
    one_save
    [[ -z $(list_of low) ]] || fail 'the damaged file still has a list'
    at[mid.private]=8; rebuilt
    one_save has_saved 4
    rest=nothing end TERM
    all_kept
}

# A program whose save takes some seconds with one thread, and an edit in the middle of it. It replaces the sources, so it
# comes last.
long_program() {
    local crate it plain during helper before=0 threads=1 edits=11 killed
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
    next_edit() {
        edits=$((edits + 1))
        during=$(timed $edits) || fail "edit $edits fails, or there was another answer before it"
    }
    # Has the save that is due stand still in the middle of its work. What it has written by then has to stay from then on. If
    # it has got past that, there is one more try, with an empty cache.
    hold_in_the_middle() {
        answers_once
        if ! hold_save; then
            echo "the save was done before this shell could stop it, so there is another one"
            from_nothing
            hold_save || { fail 'the save was done twice before this shell could stop it'; exit 1; }
        fi
        stems | tee now >> to_stay
        before=$(wc -l < now)
    }
    from_nothing() {
        rm -rf $crates/*
        : > to_stay
        next_edit
        answers_once
    }
    all_stay() {
        stems > after
        [[ -z $(comm -23 <(sort -u to_stay) after) ]] || fail 'a later save made a crate again that was written'
    }

    title='an edit during a save'
    rm -rf kept/.cache
    : > held_back
    : > to_stay
    begin --watch --disk-cache=on
    [[ $(answer) == ok ]] || fail 'it fails'
    began first
    plain=$(timed 11) || fail 'edit 11 fails, or there was another answer before it'
    for it in 1 2; do
        hold_in_the_middle
        # The save stands still in the middle of its work. If the session waited for it, there would be no answer.
        next_edit
        answers_once 0.5
        echo "an edit takes $plain ms, and during a save, which had written $before of 31 crates by then, $during ms"
        is_idle || fail 'the save goes on after the edit'
        [[ $(stems) == "$(< now)" ]] || fail 'the save has written something after the edit'
        [[ $during -lt $((plain + 700)) ]] || fail 'the edit waited for the save'
        started nothing
    done
    title='the end of all these saves'
    rm held_back
    one_save has_saved 31
    all_stay
    title='a save that is killed'
    : > held_back
    from_nothing
    hold_in_the_middle
    echo "the save that is killed had written $before of 31 crates"
    kill -9 $helper
    killed="note: what keeps this session's crates on the disk ended early, signal: 9 (SIGKILL)"
    until_it has_said "$killed"
    # It doesn't try again before the next edit.
    sleep 7
    started nothing
    says_once "$killed"
    title='the save after one that was killed'
    rm held_back
    next_edit
    one_save has_saved 31
    all_stay
    title='a session that is killed during a save'
    : > held_back
    from_nothing
    hold_in_the_middle
    stop KILL
    kill -CONT $helper
    sleep 1
    ! kill -0 $helper 2> /dev/null || fail 'the save goes on without its session'
    # It may be done with one more, and by itself it would be done with all of them.
    during=$(lists kept | wc -l)
    echo "the save whose session is killed had written $before of 31 crates by then, and $during at its end"
    [[ $during -le $((before + 1)) ]] || fail "the save went on without its session, from $before crates to $during"
    rest=nothing settle
    rm held_back
    end_held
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
    started build
    says_once 'note: this session has reached its limit of 0 MiB'

    title+=': an edit'; at[low.private]=$((${at[low.private]} % 7 + 2)); rebuilt
    title+=', an included file'; at[low.text]=$((${at[low.text]} % 9 + 1)); rebuilt
    title+=', a module that is missing'; at[low.more]='mod fresh; pub fn from_it() -> u8 { fresh::it() }'; rebuilt
    title+=', one with a mistake'; answers_once 0.01; put fresh.rt 'pub fn it() -> u8 { "" }'; asked
    title+=', and without it'; answers_once 0.01; put fresh.rt 'pub fn it() -> u8 { 1 }'; asked
    title+=', both files of a module'; answers_once 0.01; mkdir fresh; put fresh/mod.rs 'pub fn it() -> u8 { 2 }'; asked
    title+=', one of them again'; answers_once 0.01; rm -r fresh; asked
    title+=', a module that is gone'; answers_once 0.01; rm fresh.rt; asked
    title+=', and there again'; answers_once 0.01; put fresh.rt 'pub fn it() -> u8 { 3 }'; asked
    title+=', and not needed any more'; at[low.more]=; rebuilt
    # For the compiler, a folder is as good as no file, so nothing has changed.
    title+=', a folder where a file was looked for'
    mkdir part.rs
    found=$(answer 1.5)
    [[ $found == none ]] || fail "it answers '$found', though nothing has changed for it"
    rmdir part.rs
    number=10
    if [[ $(id -u) != 0 ]]; then
        title+=', a file that nobody may read'; answers_once 0.01; chmod 000 part.rt; asked
        title+=', and one that can be read again'; answers_once 0.01; chmod 644 part.rt; asked
        number=$((number + 2))
    fi
    started $(times $number build)
    [[ $cache != damaged ]] || seconds=1
    [[ $(runs with) == $((1 + seconds)) ]] || fail "$(($(runs with) - 1)) of its builds ran twice, and not $seconds"
    if [[ ${3-} == --disk-cache=off ]]; then number=0; else number=4; fi
    [[ $(lists kept | wc -l) == $number ]] || fail "$(lists kept | wc -l) crates have files, and not $number"

    # Its files change one after the other, so there may be more builds than one.
    title+=', another library'
    outer 2
    [[ $way == --watch ]] || echo >&"$input"
    reached
    rest=any end TERM
    rm -f fresh.rt
    given=(core=core.rti) at[app.names]=$names
}

# Waits through the builds that see only a part of a change, until the program does what a new one does. At least one has to
# answer.
reached() {
    local tries=1 found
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
    rest=any end TERM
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
    started nothing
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
        built build
        [[ $(grep -c 'low::deep' with.said) -gt 0 ]] || fail 'there is no note to look for'
        at[low.private]=7; rebuilt build
        rest=nothing end TERM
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
    built build
    rest=nothing end TERM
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
    built first
    one_save has_saved 4
    at[low.private]=9; rebuilt nothing
    ! grep -q 'has reached its limit' with.said || fail 'what the save needs counts as its own'
    end TERM
}

# A cache that is of no use. The session says why, and only once.
of_no_use() {
    local long
    export XDG_CACHE_HOME=/dev/null/none
    title='a session within its limit whose cache has no place'
    begin --watch --disk-cache=on
    built first
    one_save has_said 'this session uses no disk cache, since it can'
    at[low.private]=6; rebuilt
    one_save
    says_once 'note: this session uses no disk cache, since it can'
    end TERM
    title='one past its limit'
    begin --watch --session-memory=1
    built
    at[low.private]=5; rebuilt
    started build build
    says_once 'note: this session uses no disk cache, since it can'
    end TERM
    unset XDG_CACHE_HOME

    # A save on the end of input has to finish even when its one error is longer than a pipe.
    title='a long path in the last save'
    long=$(printf '/%098304d' 0)
    XDG_CACHE_HOME=$long begin --incremental --disk-cache=on
    built
    rest='first save' end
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
    local turn=0 when signal it writer
    for when in read read 0.0{1..9}; do
        turn=$((turn + 1))
        signal=KILL
        ((turn % 2)) || signal=INT
        title="a session that ends by $signal during a build, turn $turn"
        rm -rf kept/.cache
        begin --watch --session-memory=1
        built
        at[low.generic]=$((turn % 3 + 2))
        if [[ $when == read ]]; then
            # However long it takes to start, this process is in the middle of its work, since it can't read all of its sources.
            rm -f reading go
            mkfifo pipe
            (
                exec 3> pipe
                : > reading
                while [[ ! -e go ]]; do sleep 0.01; done
                exec cat whole.rt >&3
            ) &
            writer=$!
            mkdir -p next/part
            (cd next; sources)
            mv next/low.rt whole.rt
            mv pipe low.rt
            until_it test -e reading
            it=$(children)
            [[ -n $it ]] || fail 'no process reads the edit'
        else
            edit
            sleep $when
            it=$(children)
        fi
        stop $signal
        echo newer > newer
        mv newer with
        : > go
        sleep 0.7
        [[ $(< with) == newer ]] || fail 'a process that was left behind has put its program there'
        for it in $it; do ! kill -0 $it 2> /dev/null || fail 'a process goes on without its session'; done
        may_answer=yes rest=any settle
        [[ $when != read ]] || { kill $writer 2> /dev/null; wait $writer; } || true
        rm -f with low.rt
    done
    at[low.generic]=2
}

# The file of the compiler becomes another program while a session runs.
replaced() {
    local first=$rattle found other mistake turn alike problem partial
    next() { at[mid.private]=$((${at[mid.private]} % 5 + 2)); }
    for other in 'exit 0' 'printf "compiler 00-other\0"; sleep 1' 'kill -9 $$'; do
        title="a compiler that was replaced by one that does '$other', past the limit"
        begin --watch --session-memory=1
        built build
        becomes "$other"
        next
        if [[ $other == kill* ]]; then
            edit
            [[ $(answer) == failed ]] || fail 'it says nothing of a process that was killed'
            says_once 'error: the process that built this ended early, signal: 9 (SIGKILL)'
            says_now > /dev/null
            [[ $(answer 1) == none ]] || fail 'it builds again and again'
            started build
            becomes
            next; rebuilt build
            title='a compiler that nobody may start for a while'
            chmod 644 "$again"
            next; edit
            [[ $(answer) == failed ]] || fail 'it says nothing of a process that never began'
            says_once "error: the compiler can't start itself again"
            says_now > /dev/null
            chmod 755 "$again"
            next; rebuilt build
            rest=nothing end TERM
        else
            edit
            [[ $(answer 20) == none ]] || fail 'it goes on with another compiler'
            says_once "error: this session can't go on, since another program is at "
            rest=build end
            [[ $(< with.status) == 1 ]] || fail "it ends with $(< with.status)"
        fi
    done
    title='a compiler that was replaced before a save'
    rm -rf kept/.cache
    begin --watch --disk-cache=on
    found=$(answer)
    began first
    becomes 'exit 0'
    as_new "$found"
    answers_once
    one_save
    until_it has_said 'keeps no more on the disk'
    says_once 'note: this session keeps no more on the disk, since another program is at '
    next; rebuilt
    sleep 7
    started nothing
    says_once 'keeps no more on the disk'
    rest=nothing end TERM

    # This one is done with everything, and then waits for as long as `held` is there.
    begin --watch --session-memory=1
    built build
    becomes "real=$(printf %q "$rattle")
$(cat << 'END'
"$real" "$@" > "$place/told.$$"
status=$?
cat "$place/told.$$"
if [ -e "$place/hold" ]; then
    tr '\0' '\n' < "$place/told.$$" | awk '$1 == "ready" { print $2 }' > "$place/ready"
    mv "$place/hold" "$place/held"
fi
while [ -e "$place/held" ]; do sleep 0.01; done
look=$(tr '\0' '\n' < "$place/told.$$" | grep '^look ' | head -n 1)
[ ! -e "$place/once" ] || printf 'look 7 1 7 %s\0%s\0' "$(echo "$look" | cut -d ' ' -f 5-)" "$look"
rm -f "$place/once" "$place/told.$$"
if [ -e "$place/late" ]; then
    case $(cat "$place/late") in exit) exit 17 ;; signal) kill -9 "$$" ;; esac
fi
exit $status
END
)"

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
        started build
        says_now > /dev/null
        next; rebuilt
        started build
    done

    for mistake in '' mid; do
        title="an edit after a process has read everything${mistake:+ and found a mistake}"
        : > hold
        at[mistake]=$mistake; next; edit
        until_it test -e held
        at[mistake]=; next; edit
        rm held
        built
        started build build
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
        started build build
    done
    [[ $alike == 1 ]] || fail 'each text had a time of its own'
    title='a process that finds two texts in one file, and then the first one again'
    : > once
    next; rebuilt
    started build build
    rest=nothing end TERM

    # Linux can start a file that has no name any more, but only as long as somebody has it open.
    if [[ -d /proc/self/fd ]]; then
        title='a compiler that can not start itself, and so has nothing to watch'
        cp "$first" gone
        exec 9< gone
        rm gone
        rattle=/proc/self/fd/9
        plain=yes begin --watch --session-memory=1
        [[ $(answer) == failed ]] || fail 'it says nothing of a process that never began'
        says_once "error: the compiler can't start itself again"
        rest=nothing end
        [[ $(< with.status) == 1 ]] || fail "it ends with $(< with.status)"
        exec 9<&-
        rattle=$first
    fi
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
        built build
        at[low.private]=$((${#way} % 5 + 2)); rebuilt build
        rest=nothing end TERM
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
