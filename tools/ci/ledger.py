# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Where a machine's processor time went while one command ran, for Linux. costs.py ranks what it writes.

measure.py keeps one for each command that it runs, as costs-NAME.json.gz. Every 2 seconds it looks at all processes.

What a process used since the last look goes to the Bazel step, the test or the program that it belongs to. Once a process has
ended and its parent has asked for its status, the kernel adds its time to the parent's. So what it used after the last look
isn't lost: it is what the parent got beyond what we had seen. If several of a parent's ended between two looks, they share that
in the ratio of what each had just used, and each gets at most a second more than that. The rest is of those that no look saw,
under names with "too short". That can err both ways: some of theirs can have gone to those that ended beside them, and one that
had only just begun at the last look gets too little, so that the rest of its time counts as theirs.

A process counts twice if its own parent ended before it, but since the same look. Its whole time then goes to a parent further
up, where nobody knows whose it is. If that happens often, costs.py's line `unexplained` is negative.

- `busy` is what the kernel says that all processors did, in seconds, and `looks` has it for each look, with the time since
  `began`. The parts below add up to it, except for what the kernel gives to no process. costs.py shows that rest too.
- `steps` has the steps that Bazel started, by the file that each made: how many, the seconds, and Bazel's name for the kind.
  `tests` has the same for its tests, with what ran inside each. All that a test's own Bazel starts counts for that test.
- `programs` has what the command ran without Bazel.
- `others` has Bazel itself, GitHub's agent, the kernel's threads, other users' jobs, the system's services and measure.py.
- `intervals` connects samples to their step by process number and lifetime in seconds since boot. A short process
  that no look saw stays unnamed. A new start time always ends the previous use of that number.

From a process's environment it takes only TEST_TARGET and TEST_TMPDIR, which Bazel sets, to know a test's processes. It only
reads. Whatever fails in here ends the ledger at worst, says so, and changes nothing for the command.
"""

import gzip
import json
import os
import re
import threading
import time
from collections import Counter
from pathlib import Path

EVERY = 2  # seconds between two looks
FAULTS = 20  # so many failed looks in a row end the ledger
INSIDE = 1000  # of a test, it names this many things that ran, and adds up the rest
# Names go into a public file. So of a command's words only plain paths count, and not a script, an address or a setting.
PLAIN = re.compile(r"[\w.+/][\w.+/-]*")
OUTPUT = re.compile(r"bazel-out/[^/]+/bin/([\w.+/-]+)")
SCRATCH = re.compile(r"(?:^|[/=])_tmp/([0-9a-f]{32})(?=/|$)")  # the folder that Bazel gives a test, by its hash
SCRIPT = re.compile(r"(?:ba|da|z)?sh|python[\d.]*|perl|env|timeout|nice|sudo")  # these run another program, or a script
WRAPPERS = ("process-wrapper", "linux-sandbox", "process_wrapper")


def words_of(folder):
    try:
        return [word for word in (folder / "cmdline").read_bytes().decode(errors="replace").split("\0") if word]
    except OSError:  # it has ended
        return []


def test_of(folder):
    """The label and the scratch folder's hash that Bazel gave this process, if it belongs to a test."""
    try:
        variables = dict(it.partition(b"=")[::2] for it in (folder / "environ").read_bytes().split(b"\0"))
    except OSError:  # it has ended, or is another user's
        return "", ""
    scratch = SCRATCH.search(variables.get(b"TEST_TMPDIR", b"").decode(errors="replace"))
    return variables.get(b"TEST_TARGET", b"").decode(errors="replace"), scratch[1] if scratch else ""


def made_by(words):
    """The file that a step of the compiler makes, without the folders that depend on the machine and on Bazel's settings.

    A test's programs are all called alike. The folder that holds each one's outputs says which it is.
    """
    if "--output" not in words[:-1]:
        return ""
    output = words[words.index("--output") + 1]
    if match := OUTPUT.search(output):
        return match[1]
    if not PLAIN.fullmatch(output):
        return ""
    folder, _, name = output.rpartition("/")
    case = re.search(r"([^/]+)/out$", folder)
    return f"{case[1]}: {name}" if case else name


def called(words, comm):
    """What to call a process, Bazel's name for such a step, and how well that describes the step: the highest wins."""
    program = os.path.basename(words[0].partition(" ")[0]) if words else comm  # some write more into their own name
    if SCRIPT.fullmatch(program):
        program = os.path.basename(next((it for it in words[1:] if "/" in it and PLAIN.fullmatch(it)), "")) or program
    program = re.sub(r"[^\w.+:()/ -]", "?", re.sub(r"-[0-9a-f]{16}$", "", program))[:80]
    if program == "rattle" and len(words) > 1 and re.fullmatch(r"[a-z-]+", words[1]):
        return made_by(words) or f"rattle {words[1]}", "Rattle" + words[1].title().replace("-", ""), 4
    if program in ("rustc", "clippy-driver", "rustdoc"):
        crate = re.search(r"\0--crate-name[=\0]([\w-]+)", "\0".join(words))
        return f"{program} {crate[1] if crate else ''}{' --test' if '--test' in words else ''}".strip(), "Rustc", 3
    if made := made_by(words):  # a script around the compiler, which can take the outputs of an earlier run instead
        return made, "", 2
    if file := next(filter(None, map(OUTPUT.search, words[1:])), None):
        return file[1] if program in WRAPPERS else program, "", 1
    return program + (" --ignored" if "--ignored" in words else ""), "", 0 if program in WRAPPERS else 1


class Unit:
    """A step or a test, from its first process to its last."""

    def __init__(self, test=""):
        self.test, self.name, self.kind, self.level = test, test, "", -1
        self.ticks, self.alive, self.inside = 0, 0, Counter()


class Process:
    """`own` and `waited` are the kernel's ticks for it and its ended children, and `last` what it used until the last look."""

    def __init__(self, number, parent):
        self.number, self.parent, self.comm, self.name, self.place, self.unit = number, parent, None, "", "", None
        self.own = self.waited = self.last = 0


class Ledger:
    def __init__(self, name, proc="/proc"):
        self.name, self.proc, self.second = name, Path(proc), os.sysconf("SC_CLK_TCK")
        self.me, self.user = str(os.getpid()), os.getuid()
        self.agent = self.above_me()
        self.seen, self.tests, self.scratch = {}, {}, {}  # processes, and the units of tests by label and by folder
        self.now, self.spent, self.faults, self.fault = self.machine(), 0.0, 0, ""
        self.clear()
        self.look()
        self.clear()  # what was used before doesn't count
        self.done, self.thread = threading.Event(), threading.Thread(target=self.watch, daemon=True)

    def clear(self):
        self.began, self.first, self.looks = time.time(), self.now, []
        self.steps, self.tested, self.programs, self.others = {}, {}, {}, Counter()
        self.intervals = {}
        for unit in {process.unit for process in self.seen.values() if process.unit}:
            unit.ticks = 0
            unit.inside.clear()

    # ---- What the kernel says

    def machine(self):
        """The ticks that all processors were busy, idle or waiting for a disk, and those that the host gave to others."""
        user, nice, system, idle, disk, irq, soft, stolen = map(int, (self.proc / "stat").read_text().split(None, 9)[1:9])
        return user + nice + system + irq + soft, idle, disk, stolen

    def stat(self, number):
        """When the process started, its parent, its short name, and the ticks of it and of the children that it waited for."""
        head, _, tail = (self.proc / number / "stat").read_text(errors="replace").rpartition(")")
        said = tail.split()
        return said[19], said[1], head.partition("(")[2], int(said[11]) + int(said[12]), int(said[13]) + int(said[14])

    @staticmethod
    def owner(folder):
        """The user that a process runs as, unless it has ended or is one of the system's own."""
        try:
            user = folder.stat().st_uid
        except OSError:
            return None
        return user if user >= 1000 else None

    def all(self):
        found = {}
        for number in filter(str.isdigit, os.listdir(self.proc)):
            try:
                found[number] = self.stat(number)
            except (OSError, IndexError, ValueError):  # it has ended
                continue
        return found

    def above_me(self):
        """GitHub's agent and its shell, which started this program."""
        found, number = set(), self.me
        while number not in ("0", "1") and number not in found:
            found.add(number)
            number = self.stat(number)[1]
        return found - {self.me}

    # ---- A look

    def watch(self):
        in_a_row = 0
        while in_a_row < FAULTS and not self.done.wait(EVERY):
            began = time.thread_time()
            try:
                self.look()
                in_a_row = 0
            except Exception as error:
                in_a_row, self.faults, self.fault = in_a_row + 1, self.faults + 1, repr(error)[:200]
            self.spent += time.thread_time() - began

    def look(self):
        now, found = self.machine(), self.all()
        at = time.monotonic()
        self.looks.append((round(time.time() - self.began, 1), round((now[0] - self.now[0]) / self.second, 2)))
        self.now = now
        alive = {(number, it[0]) for number, it in found.items()}
        for key in self.seen.keys() - alive:
            if key in self.intervals:
                self.intervals[key][0] = at
        ended = [self.seen.pop(key) for key in self.seen.keys() - alive]
        for number in sorted(found, key=lambda number: int(found[number][0])):  # a test before the Bazel that it starts
            self.place(number, found)
        got = {}  # each process's children's time, by its number
        for number, (start, parent, _, own, waited) in found.items():
            process = self.seen[number, start]
            if process.unit or process.place in ("programs", "Bazel", "GitHub's agent", "measure.py"):
                self.intervals[number, start] = [at, process]
            process.last, got[number] = own - process.own, waited - process.waited
            process.parent, process.own, process.waited = parent, own, waited  # another parent, once its own has ended
            self.count(process, process.last)
        below = {}
        for process in ended:
            below.setdefault(process.parent, []).append(process)
        for number, ticks in got.items():
            groups = [self.with_all(process, below) for process in below.get(number, ())]
            ticks -= sum(process.own + process.waited for group in groups for process in group)
            if ticks > 0:
                self.share(ticks, groups, self.seen[number, found[number][0]])
        for process in ended:
            if process.unit:
                process.unit.alive -= 1
                if not process.unit.alive:
                    self.close(process.unit)

    def with_all(self, process, below):
        """A process that ended, and all that ended with it below."""
        return [process, *(it for child in below.get(process.number, ()) for it in self.with_all(child, below))]

    def share(self, ticks, groups, parent):
        """What the last look missed of the parent's children.

        Each gets at most what it had used since the look before, and a second more. The rest was of others.
        """
        weights, left = [1 + sum(process.last for process in group) for group in groups], ticks
        for group, weight in zip(groups, weights):
            part = min(left, weight + self.second, round(ticks * weight / sum(weights)))
            self.count(max(group, key=lambda process: process.last), part)
            left -= part
        if parent.place == "Bazel" and left:
            self.add(self.steps, "steps too short to see", left)
        elif parent.number != "1":  # which also waits for those whose own parent has ended, and they have counted
            self.count(parent, left, f"{parent.name}'s, too short to see")

    def count(self, process, ticks, name=""):
        if process.unit:
            process.unit.ticks += ticks
            process.unit.inside[name or process.name] += ticks
        elif process.place == "programs":
            self.add(self.programs, name or process.name, ticks)
        else:
            self.others[process.place] += ticks

    @staticmethod
    def add(tally, name, ticks, number=0, kind=""):
        entry = tally.setdefault(name, [0, 0, kind])
        entry[0] += number
        entry[1] += ticks

    # ---- Whose is it?

    def place(self, number, found):
        """Says whose a process is and what it is called, when it is new and when it has become another program."""
        start, parent, comm, *_ = found[number]
        process = self.seen.get((number, start))
        if process and process.comm == comm:
            return process
        process = process or self.seen.setdefault((number, start), Process(number, parent))
        process.comm = comm
        above = self.place(parent, found) if parent in found else None
        words = [] if "2" in (number, parent) else words_of(self.proc / number)
        place, unit = self.whose(process, words, above)
        if not process.unit:
            process.place, process.unit = place, unit
            if unit:
                unit.alive += 1
        elif unit and unit.test and not process.unit.test:
            self.becomes(process.unit, unit)
        name, kind, level = called(words, comm)
        if process.place == "programs" and name != process.name:
            self.add(self.programs, name, 0, 1)
        process.name = name
        if (unit := process.unit) and not unit.test and level > unit.level:
            unit.name, unit.kind, unit.level = name, kind, level
        return process

    def whose(self, process, words, above):
        """The kind of process it is, if it belongs to no step or test, and else that."""
        if above and above.unit:
            return "", above.unit
        if process.number == "2" or (above and above.place == "the kernel"):
            return "the kernel", None
        if process.number == self.me:
            return "measure.py", None
        if process.number in self.agent or process.comm.startswith("Runner."):
            return "GitHub's agent", None
        folder = self.proc / process.number
        if self.owner(folder) not in (self.user, None):
            return "another job", None
        # A test's own Bazel has no parent, but knows the test's name or uses its folder.
        test, scratch = test_of(folder)
        scratch = scratch or next((it[1] for it in map(SCRATCH.search, words) if it), "")
        if test and scratch:
            self.scratch[scratch] = test
        if test := test or self.scratch.get(scratch) or (scratch and f"a test in {scratch[:8]}"):
            return "", self.tests.setdefault(test, Unit(test))
        if above and above.place == "Bazel":  # its child is still called like Bazel for a moment
            return "", Unit()
        if words and words[0].startswith("bazel("):
            return "Bazel", None
        if above and above.place in ("programs", "measure.py"):
            return "programs", None
        return (above.place, None) if above and above.place else ("the system", None)

    def becomes(self, step, test):
        """Bazel's child was seen before it ran the test's program."""
        test.ticks += step.ticks
        test.inside.update(step.inside)
        for process in self.seen.values():
            if process.unit is step:
                process.unit = test
                test.alive += 1

    def close(self, unit):
        if not unit.test:
            return self.add(self.steps, unit.name, unit.ticks, 1, unit.kind)
        entry = self.tested.setdefault(unit.test, [0, 0, Counter()])
        entry[0] += 1
        entry[1] += unit.ticks
        entry[2].update(unit.inside)
        self.tests.pop(unit.test, None)

    # ---- The end

    def finish(self, file):
        try:
            self.done.set()
            self.thread.join(timeout=30)
            if self.thread.is_alive():
                raise RuntimeError("the last look doesn't end")
            self.look()
            for unit in {process.unit for process in self.seen.values() if process.unit}:
                self.close(unit)
            kept = self.content()
            with gzip.open(file, "wt", encoding="utf-8") as text:
                json.dump(kept, text)
            share = 100 * self.spent / max(1, kept["seconds"] * kept["processors"])
            print(f"{len(self.looks)} looks at what used the processors took {self.spent:.1f} s of one, {share:.2f}% of all")
        except Exception as error:
            print(f"What used the processors isn't kept: {error!r}")

    def content(self):
        def seconds(ticks):
            return round(ticks / self.second, 2)

        tests = {}
        for label, (number, ticks, inside) in self.tested.items():
            most = dict(inside.most_common(INSIDE))
            if len(inside) > INSIDE:
                most[f"{len(inside) - INSIDE} others"] = sum(inside.values()) - sum(most.values())
            tests[label] = [number, seconds(ticks), {name: seconds(it) for name, it in most.items()}]
        machine = [seconds(b - a) for a, b in zip(self.first, self.now)]
        intervals = []
        for (number, start), (end, process) in self.intervals.items():
            unit = process.unit
            kind = ("TestRunner" if unit.test else unit.kind or "other steps") if unit else process.place
            program = re.sub(r"[^\w.()+-]", "?", process.comm)[:40]
            intervals.append([int(number), seconds(int(start)), round(end, 3), kind, unit.name if unit else "", program])
        return {
            "version": 1,
            "name": self.name,
            "began": round(self.began, 1),
            "seconds": round(time.time() - self.began, 1),
            "processors": os.cpu_count(),
            **dict(zip(("busy", "idle", "waited_for_disk", "taken_by_the_host"), machine)),
            "steps": {name: [number, seconds(ticks), kind] for name, (number, ticks, kind) in self.steps.items()},
            "tests": tests,
            "programs": {name: [number, seconds(ticks)] for name, (number, ticks, _) in self.programs.items()},
            "others": {place: seconds(ticks) for place, ticks in self.others.items() if ticks},
            "looks": self.looks,
            "intervals": intervals,
            "ledger": round(self.spent, 2),
            "failed_looks": [self.faults, self.fault],
        }


def begin(name, proc="/proc"):
    """The ledger of the command that starts now, or nothing where the kernel doesn't say what each process used."""
    if not os.path.exists(f"{proc}/stat"):
        return None
    try:
        ledger = Ledger(name, proc)
        ledger.thread.start()
        return ledger
    except Exception as error:
        print(f"What used the processors isn't kept: {error!r}")
        return None
