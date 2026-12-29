#!/usr/bin/env python3
"""TRIAL. What a session costs that has its crates kept on the disk, and one that is past its limit of memory.

    sessions.py PUBLISHED TRIED WORK LINES ROUNDS

PUBLISHED is the compiler before, TRIED the one whose sessions use the cache, each with its library. The program is the race's
(race.py). Four parts: a session that nobody told anything has to be as fast as before; how long two files that are saved
together take until the program has both edits; what a save takes, beside the session and in time, and whether an edit waits for
it; and a session past its limit. With BESIDE=1 also what a new process over the files takes beside a session's first build,
with that going on and with it halted. Both compilers have to be O3 builds.
"""

import importlib.util
import itertools
import os
import re
import select
import shutil
import signal
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

spec = importlib.util.spec_from_file_location("kept", Path(__file__).with_name("kept.py"))
kept = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kept)
race, HOME, LINES, WORK = kept.race, kept.HOME, kept.LINES, kept.WORK
ENOUGH = "--session-memory=13000000000"
faults, middle = kept.faults, kept.middle


class Session:
    def __init__(self, side, *words):
        self.side, self.watches = side, "--watch" in words
        self.errors = (race.SAID / "session").open("w+")
        self.children, self.together, self.goes_on = {}, 0, True
        self.began = time.perf_counter()
        environment = {**race.ENVIRONMENT, "HOME": str(HOME)}
        self.process = subprocess.Popen([str(it) for it in side.command(*words)], env=environment, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors, bufsize=0)
        self.watcher = threading.Thread(target=self.watch, daemon=True)
        self.watcher.start()
        self.first = (self.answer() - self.began) * 1000

    def watch(self):
        """Notes each process that the session starts: when, until when, and its most memory."""
        task = Path(f"/proc/{self.process.pid}/task")
        while self.goes_on:
            now, alive = time.perf_counter(), 0
            try:
                found = {int(pid) for each in task.iterdir() for pid in (each / "children").read_text().split()}
            except OSError:
                found = set()
            for pid in found:
                held, most = race.holding(pid)
                if held:  # an ended one that nobody has waited for holds nothing
                    it = self.children.setdefault(pid, {"from": now, "to": now, "most": 0})
                    it["to"], it["most"] = now, max(most, it["most"])
                    alive += held
            if alive:
                self.together = max(self.together, alive + race.holding(self.process.pid)[0])
            time.sleep(0.01)

    def answer(self, wanted="ok"):
        if not select.select([self.process.stdout], [], [], 300)[0]:
            raise race.Problem("no answer in 300 s")
        said, now = os.read(self.process.stdout.fileno(), 100).decode(), time.perf_counter()
        if said != f"{wanted}\n":
            raise race.Problem(f"the session said {said!r} and not {wanted}\n{race.shown(self.said())}")
        return now

    def said(self):
        self.errors.seek(0)
        return self.errors.read()

    def edit(self, copy, place):
        """Milliseconds until the answer, whose program has to be right."""
        time.sleep(race.REST)
        began = copy.edit(place)
        if not self.watches:
            self.process.stdin.write(b"\n")
        took = (self.answer() - began) * 1000
        race.has_to_print(self.side.executable, copy.number)
        return took

    def both(self, copy, first, second):
        """Two files that are saved right after each other. Milliseconds until the program has both edits, and how many answers
        came until then."""
        time.sleep(race.REST)
        began = first()
        second()
        for answers in range(1, 10):
            now = self.answer()
            if race.run([self.side.executable]).said.split() == [str(copy.number)]:
                return (now - began) * 1000, answers
        raise race.Problem("none of nine answers has both edits")

    def running(self):
        return [pid for pid in list(self.children) if race.holding(pid)[0]]

    def saved(self, before):
        """Waits for the next save and its end, and gives its seconds, its most memory, and the most of both together."""
        limit = time.monotonic() + 300
        while len(self.children) == before or self.running():
            time.sleep(0.02)
            if time.monotonic() > limit:
                raise race.Problem("no save came to its end in 300 s")
        its = list(self.children.values())[-1]
        return its["to"] - its["from"], its["most"], self.together

    def memory(self):
        return race.holding(self.process.pid)

    def end(self):
        self.goes_on = False
        self.watcher.join()
        self.process.terminate()
        self.process.wait()
        said = self.said()
        self.errors.close()
        return said


def without_a_word(sides, copy, place, turns):
    """A session within its limit, that nobody told to keep anything, against the one before."""
    for option in ("--watch", "--incremental"):
        first, body, all_ = ({name: [] for name in sides} for _ in range(3))
        most = {}
        for turn in range(2):
            for name in list(sides)[:: 1 if turn else -1]:
                session = Session(sides[name], option, *([ENOUGH] if name == "tried" else []))
                first[name].append(session.first)
                session.edit(copy, place)
                body[name] += [session.edit(copy, place) for _ in range(turns)]
                all_[name] += [session.edit(copy, "rate") for _ in range(3)]
                most[name] = session.memory()[1]
                if session.children:
                    faults.append(f"{LINES:,} lines, {option}: {name} started a process")
                session.end()
        print(f"\n#### {option}, nobody told it anything: milliseconds, before and tried")
        for what, took in (("its first build", first), ("an edit of a body", body), ("an edit that all see", all_)):
            print(f"| {what} | " + " | ".join(middle(it) if min(it) > 100 else f"{statistics.median(it):.1f} ({min(it):.1f} to {max(it):.1f}, {len(it)})" for it in took.values()) + " |")
            kept.has_to_stay(f"{option}, {what}", *took.values())
        print("| most memory, MiB | " + " | ".join(f"{it:,.0f}" for it in most.values()) + " |", flush=True)


def more(copy):
    """The first package gets another number that all packages see, in another file than the first one."""
    path, copy.fresh = copy.name("p0", "lib"), copy.fresh + 1
    text = path.read_text()
    old = re.match(r"pub const MORE: u64 = (\d+);\n", text)
    text = text[old.end():] if old else text.replace("let mut sum: u64 = 0;", "let mut sum: u64 = MORE;")
    copy.number += copy.fresh - (int(old[1]) if old else 0)
    return race.exchange(path, f"pub const MORE: u64 = {copy.fresh};\n{text}")


def together(sides, copy, turns):
    # A session looks more often at the eight files that were edited last. So each of these was edited longer ago than that.
    places = itertools.cycle([it["k"] for it in copy.program.places][1:])
    body, rate = lambda: copy.edit(next(places)), lambda: copy.edit("rate")
    kinds = {
        "two bodies": (body, body, turns),
        "a number that all see, and a body": (rate, body, 4),
        "a body, and a number that all see": (body, rate, 4),
        "two numbers that all see": (rate, lambda: more(copy), 4),
        "the same with the other one first": (lambda: more(copy), rate, 4),
    }
    took = {}
    for turn in range(2):
        for name in list(sides)[:: 1 if turn else -1]:
            session = Session(sides[name], "--watch", *([ENOUGH] if name == "tried" else []))
            for _ in range(len(copy.program.places)):
                session.edit(copy, next(places))
            took.setdefault((name, "one body"), []).extend((session.edit(copy, next(places)), 1) for _ in range(turns))
            took.setdefault((name, "one number that all see"), []).extend((session.edit(copy, "rate"), 1) for _ in range(4))
            for what, (first, second, times) in kinds.items():
                took.setdefault((name, what), []).extend(session.both(copy, first, second) for _ in range(times))
            session.end()
    print("\n#### Two files that are saved together: milliseconds until the program has both edits, and answers until then")
    print("| | " + " | ".join(f"{name} | answers" for name in sides) + " |\n|---|" + "---|---|" * len(sides))
    for what in ("one body", "one number that all see", *kinds):
        cells = []
        for name in sides:
            values = [it[0] for it in took[name, what]]
            answers = [it[1] for it in took[name, what]]
            cells.append(f"{statistics.median(values):,.1f} ({min(values):,.1f} to {max(values):,.1f}, {len(values)}) | {min(answers)} to {max(answers)}")
        print(f"| {what} | " + " | ".join(cells) + " |", flush=True)


def saves(tried, copy, place, turns, packages):
    shutil.rmtree(HOME, ignore_errors=True)
    HOME.mkdir()
    new = race.run(tried.command("--disk-cache=on"), more={"HOME": str(HOME)})
    print(f"\n#### Saves\na new process with `on`, the first time: {new.seconds * 1000:,.0f} ms, {new.mib:,.0f} MiB", flush=True)
    shutil.rmtree(HOME)
    HOME.mkdir()
    session = Session(tried, "--watch", "--disk-cache=on", ENOUGH)
    print(f"its first build: {session.first:,.0f} ms")
    seconds, most, together = session.saved(0)
    print(f"the first save: {seconds:.2f} s, {most:,.0f} MiB at most, and {together:,.0f} together with the session, which holds {session.memory()[0]:,.0f}", flush=True)
    if len(kept.lists()) != packages:
        faults.append(f"{LINES:,} lines: {len(kept.lists())} packages have files after a save, and not {packages}")
    before = kept.lists()
    again = race.run(tried.command("--disk-cache=on"), more={"HOME": str(HOME)})
    if kept.lists() != before:
        faults.append(f"{LINES:,} lines: a new process after a save wrote something")
    print(f"a new process after it, which writes nothing: {again.seconds * 1000:,.0f} ms, {again.mib:,.0f} MiB")

    count = len(session.children)
    session.edit(copy, place)
    seconds, most, _ = session.saved(count)
    print(f"a save after an edit that no other package sees: {seconds:.2f} s, {most:,.0f} MiB at most", flush=True)

    plain = [session.edit(copy, place) for _ in range(turns)]
    during, written = [], []
    for _ in range(turns):
        # All packages have to be made after this, so the save takes long.
        session.edit(copy, "rate")
        before, count = kept.lists(), len(session.children)
        while len(session.children) == count or sum(1 for path, stem in kept.lists().items() if before.get(path) != stem) < 2:
            time.sleep(0.01)
        during.append(session.edit(copy, place))
        written.append(sum(1 for path, stem in kept.lists().items() if before.get(path) != stem))
    print(f"an edit of a body: {statistics.median(plain):.1f} ms ({min(plain):.1f} to {max(plain):.1f}, {len(plain)})")
    print(f"the same during a save: {statistics.median(during):.1f} ms ({min(during):.1f} to {max(during):.1f}, {len(during)}), which had written {min(written)} to {max(written)} of {packages} packages", flush=True)
    if statistics.median(during) > statistics.median(plain) + 100:
        faults.append(f"{LINES:,} lines: an edit waits for a save")
    count = len(session.children)
    seconds, most, together = session.saved(count)
    print(f"the save that comes to its end after those: {seconds:.2f} s, {most:,.0f} MiB at most, {together:,.0f} together", flush=True)
    said = session.end()
    if "note: this session" in said or "what keeps" in said:
        faults.append(f"{LINES:,} lines: a session that saves said {race.shown(said)}")


def past(tried, copy, place, turns, limit, *words):
    name = " ".join([limit or "the limit that it has by itself", *words])
    session = Session(tried, "--watch", *([limit] if limit else []), *words)
    left = "has reached its limit" in session.said()
    session.edit(copy, place)
    body = [session.edit(copy, place) for _ in range(turns)]
    all_ = [session.edit(copy, "rate") for _ in range(2)]
    each = [it["most"] for it in session.children.values()] or [0]
    now, most = session.memory()
    print(f"| {name} | {'left' if left else 'stays'} | {session.first:,.0f} | {middle(body)} | {middle(all_)} | {now:,.1f} | {most:,.0f} | {each[0]:,.0f} | {statistics.median(each[1:] or each):,.0f} |", flush=True)
    session.end()


def beside(tried, copy, place, turns):
    """What an edit would take from the files while the session still makes its first build."""
    home = {"HOME": str(HOME)}
    shutil.rmtree(HOME, ignore_errors=True)
    HOME.mkdir()
    race.run(tried.command("--disk-cache=on"), more=home)

    def new():
        copy.edit(place)
        ended = race.run(tried.command("--disk-cache=on"), more=home)
        race.has_to_print(tried.executable, copy.number)
        return ended

    def is_ready(process, seconds=0):
        return bool(select.select([process.stdout], [], [], seconds)[0])

    other = kept.side_of(copy, kept.TRIED, "beside")
    alone = [new() for _ in range(turns)]
    rest = 3 * statistics.median(it.seconds for it in alone)
    print("\n#### A new process over the files beside a session's first build: milliseconds and MiB\n| | An edit of a body | Its processor time | Its memory | The session's first build | Its memory |\n|---|---|---|---|---|---|")

    def row(name, taken, first, held):
        taken = taken or [race.Ended(0, "", "", 0, 0, 0)]
        print(f"| {name} | {middle([it.seconds * 1000 for it in taken])} | {statistics.median(it.processor for it in taken) * 1000:,.0f} | {max(it.mib for it in taken):,.0f} | {first:,.0f} | {held:,.0f} |", flush=True)

    for name, halts, edits in (("no session", False, False), ("no edit", False, False), ("both at once", False, True), ("the session is halted meanwhile", True, True)) * 2:
        if name == "no session":
            row(name, [new() for _ in range(turns)], 0, 0)
            continue
        taken, began = [], time.perf_counter()
        process = subprocess.Popen([str(it) for it in other.command("--watch")], env={**race.ENVIRONMENT, **home}, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        while edits and not is_ready(process, rest):
            if halts:
                process.send_signal(signal.SIGSTOP)
            ended = new()
            if halts:
                process.send_signal(signal.SIGCONT)
            if is_ready(process):
                break  # some of it ran alone
            taken.append(ended)
        is_ready(process, 300)
        first, held = (time.perf_counter() - began) * 1000, race.holding(process.pid)[1]
        process.kill()
        process.wait()
        row(name, taken, first, held)


def main():
    print(Path("/proc/cpuinfo").read_text().split("model name", 1)[1].split("\n", 1)[0].lstrip("\t: "), os.cpu_count(), "processors")
    if kept.kind_of(kept.PUBLISHED) != kept.kind_of(kept.TRIED):
        sys.exit("!! one compiler is an O3 build and the other one isn't, so their times say nothing")
    shutil.rmtree(WORK, ignore_errors=True)
    HOME.mkdir(parents=True)
    race.SAID.mkdir(parents=True, exist_ok=True)
    race.PLACES = min(20, LINES // race.PER_FILE)
    program = race.Program(LINES)
    copy = race.Copy(program, WORK / "rattled", False)
    packages = len(program.packages()) + 1
    print(f"\n######## {LINES:,} lines, {packages} packages with main's", flush=True)
    before, tried = kept.side_of(copy, kept.PUBLISHED, "before"), kept.side_of(copy, kept.TRIED, "tried")
    place = program.places[-1]["k"]
    turns = kept.ROUNDS if LINES <= 1_000_000 else max(4, kept.ROUNDS // 2)
    without_a_word({"before": before, "tried": tried}, copy, place, turns)
    together({"before": before, "tried": tried}, copy, turns)
    saves(tried, copy, place, turns, packages)
    print("\n#### Past the limit: milliseconds and MiB\n| Limit | | First answer | An edit of a body | An edit that all see | The session then | Its most | The first process | Each later one |\n|---|---|---|---|---|---|---|---|---|")
    past(tried, copy, place, turns, "--session-memory=1", "--disk-cache=on")
    past(tried, copy, place, turns, "--session-memory=1000000000")
    past(tried, copy, place, turns, None)
    past(tried, copy, place, 2, "--session-memory=1", "--disk-cache=off")
    if os.environ.get("BESIDE") == "1":
        beside(tried, copy, place, turns)
    for it in faults:
        print(f"!! {it}")
    sys.exit(1 if faults else 0)


if __name__ == "__main__":
    main()
