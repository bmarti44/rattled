#!/usr/bin/env python3
"""TRIAL. What a build costs if each package that wasn't edited comes from files. It runs as root, and changes no compiler.

    parts.py RATTLED WORK LINES EDITS

Today's compiler can take a crate that is already built, from the files beside its .rti. So this makes those files for each
package of the race's program (race.py) with the steps that Bazel uses. Then it edits the last package, and builds with that
one and `main` from their sources and the others from files:

1. as a new process, by phase, beside one that makes everything anew, and one that has only `main` to make,
2. in a session, with the memory that it holds, beside a session that has every package from its source.

After each series the program has to print the right number.
"""

import concurrent.futures
import importlib.util
import re
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

spec = importlib.util.spec_from_file_location("stages", Path(__file__).with_name("stages.py"))
stages = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stages)
race, WORK, LINES, EDITS = stages.race, stages.WORK, stages.LINES, stages.EDITS
BINARY = stages.BINARY
TURNS = 11 if LINES <= 200_000 else 5
EXTENSIONS = ("rti", "rtc", "rts", "rtg", "rtb")


class Parts:
    """Each package's files, and the builds that take them."""

    def __init__(self, side):
        self.side, self.folder = side, WORK / "files"
        self.folder.mkdir()
        self.library = {Path(it.partition("=")[2]).stem: Path(it.partition("=")[2]).with_suffix("") for it in side.library}
        self.names, self.took = [f"p{it}" for it in side.copy.program.packages()], defaultdict(list)
        began = time.monotonic()
        self.make("p0")
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            list(pool.map(self.make, self.names[1:]))
        self.make("app")
        self.number = side.copy.number  # what a program made only of these files prints
        print(f"the files of {len(self.names)} packages took {time.monotonic() - began:.1f} s, three processes for each")
        print("one package's steps, each a process with one thread, ms: " + "; ".join(f"{it} {stages.middle(ms)}" for it, ms in self.took.items()))
        sizes = {it: sum(path.stat().st_size for path in self.folder.glob(f"*.{it}")) for it in EXTENSIONS}
        print("their bytes for each line: " + ", ".join(f".{it} {size / LINES:.0f}" for it, size in sizes.items()) + f"; without .rtb {sum(sizes[it] for it in EXTENSIONS[:-1]) / 2**20:.0f} MiB in all")

    def make(self, name):
        own = {"p0": [], "app": [self.folder / it for it in self.names]}.get(name, [self.folder / "p0"])
        below, exports = [self.library["core"], self.library["std"], *own], [*self.library.values(), *own]
        interfaces = [word for it in below for word in ("--interface", f"{it}.rti", "--codegen-interface", f"{it}.rtc")]
        stem, root = self.folder / name, self.side.copy.folder / name / ("src/main.rt" if name == "app" else "src/lib.rt")
        for step in (
            ["bodies", "--crate-name", name, *interfaces, "--output", f"{stem}.rtb", "--export-output", f"{stem}.rtg", root],
            ["object", "--crate-name", name, "--output", f"{stem}.rts", f"{stem}.rtb", *(f"{it}.rtg" for it in exports)],
            ["interface", "--crate-name", name, *interfaces, "--output", f"{stem}.rti", "--codegen-output", f"{stem}.rtc", root],
        ):
            began = time.monotonic()
            done = subprocess.run([str(BINARY), *map(str, step)], capture_output=True, text=True, env=race.ENVIRONMENT)
            self.took[step[0]].append((time.monotonic() - began) * 1000)
            if done.returncode:
                sys.exit(f"{name}, {step[0]}: {race.shown(done.stdout + done.stderr)}")

    def command(self, sources, *more):
        """A build with these packages and `main` from their sources, and the others from files."""
        folder, words = self.side.copy.folder, []
        for it in sorted(self.names, key=lambda it: it in (sources or [])):  # what is built comes first
            path = f"{folder}/{it}/src/lib.rt" if it in (sources or []) else f"{self.folder}/{it}.rti"
            words.append(f"{it}={path},{'' if it == 'p0' else 'p0,'}core,std")
        main = f"app={folder}/app/src/main.rt,{','.join(self.names)},core,std"
        if sources is None:
            words = [f"{it}={self.folder}/{it}.rti,{'' if it == 'p0' else 'p0,'}core,std" for it in self.names]
            main = f"app={self.folder}/app.rti,{','.join(self.names)},core,std"
        return [*self.side.words, *more, "--crate-name", "app", "--output", self.side.executable, *self.side.library, *words, main]


def fresh(parts, marks, numbers):
    """New processes, in turns, by phase."""
    copy, place = parts.side.copy, parts.side.copy.program.places[-1]["k"]
    kinds = {"nothing is made": None, "only main is made": [], "one package and main are made": parts.names[-1:]}
    try:
        race.run(parts.command(None))
        race.has_to_print(parts.side.executable, copy.number)
    except race.Problem as problem:
        print(f"!! nothing is made: {problem}", flush=True)
        kinds.pop("nothing is made")
    race.run(parts.command([]))
    race.has_to_print(parts.side.executable, copy.number)
    for threads in (0, 1):
        more = ["--threads", "1"] if threads else []
        spans, phases, most = [], defaultdict(lambda: defaultdict(list)), defaultdict(list)

        def builds():
            for turn in range(TURNS):
                for kind, sources in kinds.items():
                    if sources:
                        copy.edit(place)
                    began = time.monotonic()
                    ended = race.run(parts.command(sources, *more))
                    spans.append((kind, began, time.monotonic()))
                    most[kind].append(ended.mib)
                    if sources and not turn:
                        race.has_to_print(parts.side.executable, copy.number)

        notes = marks.record(numbers, True, builds)
        for kind, began, ended in spans:
            within = {(what[0], marks.names[int(what[1:])]): now for _, now, what, _ in notes if began <= now <= ended}
            made, linked = within.get(("p", stages.PHASES[0])), within.get(("p", stages.PHASES[1]))
            if not (made and linked):
                phases[kind]["all, with no phases"].append((ended - began) * 1000)
            if made and linked:
                for what, it in (("front end", made - began), ("machine code", linked - made), ("linking and the end", ended - linked), ("all", ended - began)):
                    phases[kind][what].append(it * 1000)
        print(f"\n==== new processes, threads: {threads or 'by itself'}, milliseconds")
        for kind, its in phases.items():
            print(f"{kind}: " + "; ".join(f"{what} {stages.middle(it)}" for what, it in its.items()) + f"; {statistics.median(most[kind]):.0f} MiB at most", flush=True)

    for kind, sources in list(kinds.items())[:2]:
        data = WORK / "fresh.perf"
        words = [str(it) for it in parts.command(sources)]
        subprocess.run(["perf", "record", "-q", "-e", "cpu-clock", "-F", "4000", "-k", "CLOCK_MONOTONIC", "-o", str(data), "--", *words], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"\n==== {kind}: by function")
        stages.flat(stages.parsed(data), 1, 30, 4)


def memory(pid):
    text = Path(f"/proc/{pid}/smaps_rollup").read_text()
    return ", ".join(f"{name} {int(re.search(rf'^{name}:\s+(\d+)', text, re.M)[1]) / 1024:.0f}" for name in ("Rss", "Pss", "Anonymous"))


def sessions(parts):
    side, copy, place = parts.side, parts.side.copy, parts.side.copy.program.places[-1]["k"]
    for what, sources in (("everything from files, main too", None), ("only main from its source", []), ("the others from files", parts.names[-1:])):
        side.command = lambda *more: parts.command(sources, *more)
        try:
            session = race.Session(side, "--incremental")
        except race.Problem as problem:
            print(f"!! a session, {what}: {problem}", flush=True)
            continue
        try:
            pid = session.process.pid
            print(f"\n==== a session, {what}: the first build {session.first * 1000:.0f} ms; MiB: {memory(pid)}", flush=True)
            nothing = lambda _: time.perf_counter()
            for change, name in ((nothing, "nothing edited"),) if not sources else ((copy.edit, "warming up"), (copy.edit, "one line of a body"), (nothing, "nothing edited")):
                times = []
                for _ in range(EDITS if name != "warming up" else 10):
                    time.sleep(0.01)
                    began = change(place)
                    session.tell()
                    times.append((session.answer("ok") - began) * 1000)
                print(f"{name}: {stages.middle(times)} ms", flush=True)
            race.has_to_print(side.executable, copy.number if sources else parts.number)
            print(f"MiB after that: {memory(pid)}", flush=True)
        finally:
            session.end()


def main():
    stages.machine()
    race.shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    race.SAID.mkdir(parents=True, exist_ok=True)
    program = race.Program(LINES)
    side = race.Rattled(race.Copy(program, WORK / "rattled", False))
    print(f"\n######## {LINES:,} lines ({side.copy.lines:,} without blanks), {len(program.packages())} packages, {len(program.files)} files, {race.WORD}()", flush=True)
    parts = Parts(side)
    phases = [it for it in stages.functions() if it[0] in stages.PHASES]
    fresh(parts, stages.Probes(phases), range(len(phases)))
    sessions(parts)


if __name__ == "__main__":
    main()
