#!/usr/bin/env python3
"""TRIAL. How fast two programs of several packages run if each package is compiled by itself, beside all packages together.

    running.py RATTLED SOURCES WORK ROUNDS

Today `rattle build --unproved` compiles all packages that it has the source of together. A cache on the disk needs each one
by itself, and then only generic and `#[inline]` functions are inlined across packages. Today's compiler can do both: the
second way takes each package's files, made with the steps that Bazel uses, and only `main` from its source.

The two programs are examples of the repository: a compressor of 12 packages, with its other half, and a ray tracer of 14. They
have contracts, and this build proves nothing, so both ways take `--unchecked`, which asks for no permission and adds no
checks. A call costs more beside such code than beside code with checks, so this shows the most that the second way can
lose. The programs run in turns, and have to give the same bytes.
"""

import concurrent.futures
import hashlib
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

RATTLED, SOURCES, WORK, ROUNDS = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve(), int(sys.argv[4])
BINARY, LIBRARY = RATTLED / "build/rattle", RATTLED / "build/release/library"
LIBRARIES = (RATTLED / "build/release/crates").read_text().split()
ALIASES = {
    "examples/ray_tracer:machine": "examples/ray_tracer/avx2/machine",
    "examples/ray_tracer:width": "examples/ray_tracer/avx2/width",
    "examples/zlib:codec": "examples/zlib/variants/faster:codec",
}
ENVIRONMENT = {"HOME": os.environ["HOME"], "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}


def run(words, into=None, source=None):
    """Gives the seconds of processor time and of the clock."""
    with open(into or os.devnull, "wb") as out, open(source or os.devnull, "rb") as given, open(WORK / "errors", "wb") as errors:
        began = time.perf_counter()
        process = subprocess.Popen([str(it) for it in words], stdin=given, stdout=out, stderr=errors, env=ENVIRONMENT)
        _, status, usage = os.wait4(process.pid, 0)
        took = time.perf_counter() - began
    process.returncode = os.waitstatus_to_exitcode(status)
    if process.returncode:
        sys.exit(f"{' '.join(map(str, words[:6]))}: status {process.returncode}\n{(WORK / 'errors').read_text(errors='replace')[:3000]}")
    return usage.ru_utime + usage.ru_stime, took


def name(label):
    return re.split("[/:]", label)[-1]


class Package:
    def __init__(self, label):
        self.label, self.name = label, name(label)
        folder = SOURCES / label.partition(":")[0]
        listed = re.search(r"deps = \[(.*?)\]", (folder / "BUILD.bazel").read_text(), re.S)
        labels = [ALIASES.get(it, it) for it in re.findall(r'"//([^"]+)"', listed[1])] if listed else []
        self.libraries = ["core", *(name(it) for it in labels if it.startswith("library/"))]
        self.below = [it for it in labels if not it.startswith("library/")]
        own = WORK / "sources" / self.name
        shutil.copytree(folder / "src", own)
        self.root = next(it for it in (own / "lib.rt", own / "main.rt") if it.exists())
        self.stem = WORK / "files" / self.name


class Program:
    def __init__(self, label):
        self.packages, self.name = [], name(label)
        self.add(label)
        self.main = self.packages[-1]
        self.lines = sum(len(it.read_text().splitlines()) for package in self.packages for it in package.root.parent.rglob("*.r[ts]"))
        self.words = [BINARY, "build", "--unproved", "--unchecked", "--library-crates", ",".join(LIBRARIES), "--crate-name", self.main.name]
        self.words += [f"{it}={LIBRARY}/{it}.rti" for it in LIBRARIES]

    def add(self, label):
        """Those below come first."""
        if label not in [it.label for it in self.packages]:
            package = Package(label)
            for it in package.below:
                self.add(it)
            self.packages.append(package)

    def together(self, output):
        sources = [f"{it.name}={it.root},{','.join([*map(name, it.below), *it.libraries])}" for it in self.packages]
        return run([*self.words, "--output", output, *sources])

    def alone(self, output):
        for it in self.packages[:-1]:
            self.make(it)
        words = [f"{it.name}={it.stem}.rti,{','.join([*map(name, it.below), *it.libraries])}" for it in self.packages[:-1]]
        main = self.main
        return run([*self.words, "--output", output, *words, f"{main.name}={main.root},{','.join([*map(name, main.below), *main.libraries])}"])

    def make(self, package):
        """The files of one package, with Bazel's steps. Those below it have theirs already."""
        own = ["--unchecked", "--crate-name", package.name]
        direct = [*(LIBRARY / it for it in package.libraries), *(WORK / "files" / name(it) for it in package.below)]
        interfaces = [word for it in direct for word in ("--interface", f"{it}.rti", "--codegen-interface", f"{it}.rtc")]
        exports = [*(f"{LIBRARY}/{it}.rtg" for it in LIBRARIES), *(f"{it.stem}.rtg" for it in self.packages if it.stem.with_suffix(".rtg").exists())]
        run([BINARY, "bodies", *own, *interfaces, "--output", f"{package.stem}.rtb", "--export-output", f"{package.stem}.rtg", package.root])
        run([BINARY, "object", *own, "--output", f"{package.stem}.rts", f"{package.stem}.rtb", *exports])
        run([BINARY, "interface", *own, *interfaces, "--output", f"{package.stem}.rti", "--codegen-output", f"{package.stem}.rtc", package.root])


def middle(values):
    return f"{statistics.median(values):.3f} ({min(values):.3f} to {max(values):.3f}, {len(values)})"


def race(what, programs, words, source=None):
    """Both ways in turns. Their output has to be the same."""
    times, sums = {way: [] for way in programs}, set()
    for turn in range(ROUNDS + 1):
        for way in list(programs)[:: 1 if turn % 2 else -1]:
            used, _ = run([programs[way], *words], WORK / "said", source)
            sums.add(hashlib.sha256((WORK / "said").read_bytes()).hexdigest())
            if turn:  # the first one only warms up
                times[way].append(used)
    if len(sums) != 1:
        sys.exit(f"{what}: the two programs differ in what they write")
    first, second = (statistics.median(it) for it in times.values())
    print(f"{what}: " + "; ".join(f"{way} {middle(it)}" for way, it in times.items()) + f" s of processor time; by itself takes {second / first:.3f} times as long", flush=True)


def main():
    print(Path("/proc/cpuinfo").read_text().split("model name", 1)[1].split("\n", 1)[0].lstrip("\t: "), os.cpu_count(), "processors")
    shutil.rmtree(WORK, ignore_errors=True)
    built = {}
    for label in ("examples/zlib/compress", "examples/zlib/decompress", "examples/ray_tracer/demo"):
        for folder in ("sources", "files"):
            shutil.rmtree(WORK / folder, ignore_errors=True)
            (WORK / folder).mkdir(parents=True)
        program = Program(label)
        ways = {"together": WORK / f"{program.name}-together", "by itself": WORK / f"{program.name}-alone"}
        program.together(ways["together"])
        program.alone(ways["by itself"])
        built[program.name] = ways
        print(f"{program.name}: {len(program.packages)} packages ({', '.join(it.name for it in program.packages)}), {program.lines:,} lines; bytes: " + ", ".join(f"{way} {it.stat().st_size:,}" for way, it in ways.items()), flush=True)

    text = WORK / "text"
    parts = sorted(it for it in SOURCES.rglob("*") if it.suffix in (".antt", ".rt", ".rs", ".md") and it.is_file())
    with text.open("wb") as file:
        for it in parts:
            file.write(it.read_bytes())
            if file.tell() > 24_000_000:
                break
    print(f"the text: {text.stat().st_size:,} bytes of this repository's sources")
    for level in ("1", "6", "9"):
        race(f"compress {level}", built["compress"], [level], text)
    packed = WORK / "packed"
    run([built["compress"]["together"], "6"], packed, text)
    race("decompress", built["decompress"], [], packed)
    for kind, scene, width, height in (("plain", "stairs", 48, 27), ("fast", "stairs", 480, 270), ("fast", "room", 480, 270), ("fast", "desk", 480, 270)):
        race(f"ray tracer, {kind} {scene} {width} x {height}", built["demo"], [kind, scene, width, height])


if __name__ == "__main__":
    main()
