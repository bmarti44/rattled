#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Measures how fast programs compile and run, with upstream's compiler, with ours and with Rust's.

    speed.py UPSTREAM OURS WORK COMPILE_ROUNDS RUN_ROUNDS    writes WORK/speed.md and WORK/speed.json

UPSTREAM and OURS are checkouts with their compiler and built library, and OURS also has what rattle-run reads. It fails
if a program doesn't build, doesn't run, or prints something else in one build than in another. No time makes it fail.

Each program in the folder "speed" is one text for all compilers. Rust, and the build that is proved, take it as it is, so
that one is in the Rust dialect, whose checks stay in. The other builds of Rattle are in its own dialect, where
"--unchecked" has a meaning. For them, what follows "// plain: " replaces its line.

"large" is synthetic: copies of all programs as the modules of one, to see how a compiler does with more lines.

Nothing else may use the machine. It empties Linux's file cache before each cold build, so it needs sudo.
"""

import hashlib
import json
import math
import os
import platform
import re
import resource
import shlex
import shutil
import subprocess
import sys
import time
import zlib
from pathlib import Path
from statistics import median

SOURCES = Path(__file__).resolve().parent / "speed"
PROGRAMS = sorted(path.stem for path in SOURCES.glob("*.rs"))
LARGE, COPIES = "large", 10
LIBRARY = ["core", "os", "access", "heap", "global", "alloc", "std"]
RUST, RUST_CHECKED, RUST_DEBUG = "Rust", "Rust, overflow checks", "Rust, debug"
FREE = "ours, proved, no checks"  # what the example zlib/reference is, whose program `inflate` was taken from
READY = {("inflate", FREE): "rattle/bazel-bin/examples/zlib/reference/reference"}


def in_plain(text):
    return re.sub(r"^( *).*// plain: (.*)$", r"\1\2", text, flags=re.MULTILINE)


def large():
    names = [f"{name}_{copy}" for copy in range(COPIES) for name in PROGRAMS]
    modules = [f"mod {name} {{\n{(SOURCES / name.rpartition('_')[0]).with_suffix('.rs').read_text()}}}\n" for name in names]
    calls = [f"    if chosen == {number} {{\n        {name}::main();\n    }}\n" for number, name in enumerate(names, 1)]
    main = ["// plain: #[unconfined]\nfn main() {\n    let chosen = std::env::args().count();\n", *calls, "}\n"]
    return "".join(modules + main)


def streams():
    """The input of `inflate`: a zlib stream after its length. Such digits give it many symbols to decode."""
    text = " ".join(hashlib.sha256(str(number).encode()).hexdigest() for number in range(100_000))
    stream = zlib.compress(text.encode(), 6)
    return len(stream).to_bytes(4, "little") + stream


def rattle(checkout, *options):
    def command(source, output):
        library = [f"{name}={checkout}/rattle/bazel-bin/library/{name}/{name}.rti" for name in LIBRARY]
        words = ["--unproved", *options, "--library-crates", ",".join(LIBRARY), "--crate-name", source.stem]
        own = f"{source.stem}={source.with_suffix('.rt')},core,std"
        return [f"{checkout}/rattle/build/rattle", "build", *words, "--output", output, *library, own]

    return command


def rust(*own):
    # Not rustup's `rustc`, which would first look for this one, and count.
    rustc, options = said("rustup", "which", "rustc"), ["-Ctarget-cpu=x86-64-v3", "--edition=2024", "-Awarnings", *own]
    return lambda source, output: [rustc, *options, "-o", output, source]


def builds(upstream, ours):
    return {
        "upstream, no checks": rattle(upstream, "-O3"),
        "ours, dev": rattle(ours),
        "ours": rattle(ours, "-O3"),
        "ours, unchecked": rattle(ours, "-O3", "--unchecked"),
        "ours, proved, checks stay": lambda source, output: [
            f"{ours}/rattle/rattle-run",
            "--disk-cache=off",  # or each build but the first would take proofs of the one before
            "-O3",
            "--output",
            output,
            source,
        ],
        RUST: rust("-O"),
        RUST_CHECKED: rust("-O", "-Coverflow-checks=on"),
        RUST_DEBUG: rust(),
    }


def processor():
    """The processor's seconds that all programs took which ended so far. `time` gives only hundredths."""
    used = resource.getrusage(resource.RUSAGE_CHILDREN)
    return used.ru_utime + used.ru_stime


def measure(command, folder, given=None):
    """Runs it. `time` starts it, since Linux would count Python's own memory for a process that Python starts."""
    numbers = folder / "numbers"
    with (folder / "output").open("wb") as output, open(given or os.devnull, "rb") as file:
        words = ["/usr/bin/time", "--quiet", "--format=%M", f"--output={numbers}", *map(str, command)]
        used, began = processor(), time.perf_counter()
        done = subprocess.run(words, cwd=folder, stdin=file, stdout=output, stderr=subprocess.PIPE, check=False)
        seconds, used = time.perf_counter() - began, processor() - used
    if done.returncode:
        raise RuntimeError(f"{shlex.join(map(str, command))}\nstatus {done.returncode}\n{done.stderr.decode()[-6000:]}")
    if b"takes the proofs of an earlier run" in done.stderr:
        raise RuntimeError("rattle-run took kept proofs, so this isn't the time from nothing")
    printed = hashlib.sha256((folder / "output").read_bytes()).hexdigest()
    return {"seconds": seconds, "processor": used, "mib": int(numbers.read_text()) / 1024}, printed


def empty_cache():
    subprocess.run("sync; echo 3 | sudo tee /proc/sys/vm/drop_caches > /dev/null", shell=True, check=True)


def turned(items, by):
    """Each round starts with the next one. The order stays, so each still comes after the same, but for the first."""
    items = list(items)
    return items[by % len(items) :] + items[: by % len(items)]


class Measured:
    def __init__(self, work, ways):
        self.work, self.ways = work, ways
        self.results, self.printed, self.wrong = {}, {}, []

    def attempt(self, program, build, what, command, given=None):
        """Keeps one sample. After its first failure, a program's build is left out."""
        entry = self.results.setdefault(program, {}).setdefault(build, {"cold": [], "warm": [], "run": []})
        try:
            sample, printed = measure(command, self.work / "in", given)
        except RuntimeError as error:
            del self.results[program][build]
            self.wrong.append(f"{program}, {build}, {what}: {error}")
            return
        if what == "run":
            first = self.printed.setdefault(program, (printed, build))
            if printed != first[0]:
                self.wrong.append(f"{program}: {build} prints something else than {first[1]}")
        entry[what].append(sample)

    def executable(self, program, build):
        return self.work / "built" / f"{program}-{list(self.ways).index(build)}"

    def compile(self, rounds):
        for number in range(rounds):
            for program in [*PROGRAMS, LARGE]:
                for build in turned(self.ways, number):
                    if (program, build) in READY or (number and build not in self.results[program]) or not self.ways[build]:
                        continue
                    command = self.ways[build](self.work / "sources" / f"{program}.rs", self.executable(program, build))
                    empty_cache()
                    self.attempt(program, build, "cold", command)
                    if build in self.results[program]:
                        self.attempt(program, build, "warm", command)
            print(f"compiled, round {number + 1}", flush=True)

    def run_once(self, program, number):
        given = self.work / "streams" if program == "inflate" else None
        for build in turned(self.results[program], number):
            self.attempt(program, build, "run", [self.executable(program, build)], given)

    def run(self, rounds):
        for number in range(rounds):
            for program in [*PROGRAMS, LARGE] if number == 0 else PROGRAMS:
                self.run_once(program, number)
            print(f"ran, round {number + 1}", flush=True)


def middle(samples, what="seconds"):
    return median(sample[what] for sample in samples)


def shown(samples):
    if not samples:
        return "-"
    seconds = [sample["seconds"] for sample in samples]
    return f"{median(seconds):.3f} ({min(seconds):.3f} to {max(seconds):.3f})"


def slower(entry, other):
    return middle(entry["run"]) / middle(other["run"])


def table(results):
    head = "Program | Build | Compile, s | Compile, processor, s | Compiler, MiB | Run, s | Run, Rust = 1 | Run, MiB | Size, KiB"
    lines = [f"| {head} |", "|---|---|" + "--:|" * 7]
    for program, entries in results.items():
        is_large = program == LARGE
        for build, entry in entries.items():
            ratio = "-" if is_large or RUST not in entries else f"{slower(entry, entries[RUST]):.2f}"
            cells = [
                f"**{program}** (synthetic)" if is_large else f"**{program}**",
                build,
                shown(entry["warm"]),
                f"{middle(entry['warm'], 'processor'):.3f}" if entry["warm"] else "-",
                f"{middle(entry['warm'], 'mib'):.0f}" if entry["warm"] else "-",
                "-" if is_large else shown(entry["run"]),
                ratio,
                "-" if is_large else f"{middle(entry['run'], 'mib'):.1f}",
                f"{entry['bytes'] / 1024:.0f}",
            ]
            lines.append("| " + " | ".join(cells) + " |")
    return lines


def mean(ratios):
    ratios = list(ratios)
    return f"{math.exp(sum(map(math.log, ratios)) / len(ratios)):.2f}"


def summary(results):
    """The geometric mean over the programs, for the builds that have them all."""
    small = [entries for program, entries in results.items() if program != LARGE]
    lines = ["| Build, with Rust = 1 | Run | Compile | Compile, processor |", "|---|--:|--:|--:|"]
    for build in small[0]:
        if not all(build in entries and RUST in entries for entries in small):
            continue
        cells = [mean(slower(entries[build], entries[RUST]) for entries in small)]
        for what in ("seconds", "processor"):
            cells.append(mean(middle(entries[build]["warm"], what) / middle(entries[RUST]["warm"], what) for entries in small))
        lines.append(f"| {build} | " + " | ".join(cells) + " |")
    return lines


def report(results, about, rounds):
    lines = ["# Speed", "", *(f"- {name}: {value}" for name, value in about.items()), ""]
    lines += [
        f"Each time is the median, with the least and the most, of {rounds[0]} builds and {rounds[1]} runs on this one machine.",
        "A compiler's files are in memory by then. The first build of each round, without them, is only in speed.json.",
        '"Processor" is the time that all threads took together.',
        "The builds of Rust are for x86-64-v3, as Rattle's programs are. All else is rustc's default. With `-O` that is 16 codegen",
        "units, thin LTO within the crate alone, glibc's allocator, and SipHash in a `HashMap`. Rattle has an allocator of its",
        "own and a faster hash that isn't cryptographic. Keep that in mind for `json`, `maps` and `words`.",
        "The debug build is `rustc` without `-O`: with checks for overflow, and without debug info, which ours hasn't either.",
        "Memory is what Linux says of the largest process, and it counts a few pages late, so a value below 1 MiB is only small.",
        "",
        "Geometric means over all programs but the synthetic one:",
        "",
        *summary(results),
        "",
        *table(results),
    ]
    return "\n".join(lines) + "\n"


def said(*command):
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()


def version_of(checkout):
    commit = said("git", "-C", checkout, "rev-parse", "HEAD")
    return f"commit {commit}, compiler with the SHA-256 {said('sha256sum', checkout / 'rattle/build/rattle')[:16]}…"


def facts(upstream, ours):
    model = re.search(r"model name\s*: (.*)", Path("/proc/cpuinfo").read_text())
    return {
        "Processor": f"{model[1]}, {os.cpu_count()} threads",
        "System": f"{platform.freedesktop_os_release()['PRETTY_NAME']}, Linux {platform.release()}",
        "Ours": version_of(ours),
        "Upstream's": version_of(upstream),
        "Rust": said("rustc", "--version"),
        "Lines of the synthetic program": f"{len(large().splitlines()):,}",
    }


def main():
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    upstream, ours, work = (Path(word).resolve() for word in sys.argv[1:4])
    rounds = [int(word) for word in sys.argv[4:]]
    for folder in ("sources", "built", "in"):
        (work / folder).mkdir(parents=True)
    for program in [*PROGRAMS, LARGE]:
        text = large() if program == LARGE else (SOURCES / f"{program}.rs").read_text()
        (work / "sources" / f"{program}.rs").write_text(text)
        (work / "sources" / f"{program}.rt").write_text(in_plain(text))
    (work / "streams").write_bytes(streams())

    ways = builds(upstream, ours) | {FREE: None}
    measured = Measured(work, ways)
    os.environ["XDG_CACHE_HOME"] = str(work / "cache")
    measured.compile(rounds[0])
    if (work / "cache/rattled").exists():
        measured.wrong.append("rattle-run kept proofs, so its later builds may not be from nothing")
    else:
        print("rattle-run took and kept no proofs", flush=True)
    for (program, build), file in READY.items():
        shutil.copy(ours / file, measured.executable(program, build))
        measured.results[program][build] = {"cold": [], "warm": [], "run": []}
    measured.run(rounds[1])

    results = {}  # in the order of the builds, not of the last round
    for program, entries in measured.results.items():
        results[program] = {build: entries[build] for build in ways if build in entries}
    for program, entries in results.items():
        for build, entry in entries.items():
            entry["bytes"] = measured.executable(program, build).stat().st_size
    about = facts(upstream, ours)
    text = report(results, about, rounds)
    (work / "speed.md").write_text(text)
    (work / "speed.json").write_text(json.dumps({"about": about, "results": results, "wrong": measured.wrong}, indent=1))
    print(text)
    if measured.wrong:
        sys.exit("\n\n".join(["WRONG:", *measured.wrong]))


if __name__ == "__main__":
    main()
