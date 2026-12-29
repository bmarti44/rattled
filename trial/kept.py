#!/usr/bin/env python3
"""TRIAL. What a dev build costs with a cache on the disk, and that nobody pays for it who didn't ask.

    kept.py PUBLISHED TRIED WORK LINES ROUNDS

PUBLISHED is today's compiler as published, TRIED the one with the cache, each with its library. The program is the race's
(race.py). It is built as it is, and then so that `main` reaches only a tenth of each package's files: together, no machine
code is made for the rest.

A comparison is worth nothing if one compiler is optimized and the other one isn't. So this says for both what they are, and
ends with an error if they differ. Three rows may not move by more than the noise: a build without the option, one that says
`off`, and a session's first build.
"""

import hashlib
import importlib.util
import os
import re
import shutil
import statistics
import sys
from pathlib import Path

PUBLISHED, TRIED, WORK, LINES, ROUNDS = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve(), int(sys.argv[4]), int(sys.argv[5])
sys.argv[1:] = [str(TRIED), str(WORK), str(LINES), "0"]
spec = importlib.util.spec_from_file_location("stages", Path(__file__).with_name("stages.py"))
stages = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stages)
race = stages.race
HOME = WORK / "home"
OWN = re.compile(r"(rattle::(build|bodies|main|run)|cli|driver|link|objects|parallel|codegen::(program|separate|build|seen)|specializer|resolve|mir_library|encoding|abi|tables|object)\b")
FEWEST_OF_A_DEV_BUILD = 3700  # functions of OWN's crates: release 0.1.0 has 2,598, the dev build of 438547f9bd 5,308
MOST_NOISE = 0.10
TODAY, AUTO, OFF = "today's compiler", "without the option", "`off`"
FIRST, NONE, ONE = "`on`, the first time", "`on`, nothing edited", "`on`, after an edit that no other package sees"
MAIN, ALL = "`on`, after an edit that only `main` sees", "`on`, after an edit that all see"
faults = []


def kind_of(folder):
    stages.BINARY = folder / "build/rattle"
    # Not all of them: the prover's are in the binary too, and there are many more of those.
    count = sum(1 for it in stages.functions() if OWN.match(it[0]) and it[2] >= 120 and "Drop::drop" not in it[0] and not it[0].endswith(".thunk"))
    digest = hashlib.sha256(stages.BINARY.read_bytes()).hexdigest()
    kind = "dev" if count >= FEWEST_OF_A_DEV_BUILD else "O3"
    print(f"{folder.name}: SHA-256 {digest}, {stages.BINARY.stat().st_size:,} bytes, {count:,} functions of its own: {kind}", flush=True)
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


def lists():
    return {it: it.read_bytes()[:16] for it in HOME.glob(".cache/rattled/crates/*/list")}


def one_column(what, copy, rounds):
    today, tried = side_of(copy, PUBLISHED, "today"), side_of(copy, TRIED, "tried")
    took, processor, most, wrote = ({it: [] for it in (TODAY, AUTO, OFF, FIRST, NONE, ONE, MAIN, ALL)} for _ in range(4))
    packages = len(copy.program.packages()) + 1
    more, place = {"HOME": str(HOME)}, copy.program.places[-1]["k"]

    def one(name, side, words, counts, writes=None):
        before = lists()
        ended = race.run(words, more=more)
        if "ran a second time" in ended.errors or "ran twice" in ended.errors or "disk cache, since" in ended.errors or "keeps no more" in ended.errors:
            raise race.Problem(f"{name}: {ended.errors}")
        new = sum(1 for path, stem in lists().items() if before.get(path) != stem)
        if writes is not None and new != writes:
            faults.append(f"{LINES:,} lines, {what}, {name}: it wrote {new} packages, and not {writes}")
        race.has_to_print(side.executable, copy.number)
        if counts:
            took[name].append(ended.seconds * 1000)
            processor[name].append(ended.processor * 1000)
            most[name].append(ended.mib)
            wrote[name].append(new)

    for turn in range(rounds + 1):  # the first one only warms up
        plain = [(TODAY, today, []), (AUTO, tried, []), (OFF, tried, ["--disk-cache=off"])]
        for name, side, words in plain[turn % 3:] + plain[: turn % 3]:
            one(name, side, side.command(*words), turn, 0)
        shutil.rmtree(HOME, ignore_errors=True)
        HOME.mkdir()
        one(FIRST, tried, tried.command("--disk-cache=on"), turn, packages)
        one(NONE, tried, tried.command("--disk-cache=on"), turn, 0)
        copy.edit(place)
        one(ONE, tried, tried.command("--disk-cache=on"), turn, 1)
        last = copy.name(f"p{copy.program.last}", "lib")
        last.write_text(last.read_text() + f"\npub fn added{turn}() -> u64 {{\n    {turn}\n}}\n")
        one(MAIN, tried, tried.command("--disk-cache=on"), turn, 2)
        copy.edit("rate")
        one(ALL, tried, tried.command("--disk-cache=on"), turn, packages)

    sizes = {it: sum(path.stat().st_size for path in HOME.glob(f".cache/rattled/crates/*/*.{it}")) for it in ("rti", "rtc", "rtg", "rts")}
    sizes["lists"] = sum(it.stat().st_size for it in lists())
    first = statistics.median(took[TODAY])
    print(f"\n#### {what}: {rounds} rounds, milliseconds")
    print("| | Clock | Against today | Processor | MiB at most | Packages written |\n|---|---|---|---|---|---|")
    for name, values in took.items():
        print(f"| {name} | {middle(values)} | {statistics.median(values) / first:.3f} | {statistics.median(processor[name]):,.0f} | {statistics.median(most[name]):,.0f} | {statistics.median(wrote[name]):.0f} |")
    # Each package has two versions there: the last one and the one that it replaced.
    print("on the disk after that: " + ", ".join(f"{it} {size:,}" for it, size in sizes.items()) + f" bytes, together {sum(sizes.values()) / 2**20:,.0f} MiB", flush=True)
    has_to_stay(f"without the option, {what}", took[TODAY], took[AUTO])
    has_to_stay(f"with `off`, {what}", took[TODAY], took[OFF])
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
    texts = {it: copy.name(f"p{it}", "lib").read_text() for it in program.packages()}
    few = max(3, ROUNDS // 3)
    rounds = ROUNDS if LINES <= 200_000 else max(5, ROUNDS // 2) if LINES <= 1_000_000 else few
    today, tried = one_column("all of it used", copy, rounds)
    first_of_a_session({"today": today, "tried": tried}, few)
    for package in program.packages():
        path = copy.name(f"p{package}", "lib")
        text = texts[package]
        calls = re.findall(r"    sum \+= .*;\n", text)
        for it in calls[max(1, len(calls) // 10):]:
            text = text.replace(it, "")
        path.write_text(text)
    # What it prints now, by today's compiler, after each edit too: those reach other files than `main` does now.
    plain = race.Copy.edit

    def edit(place):
        plain(copy, place)
        race.run(today.command())
        copy.number = int(race.run([today.executable]).said)

    race.run(today.command())
    copy.number, copy.edit = int(race.run([today.executable]).said), edit
    one_column("a tenth of it used", copy, rounds)
    for it in faults:
        print(f"!! {it}")
    sys.exit(1 if faults else 0)


if __name__ == "__main__":
    main()
