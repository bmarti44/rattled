#!/usr/bin/env python3
"""TRIAL. How soon a session answers that takes its first answers from the cache on the disk, and what that costs.

    first.py BEFORE TRIED WORK LINES ROUNDS

BEFORE is the compiler whose sessions build everything first, TRIED the one whose sessions let a process answer meanwhile, each
with its library. The program is the race's (race.py). Both sessions say `--disk-cache=on`. In TRIED, a step of the session's
own build waits as long as such a process works, unless RATTLE_TRIAL_GOES_ON is set.

The session's own program takes the place of the process's without a word. So a look at the file's inode tells when the
session has compiled everything.
"""

import importlib.util
import os
import select
import shutil
import statistics
import sys
import threading
import time
from pathlib import Path

spec = importlib.util.spec_from_file_location("sessions", Path(__file__).with_name("sessions.py"))
sessions = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sessions)
kept, race, faults, middle = sessions.kept, sessions.race, sessions.faults, sessions.middle
HOME, LINES, WORK, ENOUGH, ON = kept.HOME, kept.LINES, kept.WORK, sessions.ENOUGH, "--disk-cache=on"
TICKS = os.sysconf("SC_CLK_TCK")


class Session(sessions.Session):
    def __init__(self, side, *words):
        self.programs, self.looks, self.path = [], True, side.executable
        self.looker = threading.Thread(target=self.look, daemon=True)
        self.looker.start()
        super().__init__(side, *words)
        self.answered, self.given = time.perf_counter(), self.program()

    def program(self):
        """What tells one program from another one."""
        try:
            now = os.stat(self.path)
            return now.st_ino, now.st_mtime_ns
        except OSError:
            return None

    def look(self):
        """Notes when the file is another one."""
        while self.looks:
            now = self.program()
            if not self.programs or self.programs[-1][1] != now:
                self.programs.append((time.perf_counter(), now))
            time.sleep(0.002)

    def edit(self, copy, place):
        """The same as before, without the short rest."""
        began = copy.edit(place)
        self.answered = self.answer()
        self.given = self.program()
        race.has_to_print(self.side.executable, copy.number)
        return (self.answered - began) * 1000

    def own(self):
        """When a program came that nobody has been told of, if there is one. A process gives its program a name before the
        answer, and the session's own takes that one's place."""
        seen = [it[1] for it in self.programs]
        if self.given not in seen:
            return None
        later = self.programs[len(seen) - seen[::-1].index(self.given):]
        return next(((at - self.began) * 1000 for at, it in later if it), None)

    def done(self):
        limit = time.monotonic() + 300
        while not self.own():
            time.sleep(0.005)
            if time.monotonic() > limit:
                raise race.Problem("the session has no program of its own after 300 s")
        return self.own()

    def says_nothing(self, seconds):
        if select.select([self.process.stdout], [], [], seconds)[0]:
            said = os.read(self.process.stdout.fileno(), 100)
            raise race.Problem(f"the session said {said!r}, and nobody had edited anything\n{race.shown(self.said())}")

    def processor(self):
        """Milliseconds of the session and of all processes that it has waited for."""
        words = Path(f"/proc/{self.process.pid}/stat").read_text().rsplit(")", 1)[1].split()
        return sum(int(it) for it in words[11:15]) * 1000 / TICKS

    def end(self):
        self.looks = False
        self.looker.join()
        return super().end()


def empty():
    shutil.rmtree(HOME, ignore_errors=True)
    HOME.mkdir()


def fill(side):
    empty()
    race.run(side.command(ON), more={"HOME": str(HOME)})


NOTHING, ALL, OLD = "nothing", "everything", "only files of an older text"


def starts(sides, copy, rounds):
    """The first answer without an edit, by what the disk has."""
    took = {}
    for turn in range(rounds):
        for name in list(sides)[:: 1 if turn % 2 else -1]:
            side = sides[name]
            for what in (NOTHING, ALL, OLD):
                if what == NOTHING:
                    empty()
                elif what == ALL:
                    fill(side)
                else:
                    copy.edit("rate")
                session = Session(side, "--watch", ON, ENOUGH)
                race.has_to_print(side.executable, copy.number)
                row = took.setdefault((what, name), {"first": [], "own": [], "processor": [], "most": [], "together": []})
                row["first"].append(session.first)
                row["own"].append(session.done() if what == ALL and name == "tried" else session.first)
                row["processor"].append(session.processor())
                session.says_nothing(0.3)
                row["most"].append(session.memory()[1])
                row["together"].append(max(session.together, session.memory()[1]))
                race.has_to_print(side.executable, copy.number)
                if bool(session.children) != (name == "tried"):
                    faults.append(f"{LINES:,} lines, {what}, {name}: the session started {len(session.children)} processes")
                said = session.end()
                if "disk cache" in said or "limit" in said:
                    faults.append(f"{LINES:,} lines, {what}, {name}: {race.shown(said)}")
    print("\n#### A session's first answer, without an edit: milliseconds and MiB")
    print("| The disk has | | First answer | Its own program | Processor until then | The session's most | Both together |\n|---|---|---|---|---|---|---|")
    for what in (NOTHING, ALL, OLD):
        for name in sides:
            row = took[what, name]
            print(f"| {what} | {name} | {middle(row['first'])} | {middle(row['own'])} | {statistics.median(row['processor']):,.0f} | {max(row['most']):,.0f} | {max(row['together']):,.0f} |", flush=True)


def edits(tried, copy, place, rounds):
    """Edits while the session still compiles everything."""
    rows, pause = {}, min(1.0, LINES / 2_000_000)
    for turn in range(rounds):
        for halts in (True, False) if turn % 2 else (False, True):
            for what, which, most in (("a body", place, 30), ("a number that all see", "rate", 1)):
                fill(tried)
                race.ENVIRONMENT.pop("RATTLE_TRIAL_GOES_ON", None)
                if not halts:
                    race.ENVIRONMENT["RATTLE_TRIAL_GOES_ON"] = "1"
                session = Session(tried, "--watch", ON, ENOUGH)
                row = rows.setdefault((what, halts), {"process": [], "count": [], "session": [], "own": [], "processor": [], "together": []})
                count = own = 0
                while count < most and not own:
                    time.sleep(pause)
                    own = session.own()
                    if own:
                        break
                    started = len(session.children)
                    took = session.edit(copy, which)
                    if len(session.children) > started:
                        row["process"].append(took)
                        count += 1
                    else:
                        row["session"].append(took)
                        own = (session.answered - session.began) * 1000
                row["count"].append(count)
                row["own"].append(own or session.done())
                row["processor"].append(session.processor())
                session.says_nothing(0.3)
                row["together"].append(session.together)
                race.has_to_print(tried.executable, copy.number)
                started = len(session.children)
                session.edit(copy, place)
                if len(session.children) > started:
                    faults.append(f"{LINES:,} lines: the session had everything, and a process answered")
                session.end()
    race.ENVIRONMENT.pop("RATTLE_TRIAL_GOES_ON", None)
    print("\n#### Edits while the session compiles everything for the first time: milliseconds and MiB")
    print("| An edit of | The session meanwhile | A process answers | Such edits in a session | The session answers, just done | Its own program | Processor until then | Both together |\n|---|---|---|---|---|---|---|---|")
    for (what, halts), row in rows.items():
        cells = [middle(row[it]) if row[it] else "none" for it in ("process", "count", "session", "own")]
        print(f"| {what} | {'waits' if halts else 'goes on'} | {' | '.join(cells)} | {statistics.median(row['processor']):,.0f} | {max(row['together']):,.0f} |", flush=True)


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
    print(f"\n######## {LINES:,} lines, {len(program.packages()) + 1} packages with main's", flush=True)
    sides = {"before": kept.side_of(copy, kept.PUBLISHED, "before"), "tried": kept.side_of(copy, kept.TRIED, "tried")}
    rounds = kept.ROUNDS if LINES <= 100_000 else max(3, kept.ROUNDS // 2)
    starts(sides, copy, rounds)
    edits(sides["tried"], copy, program.places[-1]["k"], rounds)
    for it in faults:
        print(f"!! {it}")
    sys.exit(1 if faults else 0)


main()
