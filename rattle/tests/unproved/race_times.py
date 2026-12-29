#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Trial on the Rattle program of trial/{race,kept}.py at ab4d317998.

Keep its source text, its last array edit and its two choices of reachability. Compute the answer independently
even for the sparse version. All variants use one compiler. Only the original separate build may have different
bytes. Measure fresh processes and whole builds, including the disk writes, and give CPU and wall times separately.
"""

import hashlib
import json
import os
import random
import shutil
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path
from string import Template

from joined_times import run, sha256

SIZES = {"100k": (100_000, 8), "1m": (1_000_000, 5), "3600k": (3_600_000, 3)}
LIBRARY = ("core", "os", "access", "heap", "global", "alloc", "std")
PER_FILE, PER_PACKAGE, READERS = 500, 20_000, 100

LEAF = """\
pub fn leaf$k(n: u64) -> u64 {
    n * $q % 257 + $c
}
"""
ARRAY = """\
pub fn work$k(n: u64) -> u64 {
    let table: [u64; 8] = [1, $table];
    let mut sum = n % $m + $edit;
    for i in 0..8 {
        if table[i] > $t {
            sum += table[i] * $q;
        } else {
            sum += $rate;
        }
    }
    sum % 1000003 + $call(n)
}
"""
STRUCT = """\
#[derive(Clone, Copy)]
pub struct S$k {
    pub a: u64,
    pub b: u64,
}

pub fn work$k(n: u64) -> u64 {
    let mut s = S$k { a: n % $m + 1, b: $c };
    while s.a < $t {
        s.a += s.b;
        s.b += 1;
    }
    s.a * $q + s.b + $call(n)
}
"""
ENUM = """\
#[derive(Clone, Copy)]
pub enum E$k {
    Round(u64),
    Flat { w: u64, h: u64 },
    Empty,
}

pub fn area$k(e: &E$k) -> u64 {
    match e {
        E$k::Round(r) => *r * $q,
        E$k::Flat { w, h } => *w * *h,
        E$k::Empty => $c,
    }
}

pub fn work$k(n: u64) -> u64 {
    let e = if n % 3 == 0 {
        E$k::Round(n % $m)
    } else if n % 3 == 1 {
        E$k::Flat { w: $t, h: n % $m }
    } else {
        E$k::Empty
    };
    area$k(&e) + $call(n)
}
"""
GENERIC = """\
pub fn pick$k<T: Copy>(a: T, b: T, first: bool) -> T {
    if first {
        a
    } else {
        b
    }
}

pub fn work$k(n: u64) -> u64 {
    let big = pick$k(n % $m, $c, n % 2 == 0);
    let flag = pick$k(true, false, big > $t);
    if flag {
        big * $q + $call(n)
    } else {
        big + $c
    }
}
"""
RATTLE_MAIN = """\
#[unconfined]
fn main() {
    let mut sum: u64 = 0;
$calls    println!("{}", sum);
}
"""

KINDS = {
    name: Template(text)
    for name, text in (
        ("leaf", LEAF),
        ("array", ARRAY),
        ("struct", STRUCT),
        ("enum", ENUM),
        ("generic", GENERIC),
    )
}


def leaf_value(it, n):
    return n * it["q"] % 257 + it["c"]


def value(it, rate):
    """What a function returns for its argument, worked out here and not taken from the program."""
    n, m, q, t, c = it["n"], it["m"], it["q"], it["t"], it["c"]
    called = leaf_value(it["leaf"], n)
    if it["kind"] == "array":
        own = rate if it["reads"] else it["other"]
        return (n % m + it["edit"] + sum(v * q if v > t else own for v in [1, *it["table"]])) % 1000003 + called
    if it["kind"] == "struct":
        a, b = n % m + 1, c
        while a < t:
            a, b = a + b, b + 1
        return a * q + b + called
    if it["kind"] == "enum":
        return [n % m * q, t * (n % m), c][n % 3] + called
    big = n % m if n % 2 == 0 else c
    return big * q + called if big > t else big + c


class Program:
    """The program of the earlier comparison, and the number that it has to print."""

    def __init__(self, lines):
        chance = random.Random(20261228)
        self.files, self.functions, leaves, count = [], [], [], 0
        while count < lines:
            package = count // PER_PACKAGE
            number = sum(it["package"] == package for it in self.files[-PER_PACKAGE // PER_FILE - 2 :])
            leaf = {"k": len(leaves), "q": chance.randint(3, 99), "c": chance.randint(10, 99), "package": package, "number": number}
            leaves.append(leaf)
            file = {"package": package, "number": number, "leaf": leaf, "functions": []}
            size = 8
            while size < PER_FILE:
                kind = ("array", "struct", "enum", "generic")[len(self.functions) % 4]
                near = [it for it in leaves[-8:] if it["package"] == package]
                function = {
                    "kind": kind,
                    "k": len(self.functions),
                    "file": file,
                    "leaf": chance.choice([*near, leaves[0]]),
                    "n": chance.randint(100, 9999),
                    "m": chance.randint(50, 99),
                    "q": chance.randint(3, 99),
                    "t": chance.randint(20, 40),
                    "c": chance.randint(3, 19),
                    "table": [chance.randint(2, 99) for _ in range(7)],
                    "edit": chance.randint(10000, 19999),
                    "other": chance.randint(100, 999),
                    "reads": False,
                }
                file["functions"].append(function)
                self.functions.append(function)
                size += KINDS[kind].template.count("\n") - KINDS[kind].template.count("\n\n") + 1
            self.files.append(file)
            count += size
        arrays = [it for it in self.functions if it["kind"] == "array"]
        self.readers = arrays[:: max(1, len(arrays) // READERS)][:READERS]
        for it in self.readers:
            it["reads"] = True
        self.rate = 10007
        self.last = self.files[-1]["package"]


def total(calls):
    inner = "".join(f"    sum += {it};\n" for it in calls)
    return f"pub fn total() -> u64 {{\n    let mut sum: u64 = 0;\n{inner}    sum\n}}\n"


def name(own, package, number):
    first = f"p{package}" if package != own else "crate"
    return f"{first}::m{number:04}::"


def module(file, program, place):
    package = file["package"]
    text = f"// m{file['number']:04}\n"
    if file is program.files[0]:
        text += f"pub const RATE: u64 = {program.rate};\n"
    text += "\n" + KINDS["leaf"].substitute(file["leaf"])
    offset = None
    for function in file["functions"]:
        leaf = function["leaf"]
        part = "\n" + KINDS[function["kind"]].substitute(
            function,
            table=", ".join(map(str, function["table"])),
            rate=name(package, 0, 0) + "RATE" if function["reads"] else function["other"],
            call=name(package, leaf["package"], leaf["number"]) + f"leaf{leaf['k']}",
        )
        if function is place:
            offset = len(text) + part.index(f" + {function['edit']}") + 3
        text += part
    text += "\n" + total(f"work{it['k']}({it['n']})" for it in file["functions"])
    return text, offset


def prepare(work, lines, sparse):
    # Run this in its own process so the memory for all these Python objects is gone before any timed command.
    program = Program(lines)
    place = next(it for it in program.files[-1]["functions"] if it["kind"] == "array")
    files = defaultdict(list)
    digest, count = hashlib.sha256(), 0

    def write(package, stem, text):
        nonlocal count
        path = work / package / "src" / f"{stem}.rt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        digest.update(text.encode())
        count += sum(1 for it in text.splitlines() if it.strip() and not it.lstrip().startswith("//"))
        return path

    for file in program.files:
        files[file["package"]].append(file)
        text, at = module(file, program, place)
        path = write(f"p{file['package']}", f"m{file['number']:04}", text)
        if at is not None:
            edited, offset = str(path), at
    number, reaches = 0, False
    for package, group in files.items():
        head = "".join(f"pub mod m{it['number']:04};\n" for it in group)
        used = group[: max(1, len(group) // 10)] if sparse else group
        calls = (name(package, package, it["number"]) + "total()" for it in used)
        write(f"p{package}", "lib", head + total(calls))
        for file in used:
            for function in file["functions"]:
                number += value(function, program.rate)
                reaches |= function is place
    calls = "".join(f"    sum += p{it}::total();\n" for it in files)
    write("app", "main", Template(RATTLE_MAIN).substitute(calls=calls))
    print(
        f"{count:,} lines, {len(files)} crates plus app, {len(program.files)} modules, sparse={sparse}, "
        f"edit reached={reaches}, original text SHA-256 {digest.hexdigest()}",
        flush=True,
    )
    answers = [number]
    for turn in range(max(rounds for _, rounds in SIZES.values()) + 1):
        change = value({**place, "edit": 20001 + turn}, program.rate) - value(place, program.rate)
        answers.append(number + (change if reaches else 0))
    (work / "input.json").write_text(json.dumps((len(files), edited, offset, answers)))


def words(work, compiler, count, library_names, threads):
    library = Path(__file__).absolute().parents[2] / "library"
    packages = [f"p{i}" for i in range(count)]
    command = [
        compiler,
        "build",
        "--unproved",
        "--threads",
        str(threads),
        "--library-crates",
        ",".join(library_names),
        "--crate-name",
        "app",
        "--output",
        "program",
    ]
    command.extend(f"{it}={library}/{it}/{it}.rti" for it in library_names)
    names = "core,std" if "std" in library_names else "core"
    command.extend(f"{it}={work}/{it}/src/lib.rt,{'' if it == 'p0' else 'p0,'}{names}" for it in packages)
    command.append(f"app={work}/app/src/main.rt,{','.join(packages)},{names}")
    return command


def counts(work, compiler):
    work.mkdir(parents=True)
    prepare(work, 100_000, False)
    count, _, _, answers = json.loads((work / "input.json").read_text())
    main = work / "app/src/main.rt"
    printed = main.read_text()
    quiet = printed.replace("fn main()", "fn main() -> u8").replace('println!("{}", sum);', "(sum % 239) as u8")
    for reaches, library, threads in [(True, LIBRARY, 4), (True, LIBRARY, 1), (False, LIBRARY, 4), (False, ("core",), 4)]:
        print(f"prints={reaches}, library={library}, threads={threads}", flush=True)
        main.write_text(printed if reaches else quiet)
        if (work / "selected").exists():
            shutil.rmtree(work / "selected")
        command = words(work, compiler, count, library, threads)
        expected = f"{answers[0]}\n".encode() if reaches else answers[0] % 239
        _, oracle = run(command, work, "off", expected, 0)
        for writes in (count + 1, 0):
            _, (digest, notes) = run(command, work, "selected", expected, writes, tally=True)
            print(notes, flush=True)
            if digest != oracle[0] or "trial selected" not in notes:
                raise ValueError("the instrumented run disagrees with the ordinary one")
        _, selected = run(command, work, "selected", expected, 0)
        if selected != oracle:
            raise ValueError("the runs disagree on diagnostics or program bytes")


def trial(work, compiler, lines, rounds, sparse):
    work.mkdir(parents=True)
    subprocess.run([sys.executable, __file__, "--prepare", work, str(lines), str(int(sparse))], check=True)
    count, path, offset, answers = json.loads((work / "input.json").read_text())
    command = words(work, compiler, count, LIBRARY, 4)
    samples, ratios = defaultdict(list), defaultdict(list)
    modes = ["off", "selected", "separate"]

    def measure(kind, mode, expected, writes):
        timing, result = run(command, work, mode, f"{expected}\n".encode(), writes)
        if turn:
            samples[kind, mode].append(timing)
        if mode != "separate" and results.setdefault("oracle", result) != result:
            raise ValueError(f"{kind} {mode} disagrees with another joined build on bytes or diagnostics")
        return timing

    for turn in range(rounds + 1):  # Discard one warmup, including explicit checks of auto and simple MIR replay.
        order = modes if turn else ["off", "auto", "separate", "selected", "joined"]
        cached = [mode for mode in order if mode not in ("off", "auto")]
        for mode in cached:
            if (work / mode).exists():
                shutil.rmtree(work / mode)
        results = {}
        cold = {mode: measure("first", mode, answers[turn], count + 1 if mode in cached else 0) for mode in order}
        for mode in reversed(cached):
            measure("warm", mode, answers[turn], 0)
        with open(path, "r+b") as text:
            text.seek(offset)
            text.write(str(20001 + turn).encode())
        results = {}
        edited = {mode: measure("edit", mode, answers[turn + 1], int(mode in cached)) for mode in reversed(order)}
        if turn:
            for kind, group in (("first", cold), ("edit", edited)):
                for mode in cached:
                    ratios[kind, mode].append(group[mode][0] / group["off"][0])
            modes.append(modes.pop(0))
        print(f"turn {turn} first {cold}, edit {edited}", flush=True)
    for (kind, mode), values in samples.items():
        medians = [statistics.median(series) for series in zip(*values, strict=True)]
        print(f"{kind} {mode} (wall ms, CPU ms, max MiB) medians {medians}, samples {values}", flush=True)
    for (kind, mode), values in ratios.items():
        print(
            f"paired wall ratio {kind} {mode}/off median {statistics.median(values):.4f}, "
            f"samples {[round(it, 4) for it in values]}",
            flush=True,
        )
    expected = f"{answers[rounds + 1]}\n".encode()
    # An untimed repeat asks for every note, independently of the trial's own counts.
    _, oracle = run([*command, "--notes"], work, "off", expected, 0)
    _, selected = run([*command, "--notes"], work, "selected", expected, 0)
    if selected != oracle or selected[0] != results["oracle"][0]:
        raise ValueError("--notes disagrees on diagnostics or changes the program")
    _, (digest, notes) = run(command, work, "selected", expected, 0, tally=True)
    if digest != results["oracle"][0] or "trial selected" not in notes:
        raise ValueError(f"the instrumented run disagrees with the ordinary one\n{notes}")
    print(notes, flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "--prepare":
        prepare(Path(sys.argv[2]), int(sys.argv[3]), bool(int(sys.argv[4])))
    elif sys.argv[-1] == "counts":
        counts(Path(sys.argv[1]).absolute() / "counts", Path(os.environ["RATTLE"]).absolute())
    else:
        compiler = Path(os.environ["RATTLE"]).absolute()
        print(f"compiler SHA-256 {sha256(compiler)}, clock {time.get_clock_info('monotonic')}", flush=True)
        if Path("/proc/cpuinfo").exists():
            model = [line for line in Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("model name")]
            print(f"CPU {model[:1]}, {os.cpu_count()} logical processors", flush=True)
        for sparse in (False, True):
            trial(Path(sys.argv[1]).absolute() / str(sparse), compiler, *SIZES[sys.argv[-1]], sparse)
