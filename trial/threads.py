#!/usr/bin/env python3
"""TRIAL. Whether the number of threads changes a byte of what a dev build makes.

    threads.py RATTLED SOURCES WORK ROUNDS

RATTLED is a compiler with its library. A cache on the disk may only leave `--threads` out of its lists if no number of them,
and no order in which they happen to run, changes a byte. So this builds programs of several packages again and again, and
compares sums: of the whole program, and of the four files that the single steps make of each package. The programs are the
race's (race.py) at three sizes, and two examples of the repository (running.py).

Then the same with four builds side by side, which have more threads than there are processors, so that their order changes.
"""

import concurrent.futures
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

RATTLED, SOURCES, WORK, ROUNDS = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve(), int(sys.argv[4])
BINARY, LIBRARY = RATTLED / "build/rattle", RATTLED / "build/release/library"
LIBRARIES = (RATTLED / "build/release/crates").read_text().split()
ENVIRONMENT = {"HOME": os.environ["HOME"], "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
THREADS = (1, 2, 4, 8, None)  # with None the build finds out how many it has work for
different = []


def script(name, *words):
    """A script beside this one, which reads its words as it is loaded."""
    sys.argv[1:] = [str(it) for it in words]
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Package:
    def __init__(self, name, root, below, libraries):
        self.name, self.root, self.below, self.libraries = name, root, below, libraries


def of_the_race(lines):
    race = script("race", RATTLED, "/bin/false", WORK / "race", lines, 1, 1)
    program = race.Program(lines)
    copy = race.Copy(program, WORK / "race" / f"sources-{lines}", False)
    names = [f"p{it}" for it in program.packages()]
    packages = [Package(it, copy.folder / it / "src/lib.rt", [] if it == "p0" else ["p0"], ["core", "std"]) for it in names]
    return [], [*packages, Package("app", copy.folder / "app/src/main.rt", names, ["core", "std"])], str(copy.number)


def example(label):
    running = script("running", RATTLED, SOURCES, WORK / "example" / label.replace("/", "-"), 1)
    for it in ("sources", "files"):
        (running.WORK / it).mkdir(parents=True)
    program = running.Program(label)
    return ["--unchecked"], [Package(it.name, it.root, [running.name(below) for below in it.below], it.libraries) for it in program.packages], None


def run(words):
    done = subprocess.run([str(it) for it in words], capture_output=True, text=True, errors="replace", env=ENVIRONMENT)
    if done.returncode:
        sys.exit(f"{' '.join(map(str, words[:8]))}: status {done.returncode}\n{(done.stdout + done.stderr)[:3000]}")


def counted(threads):
    return [] if threads is None else ["--threads", threads]


def first_difference(one, other):
    """Where two files differ first, and in how many bytes, if they are of one length."""
    a, b = one.read_bytes(), other.read_bytes()
    at = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    count = sum(x != y for x, y in zip(a, b)) if len(a) == len(b) else "?"
    return f"{len(a):,} and {len(b):,} bytes, first at {at:,}, {count} bytes differ"


class Results:
    """What was made, by its sum. It keeps one file for each sum."""

    def __init__(self, title):
        self.title, self.seen, self.kept = title, defaultdict(lambda: defaultdict(list)), WORK / "kept"

    def add(self, what, how, path):
        found = hashlib.sha256(path.read_bytes()).hexdigest()
        if not self.seen[what][found]:
            self.kept.mkdir(exist_ok=True)
            shutil.copy(path, self.kept / found)
        self.seen[what][found].append(how)

    def tell(self, count):
        bad = {what: sums for what, sums in self.seen.items() if len(sums) > 1}
        print(f"{self.title}: {sum(len(it) for sums in self.seen.values() for it in sums.values()):,} files, of {len(self.seen)} kinds; {len(bad)} kinds differ; {count}", flush=True)
        for what, sums in list(bad.items())[:12]:
            different.append(f"{self.title}, {what}")
            files = [self.kept / it for it in sums]
            print(f"!! {what}: {len(sums)} different ones. {first_difference(*files[:2])}")
            for found, hows in sums.items():
                print(f"     {found[:12]}: {', '.join(f'{hows.count(it)} x {it}' for it in sorted(set(hows), key=str))}")
        shutil.rmtree(self.kept, ignore_errors=True)


def whole(title, options, packages, said, rounds):
    """Whole builds, alone and then four at a time."""
    words = [BINARY, "build", "--unproved", *options, "--library-crates", ",".join(LIBRARIES), "--crate-name", packages[-1].name]
    words += [f"{it}={LIBRARY}/{it}.rti" for it in LIBRARIES]
    sources = [f"{it.name}={it.root},{','.join([*it.below, *it.libraries])}" for it in packages]
    folder, results = WORK / "whole", Results(f"{title}, the program")
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)

    def build(number, threads, how):
        output = folder / f"app-{number}"
        run([*words, *counted(threads), "--output", output, *sources])
        return threads, how, output

    began, number = time.monotonic(), 0
    for _ in range(rounds):
        for threads in THREADS:
            _, _, output = build(0, threads, "alone")
            results.add("program", f"{threads or 'as many as it likes'} alone", output)
    if said is not None:
        printed = subprocess.run([str(folder / "app-0")], capture_output=True, text=True).stdout.split()
        if printed != [said]:
            sys.exit(f"{title}: the program printed {printed} and not {said}")
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        jobs = []
        for _ in range(rounds):
            for threads in THREADS:
                number += 1
                jobs.append(pool.submit(build, number, threads, "beside others"))
        for job in jobs:
            threads, how, output = job.result()
            results.add("program", f"{threads or 'as many as it likes'} {how}", output)
            output.unlink()
    results.tell(f"{time.monotonic() - began:.0f} s")


def steps(title, options, packages, rounds):
    """The single steps, over the files that one thread made, alone and then four at a time."""
    fixed, folder, results = WORK / "fixed", WORK / "steps", Results(f"{title}, the files of each package")
    for it in (fixed, folder):
        shutil.rmtree(it, ignore_errors=True)
        it.mkdir(parents=True)

    def make(position, threads, how, to):
        package = packages[position]
        own, stem = [*options, "--crate-name", package.name, *counted(threads)], to / package.name
        direct = [*(LIBRARY / it for it in package.libraries), *(fixed / it for it in package.below)]
        interfaces = [word for it in direct for word in ("--interface", f"{it}.rti", "--codegen-interface", f"{it}.rtc")]
        exports = [*(f"{LIBRARY}/{it}.rtg" for it in LIBRARIES), *(f"{fixed}/{it.name}.rtg" for it in packages[:position])]
        run([BINARY, "bodies", *own, *interfaces, "--output", f"{stem}.rtb", "--export-output", f"{stem}.rtg", package.root])
        run([BINARY, "object", *own, "--output", f"{stem}.rts", f"{stem}.rtb", *exports])
        run([BINARY, "interface", *own, *interfaces, "--output", f"{stem}.rti", "--codegen-output", f"{stem}.rtc", package.root])
        return package.name, f"{threads} {how}", stem

    def note(name, how, stem):
        for kind in ("rti", "rtc", "rtg", "rts", "rtb"):
            path = Path(f"{stem}.{kind}")
            results.add(f"{name}.{kind}", how, path)
            if path.parent != fixed:
                path.unlink()

    began = time.monotonic()
    for position in range(len(packages)):
        note(*make(position, 1, "alone", fixed))
    for turn in range(rounds):
        for threads in THREADS[:-1]:
            for position in range(len(packages)):
                note(*make(position, threads, "alone", folder))
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        jobs = []
        for turn in range(rounds):
            for threads in THREADS[1:-1]:
                for position in range(len(packages)):
                    to = folder / f"{turn}-{threads}-{position}"
                    to.mkdir()
                    jobs.append(pool.submit(make, position, threads, "beside others", to))
        for job in jobs:
            note(*job.result())
    results.tell(f"{time.monotonic() - began:.0f} s")


def main():
    print(Path("/proc/cpuinfo").read_text().split("model name", 1)[1].split("\n", 1)[0].lstrip("\t: "), os.cpu_count(), "processors")
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    for label in ("examples/zlib/compress", "examples/zlib/decompress", "examples/ray_tracer/demo"):
        options, packages, said = example(label)
        title = f"{label}, {len(packages)} packages"
        whole(title, options, packages, said, ROUNDS)
        steps(title, options, packages, max(2, ROUNDS // 4))
    for lines in (1_000, 100_000, 1_000_000):
        options, packages, said = of_the_race(lines)
        title, few = f"{lines:,} lines, {len(packages)} packages", ROUNDS if lines < 1_000_000 else max(2, ROUNDS // 6)
        whole(title, options, packages, said, few)
        if lines < 1_000_000:
            steps(title, options, packages, max(2, ROUNDS // 4))
    print(f"{len(different)} things differ" + "".join(f"\n  {it}" for it in different))
    sys.exit(bool(different))


if __name__ == "__main__":
    main()
