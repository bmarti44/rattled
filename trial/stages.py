#!/usr/bin/env python3
"""TRIAL. Where the time of one edit goes in a session without proofs, by stage and by function. It runs as root.

    stages.py RATTLED WORK LINES EDITS

The program, its edits and the session are those of the race (race.py). The compiler is a release's, with its symbols and
nothing added. For one thread and for as many as the session takes by itself, it

1. times EDITS edits without anything beside them,
2. counts how often each function of the build, the driver, the engine and the linker is called for an edit,
3. notes entry and return of those that are called a few times, with a sample 8,000 times a second beside it. So each sample
   belongs to a stage,
4. samples EDITS edits without those notes, since each note costs a microsecond or two.

Before that it divides a build from nothing into its front end, the making of machine code for all of the program's own
crates together, and the linking. With 0 EDITS it does only that.
"""

import bisect
import collections
import importlib.util
import os
import re
import statistics
import struct
import subprocess
import sys
import time
from pathlib import Path

RATTLED, WORK, LINES, EDITS = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), int(sys.argv[3]), int(sys.argv[4])
BINARY = RATTLED / "build/rattle"
TRACING = Path("/sys/kernel/tracing")
STAGES = re.compile(r"(rattle::build|driver|engine|link|objects|specializing|syntax|expansion|codegen::(program|separate|build|seen)|specializer::(program|build|kept|specialize|run)|resolve::(program|update|again|items|names|scope)|mir_library::(kept|stock|changes|library|bodies|reached|chosen))\b")
FEW = 60  # calls for one edit

sys.argv[1:] = [str(RATTLED), "/bin/false", str(WORK), str(LINES), "1", "1"]
spec = importlib.util.spec_from_file_location("race", Path(__file__).with_name("race.py"))
race = importlib.util.module_from_spec(spec)
spec.loader.exec_module(race)
race.PER_PACKAGE = int(os.environ.get("PACKAGE") or race.PER_PACKAGE)  # lines


def functions():
    """The binary's functions: name, address, size and place in the file."""
    data = BINARY.read_bytes()
    phoff, shoff = struct.unpack_from("<QQ", data, 0x20)
    phentsize, phnum, shentsize, shnum = struct.unpack_from("<HHHH", data, 0x36)
    segments = []
    for i in range(phnum):
        kind, _, offset, address, _, size, _, _ = struct.unpack_from("<IIQQQQQQ", data, phoff + i * phentsize)
        if kind == 1:
            segments.append((address, offset, size))
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * shentsize) for i in range(shnum)]
    found = []
    for _, kind, _, _, offset, size, link, _, _, each in sections:
        if kind != 2:
            continue
        strings = sections[link][4]
        for at in range(offset, offset + size, each):
            name, info, _, _, address, length = struct.unpack_from("<IBBHQQ", data, at)
            if info & 15 != 2 or not length:
                continue
            for start, place, room in segments:
                if start <= address < start + room:
                    found.append((data[strings + name : data.index(b"\0", strings + name)].decode(errors="replace"), address, length, address - start + place))
    return sorted(found, key=lambda it: it[1])


def tell(file, text, more=False):
    # No seek: Python's append mode goes to the end of a file, and these refuse that.
    out = os.open(TRACING / file, os.O_WRONLY | (os.O_APPEND if more else os.O_TRUNC))
    try:
        os.write(out, text.encode())
    finally:
        os.close(out)


class Probes:
    """A note at the entry of each chosen function, and one at its return."""

    def __init__(self, chosen):
        self.names, self.missing = [], []
        tell("tracing_on", "0")
        tell("uprobe_events", "")  # the kernel keeps those of the size before
        tell("trace_clock", "mono")
        tell("buffer_size_kb", "60000")
        for name, _, _, place in chosen:
            number = len(self.names)
            try:
                tell("uprobe_events", f"p:st/p{number} {BINARY}:{place:#x}\n", True)
                tell("uprobe_events", f"r:st/r{number} {BINARY}:{place:#x}\n", True)
            except OSError as problem:
                self.missing.append(f"{name}: {problem}")
            self.names.append(name)
        print(f"{len(self.names) - len(self.missing)} probes, and none for {len(self.missing)}: {self.missing[:5]}")
        if len(self.missing) > len(self.names) / 10:
            sys.exit(1)

    def record(self, wanted, returns, function):
        """Runs a function with the notes switched on, and gives them: thread, seconds, kind, name."""
        for number in wanted:
            for kind in "pr" if returns else "p":
                file = f"events/st/{kind}{number}/enable"
                if (TRACING / file).exists():
                    tell(file, "1")
        tell("trace", "")
        tell("tracing_on", "1")
        function()
        tell("tracing_on", "0")
        for number in wanted:
            for kind in "pr":
                file = f"events/st/{kind}{number}/enable"
                if (TRACING / file).exists():
                    tell(file, "0")
        found = []
        with (TRACING / "trace").open(errors="replace") as lines:
            for line in lines:
                it = re.match(r".*?-(\d+)\s+\[\d+\]\s+\S+\s+([\d.]+): (\w+): ?(.*)", line)
                if it:
                    found.append((int(it[1]), float(it[2]), it[3], it[4]))
        return found


def edit_all(session, copy, change, count, mark=False):
    """Edits a body in turns, or adds a line, or changes nothing, and gives the milliseconds of each."""
    places, times = [it["k"] for it in copy.program.places], []
    for turn in range(count):
        time.sleep(0.01)
        place = places[turn % len(places)]
        began = change(place)
        if mark:
            tell("trace_marker", "begins")
        session.tell()
        done = session.answer("ok")
        if mark:
            tell("trace_marker", "ended")
        times.append((done - began) * 1000)
    return times


def middle(values):
    return f"{statistics.median(values):.2f} ({min(values):.2f} to {max(values):.2f}, {len(values)})"


def tree(events, names, main, edits):
    """Nested stages: the milliseconds of each path for one edit, and how often it's entered."""
    spent, own, calls = collections.Counter(), collections.Counter(), collections.Counter()
    stacks, spans = collections.defaultdict(list), []
    for thread, now, what, _ in events:
        if not re.fullmatch(r"[pr]\d+", what):
            continue
        name, stack = names[int(what[1:])], stacks[thread]
        if what[0] == "p":
            stack.append([name, now, 0.0])
            continue
        while stack:
            its, since, inner = stack.pop()
            path = ("" if thread == main else "other threads", *(it[0] for it in stack), its)
            spent[path] += now - since
            own[path] += now - since - inner
            calls[path] += 1
            spans.append((thread, since, now, path))
            if stack:
                stack[-1][2] += now - since
            if its == name:
                break
    print(f"   ms for one edit, in all / without those below it, and calls ({sum(calls.values()) / edits:.0f} pairs of notes for one edit)")
    total = sum(it for path, it in spent.items() if len(path) == 2 and path[0] == "")
    for path in sorted(spent, key=lambda it: [(-spent[it[: n + 1]], it[n]) if it[: n + 1] in spent else (0, it[n]) for n in range(len(it))]):
        each = spent[path] * 1000 / edits
        if spent[path] >= 0.004 * total:
            print(f"   {'  ' * (len(path) - 2)}{each:7.3f} /{own[path] * 1000 / edits:7.3f} {calls[path] / edits:6.1f}x  {'[other] ' if path[0] else ''}{path[-1]}")
    return spans


def samples(pid, name, seconds, function):
    """What `perf` finds while the function runs: thread, seconds, symbol."""
    data = WORK / f"{name}.perf"
    recorder = subprocess.Popen(["perf", "record", "-q", "-e", "cpu-clock", "-F", "8000", "-k", "CLOCK_MONOTONIC", "-p", str(pid), "-o", str(data)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    result = function()
    recorder.send_signal(2)
    recorder.wait()
    return result, parsed(data)


def parsed(data):
    said = subprocess.run(["perf", "script", "--ns", "-i", str(data), "-F", "tid,time,ip,sym"], capture_output=True, text=True, errors="replace").stdout
    found = []
    for line in said.splitlines():
        it = re.match(r"\s*(\d+)\s+([\d.]+):\s+[0-9a-f]+\s+(.*?)\s*$", line)
        if it:
            found.append((int(it[1]), float(it[2]), it[3] or "?"))
    return found


def flat(found, edits, most=45, rate=8):
    by, crates = collections.Counter(), collections.Counter()
    for _, _, symbol in found:
        by[symbol] += 1
        crates[symbol.split("::")[0] if "::" in symbol else "(kernel and others)"] += 1
    print(f"   {len(found)} samples, {len(found) / rate / edits:.2f} ms of processor time for one edit")
    print("   by crate: " + ", ".join(f"{name} {n / rate / edits:.2f}" for name, n in crates.most_common(14)))
    for name, n in by.most_common(most):
        print(f"   {n / rate / edits:7.3f} ms  {name[:130]}")


def within(spans, found, main, edits):
    """Each sample in the innermost stage that was open in its thread."""
    by = collections.defaultdict(list)
    for thread, since, until, path in spans:
        by[thread].append((since, until, path))
    stages = collections.defaultdict(collections.Counter)
    for thread, own in by.items():
        own.sort(key=lambda it: (it[0], -it[1]))
        starts = [it[0] for it in own]
        for its, now, symbol in found:
            if its != thread:
                continue
            at = bisect.bisect_right(starts, now) - 1
            for back in range(at, max(-1, at - 400), -1):
                if own[back][1] >= now:
                    stages[own[back][2]][symbol] += 1
                    break
            else:
                stages["(between stages)",][symbol] += 1
    total = sum(sum(it.values()) for it in stages.values()) or 1
    for path, symbols in sorted(stages.items(), key=lambda it: -sum(it[1].values()))[:28]:
        count = sum(symbols.values())
        if count < 0.008 * total:
            break
        print(f"   {count / 8 / edits:7.3f} ms in {' > '.join(path[-3:])}")
        print("              " + "; ".join(f"{n / 8 / edits:.3f} {name[:80]}" for name, n in symbols.most_common(9)))


PHASES = ("objects::compile_shelved", "cli::steps::link_inputs")


def fresh(marks, numbers):
    """A build from nothing by phase: how long each takes, and whose processor time it is."""
    program = race.Program(LINES)
    side = race.Rattled(race.Copy(program, WORK / "rattled", False))
    turns = 12 if LINES <= 200_000 else 4
    print(f"\n######## a build from nothing, {LINES:,} lines, {len(program.packages())} packages")
    for threads in (0, 1):
        words = [str(it) for it in side.command(*(["--threads", "1"] if threads else []))]
        phases = collections.defaultdict(list)

        def builds():
            for turn in range(turns):
                began = time.monotonic()
                race.run(words)
                spans.append((began, time.monotonic()))

        spans = []
        notes = marks.record(numbers, True, builds)
        for began, ended in spans:
            within = {(what[0], marks.names[int(what[1:])]): now for _, now, what, _ in notes if began <= now <= ended}
            made, linked = within.get(("p", PHASES[0])), within.get(("p", PHASES[1]))
            if made and linked:
                for what, it in (("front end", made - began), ("machine code", linked - made), ("linking and the end", ended - linked), ("all", ended - began)):
                    phases[what].append(it * 1000)
        print(f"threads: {threads or 'by itself'}: " + "; ".join(f"{what} {middle(it)}" for what, it in phases.items()), flush=True)
        data = WORK / "fresh.perf"
        subprocess.run(["perf", "record", "-q", "-e", "cpu-clock", "-F", "4000" if LINES <= 200_000 else "500", "-k", "CLOCK_MONOTONIC", "-o", str(data), "--", *words], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        flat(parsed(data), 1, 25, 4 if LINES <= 200_000 else 0.5)


def series(threads, chosen, probes):
    program = race.Program(LINES)
    copy = race.Copy(program, WORK / "rattled", False)
    side = race.Rattled(copy)
    if threads:
        usual = side.command
        side.command = lambda *more: usual(*more, "--threads", str(threads))
    session = race.Session(side, "--incremental")
    main = session.process.pid
    print(f"\n######## {os.environ.get('SIDE')}: {race.WORD}(){' with a contract' if race.CLAUSE else ''}, {LINES:,} lines ({copy.lines:,} without blanks), {len(program.packages())} packages, {len(program.functions):,} functions, threads: {threads or 'by itself'}")
    print(f"the first build: {session.first * 1000:.0f} ms, {race.holding(main)[0]:.0f} MiB")
    nothing = lambda _: time.perf_counter()
    rate = lambda _: copy.edit("rate")
    try:
        edit_all(session, copy, copy.edit, 15)
        for what, change in (("one line of a body", copy.edit), ("a line added", copy.add), ("a constant", rate), ("nothing edited", nothing)):
            print(f"{what}: {middle(edit_all(session, copy, change, EDITS))} ms", flush=True)
        if probes is None:
            return
        for what, change in (("one line of a body", copy.edit), ("nothing edited", nothing)):
            print(f"\n==== {what}: by function, without notes", flush=True)
            _, found = samples(main, "flat", 0, lambda: edit_all(session, copy, change, EDITS))
            flat(found, EDITS, 45 if change == copy.edit else 15)
            counted = probes.record(range(len(chosen)), False, lambda: edit_all(session, copy, change, 2))
            hits = collections.Counter(it[2] for it in counted)
            few = [number for number in range(len(chosen)) if 0 < hits[f"p{number}"] <= 2 * FEW]
            many = [(n // 2, chosen[int(it[1:])][0]) for it, n in hits.most_common(40) if re.fullmatch(r"p\d+", it) and n > 2 * FEW]
            print(f"\n==== {what}: {len(few)} functions are called up to {FEW} times. More often: " + ", ".join(f"{name} {n}x" for n, name in many))
            kept = []
            times, found = samples(main, "staged", 0, lambda: kept.append(probes.record(few, True, lambda: edit_all(session, copy, change, EDITS, True))))
            print(f"==== {what}: by stage", flush=True)
            spans = tree(kept[0], probes.names, main, EDITS)
            print(f"\n==== {what}: what runs in each stage", flush=True)
            within(spans, found, main, EDITS)
    finally:
        session.end()


def machine():
    print(Path("/proc/cpuinfo").read_text().split("model name", 1)[1].split("\n", 1)[0].lstrip("\t: "), os.cpu_count(), "processors")


def main():
    machine()
    race.shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    race.SAID.mkdir(parents=True, exist_ok=True)
    if os.environ.get("PLAIN"):
        for threads in (0, 1):
            series(threads, [], None)
        return
    chosen = [it for it in functions() if STAGES.match(it[0]) and it[2] >= 200 and "Drop::drop" not in it[0] and not it[0].endswith(".thunk")]
    phases = [it for it in functions() if it[0] in PHASES]
    print(f"{len(chosen)} functions may be stages, and {len(phases)} begin a phase")
    probes = Probes([*phases, *chosen])
    for threads in (1,):
        series(threads, [*phases, *chosen], probes)


if __name__ == "__main__":
    main()
