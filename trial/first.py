#!/usr/bin/env python3
"""TRIAL. What a dev build from nothing costs today, with each package compiled by itself, and with each package's files left on
the disk, and then what the build after it costs, which takes them.

    first.py PUBLISHED TRIED WORK LINES ROUNDS

PUBLISHED is today's compiler as published, TRIED the one to look at, each with its library. TRIED goes each way by a switch, so
one compiler is compared with itself. The program is the race's (race.py). It is built as it is, and then so that `main`
reaches only a tenth of each package's files: together, no machine code is made for the rest.

A comparison is worth nothing if one compiler is optimized and the other one isn't. So this says for both what they are, and
ends with an error if they differ. And two rows can't change by what is tried: a build that compiles all packages together,
and a session's first build. If one of them moves by more than the noise, that's an error too.
"""

import hashlib
import importlib.util
import os
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

PUBLISHED, TRIED, WORK, LINES, ROUNDS = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve(), int(sys.argv[4]), int(sys.argv[5])
sys.argv[1:] = [str(TRIED), str(WORK), str(LINES), "0"]
spec = importlib.util.spec_from_file_location("stages", Path(__file__).with_name("stages.py"))
stages = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stages)
race = stages.race
FILES, SOURCES = WORK / "files", WORK / "sources"
FEWEST_OF_A_DEV_BUILD = 3700  # functions: an O3 build of this compiler has about 2,600, a dev build 5,300
MOST_NOISE = 0.10
faults = []


def kind_of(folder):
    stages.BINARY = folder / "build/rattle"
    count = len(stages.functions())
    digest = hashlib.sha256(stages.BINARY.read_bytes()).hexdigest()
    kind = "dev" if count >= FEWEST_OF_A_DEV_BUILD else "O3"
    print(f"{folder.name}: SHA-256 {digest}, {stages.BINARY.stat().st_size:,} bytes, {count:,} functions: {kind}", flush=True)
    return kind


def middle(values):
    return f"{statistics.median(values):,.0f} ({min(values):,.0f} to {max(values):,.0f}, {len(values)})"


def spread(values):
    """Half of the range that the middle half of the values has, as a share of their median."""
    if len(values) < 4:
        return (max(values) - min(values)) / 2 / statistics.median(values)
    first, _, last = statistics.quantiles(values, n=4)
    return (last - first) / 2 / statistics.median(values)


def has_to_stay(what, before, after):
    moved, noise = statistics.median(after) / statistics.median(before) - 1, max(0.03, spread(before) + spread(after))
    print(f"control, {what}: {moved:+.1%}, and the noise is {noise:.1%}", flush=True)
    if abs(moved) > noise:
        faults.append(f"{LINES:,} lines, {what}: moved by {moved:+.1%}, and the noise is {noise:.1%}")
    if noise > MOST_NOISE:
        faults.append(f"{LINES:,} lines, {what}: a noise of {noise:.1%} is too much to compare anything")


def side_of(copy, folder, name):
    side = race.Rattled(copy)
    side.words = [str(it).replace(str(race.RATTLED), str(folder)) for it in side.words]
    side.library = [it.replace(str(race.RATTLED), str(folder)) for it in side.library]
    side.executable = WORK / f"app-{name}"
    return side


def with_files(side, edited):
    """The words of a build that has only this package and `main` from their sources."""
    words = []
    for it in side.command():
        name, _, rest = str(it).partition("=")
        if re.fullmatch(r"p\d+", name) and name != edited:
            it = f"{name}={FILES}/{name}.rti,{rest.partition(',')[2]}"
        words.append(it)
    built = [it for it in words if re.match(r"p\d+=", str(it)) and ".rti" in str(it)]
    others = [it for it in words if it not in built]
    at = next(i for i, it in enumerate(others) if re.match(r"(p\d+|app)=", str(it)))
    return [*others[:at], *built, *others[at:]]


def one_column(what, copy, rounds):
    today, tried = side_of(copy, PUBLISHED, "today"), side_of(copy, TRIED, "tried")
    ways = {
        "today, all together": (today, None),
        "the same, by the tried compiler": (tried, {"RATTLE_TRIAL_TOGETHER": "1"}),
        "each package by itself": (tried, {}),
        "each by itself, and its files written": (tried, {"RATTLE_TRIAL_FILES": str(FILES)}),
    }
    took, processor, most = ({it: [] for it in [*ways, "the build after an edit, over the files"]} for _ in range(3))

    def one(name, side, more, words, counts):
        ended = race.run(words, more=more)
        if counts:
            took[name].append(ended.seconds * 1000)
            processor[name].append(ended.processor * 1000)
            most[name].append(ended.mib)

    names = list(ways)
    for turn in range(rounds + 1):  # the first one only warms up
        for name in names[turn % len(names):] + names[: turn % len(names)]:
            shutil.rmtree(FILES, ignore_errors=True)
            FILES.mkdir()
            side, more = ways[name]
            one(name, side, more, side.command(), turn)
            if not turn:
                race.has_to_print(side.executable, copy.number)
    if not list(FILES.iterdir()):
        one("each by itself, and its files written", tried, ways["each by itself, and its files written"][1], tried.command(), False)
    sizes = {it: sum(path.stat().st_size for path in FILES.glob(f"*.{it}")) for it in ("rti", "rtc", "rtg", "rts")}

    SOURCES.write_text("".join(f"{it}\n" for it in sorted(copy.folder.rglob("*.rt"))))
    place, last = copy.program.places[-1]["k"], f"p{copy.program.last}"
    after = "the build after an edit, over the files"
    for turn in range(rounds + 1):
        copy.edit(place)
        one(after, tried, {"RATTLE_TRIAL_SOURCES": str(SOURCES)}, with_files(tried, last), turn)
        race.has_to_print(tried.executable, copy.number)

    first = statistics.median(took[names[0]])
    print(f"\n#### {what}: {rounds} rounds, milliseconds")
    print("| | Clock | Against today | Processor | MiB at most |\n|---|---|---|---|---|")
    for name, values in took.items():
        print(f"| {name} | {middle(values)} | {statistics.median(values) / first:.3f} | {statistics.median(processor[name]):,.0f} | {statistics.median(most[name]):,.0f} |")
    print("files: " + ", ".join(f".{it} {size:,}" for it, size in sizes.items()) + f" bytes, together {sum(sizes.values()) / 2**20:,.0f} MiB", flush=True)
    has_to_stay(f"all together, {what}", took[names[0]], took[names[1]])
    return today, tried


def first_of_a_session(sides, rounds):
    took = {it: [] for it in sides}
    for turn in range(rounds):
        for name in list(sides)[:: 1 if turn % 2 else -1]:
            session = race.Session(sides[name], "--incremental")
            session.end()
            took[name].append(session.first * 1000)
    print("\na session's first build: " + "; ".join(f"{name} {middle(it)} ms" for name, it in took.items()))
    has_to_stay("a session's first build", *took.values())


def same_bytes(copy):
    """Whether the files that a whole build leaves are those that Bazel's steps write. This only says so, and is no error."""
    side, folder = side_of(copy, TRIED, "steps"), WORK / "steps"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    shutil.rmtree(FILES, ignore_errors=True)
    FILES.mkdir()
    race.run(side.command(), more={"RATTLE_TRIAL_FILES": str(FILES)})
    library = {it.partition("=")[0]: it.partition("=")[2].removesuffix(".rti") for it in side.library}
    for package in copy.program.packages():
        name, stem = f"p{package}", f"{folder}/p{package}"
        own = [f"{folder}/p0"] if package else []
        interfaces = [word for it in [library["core"], library["std"], *own] for word in ("--interface", f"{it}.rti", "--codegen-interface", f"{it}.rtc")]
        root = copy.name(name, "lib")
        for step in (
            ["bodies", "--crate-name", name, *interfaces, "--output", f"{stem}.rtb", "--export-output", f"{stem}.rtg", root],
            ["object", "--crate-name", name, "--output", f"{stem}.rts", f"{stem}.rtb", *(f"{it}.rtg" for it in [*library.values(), *own])],
            ["interface", "--crate-name", name, *interfaces, "--output", f"{stem}.rti", "--codegen-output", f"{stem}.rtc", root],
        ):
            race.run([TRIED / "build/rattle", *step])
        said = []
        for kind in ("rti", "rtc", "rtg", "rts"):
            one, other = (FILES / f"{name}.{kind}").read_bytes(), (folder / f"{name}.{kind}").read_bytes()
            low, high = 0, min(len(one), len(other))
            while low < high:
                half = (low + high + 1) // 2
                low, high = (half, high) if one[-half:] == other[-half:] else (low, half - 1)
            said.append(f".{kind} " + ("the same" if one == other else f"the same but for the first {len(one) - low:,} of {len(one):,} bytes ({len(other):,} by the steps)"))
        print(f"{name}, a whole build's files beside those of Bazel's steps: " + ", ".join(said), flush=True)


def main():
    print(Path("/proc/cpuinfo").read_text().split("model name", 1)[1].split("\n", 1)[0].lstrip("\t: "), os.cpu_count(), "processors")
    if kind_of(PUBLISHED) != kind_of(TRIED):
        sys.exit("!! one compiler is an O3 build and the other one isn't, so their times say nothing")
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    race.SAID.mkdir(parents=True, exist_ok=True)
    program = race.Program(LINES)
    copy = race.Copy(program, WORK / "rattled", False)
    print(f"\n######## {LINES:,} lines ({copy.lines:,} without blanks), {len(program.packages())} packages, {len(program.files)} files", flush=True)
    few = max(3, ROUNDS // 3)
    rounds = ROUNDS if LINES <= 200_000 else max(5, ROUNDS // 2) if LINES <= 1_000_000 else few
    if LINES <= 200_000:
        same_bytes(copy)
    today, tried = one_column("all of it used", copy, rounds)
    first_of_a_session({"today": today, "tried": tried}, few)
    for package in program.packages():
        path = copy.name(f"p{package}", "lib")
        text = path.read_text()
        calls = re.findall(r"    sum \+= .*;\n", text)
        for it in calls[max(1, len(calls) // 10):]:
            text = text.replace(it, "")
        path.write_text(text)
    # What it prints now, by today's compiler. The edited file isn't reached any more, so an edit changes nothing in that.
    race.run(today.command())
    copy.number = int(race.run([today.executable]).said)
    kept = copy.number
    copy.edit = lambda place: (race.Copy.edit(copy, place), setattr(copy, "number", kept))
    one_column("a tenth of it used", copy, rounds)
    for it in faults:
        print(f"!! {it}")
    sys.exit(1 if faults else 0)


if __name__ == "__main__":
    main()
