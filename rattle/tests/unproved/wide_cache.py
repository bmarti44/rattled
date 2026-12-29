#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Trial only. Run this exclusive target by itself with --jobs=1 --local_test_jobs=1 --test_output=all.

Use one executable, one cache, one graph, and alternating pair order. All durations include compiler startup
except the interval the compiler reports for opening the source crates and their cached inputs.
"""

import hashlib
import os
import re
import resource
import statistics
import subprocess
import sys
import time
from pathlib import Path


def cpu_ms():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return 1000 * (usage.ru_utime + usage.ru_stime)


def startup(compiler):
    times = []
    for _ in range(11):
        start = time.perf_counter_ns()
        subprocess.run([compiler, "--help"], check=True, stdout=subprocess.DEVNULL)
        times.append(round((time.perf_counter_ns() - start) / 1e6, 3))
    print(f"--help startup in ms, median {statistics.median(times)}, samples {times}", flush=True)


def check(width, work, compiler, core):
    work.mkdir(parents=True)
    env = {**os.environ, "HOME": str(work)}
    for key in ("XDG_CACHE_HOME", "XDG_STATE_HOME"):
        env.pop(key, None)
    command = [compiler, "build", "--unproved", "--threads", "4", "--crate-name", "app", "--output", "program"]
    command.append(f"core={core}.rti")

    def source(name, body, *below):
        (work / f"{name}.rt").write_text("#![allow(unproved_code)]\n" + body + "\n")
        command.append(",".join([f"{name}={name}.rt", "core", *below]))

    source("low", "#[inline] pub fn value() -> u8 { 6 }")
    # Only two of the siblings depend on low. They come in the reverse of their name order.
    source("west", "pub fn value() -> u8 { low::value() }", "low")
    for number in range(width):
        source(f"s{number}", "pub fn value() -> u8 { 4 }")
    source("east", "pub fn value() -> u8 { low::value() }", "low")
    source("mid", "pub fn value() -> u8 { east::value() + west::value() }", "east", "west")
    source("app", "fn main() -> u8 { mid::value() }", "mid")

    def build(mode):
        env["RATTLE_TRIAL_LOOKUP"] = mode
        cpu = cpu_ms()
        start = time.perf_counter_ns()
        done = subprocess.run([*command, "--disk-cache=on"], cwd=work, env=env, stderr=subprocess.PIPE, text=True)
        elapsed = (time.perf_counter_ns() - start) / 1e6
        cpu = cpu_ms() - cpu
        method = "scan" if mode == "scan" else "index"
        match = re.findall(rf"^note: trial {method} lookup (\d+) us$", done.stderr, re.MULTILINE)
        if done.returncode or len(match) != 1 or "this build ran" in done.stderr:
            raise RuntimeError(done.stderr)
        lookup = int(match[0]) / 1000
        if not 0 < lookup <= elapsed or cpu <= 0:
            raise ValueError(f"invalid clocks, elapsed {elapsed}, lookup {lookup}, cpu {cpu}")
        return tuple(round(value, 3) for value in (elapsed, cpu, lookup))

    def lists():
        return {path: path.read_bytes()[:16] for path in work.glob(".cache/rattled/crates/*/list")}

    build("check")  # compares all positions, including their order, before warming the cache
    before = lists()
    first = (work / "program").read_bytes()
    if len(before) != width + 5 or subprocess.run([work / "program"]).returncode != 12:
        raise ValueError("the first build missed a crate or gave another answer")
    modes = ["scan", "index"]
    samples = {mode: [] for mode in modes}
    for step in range(14):
        for mode in modes:
            times = build(mode)
            if step >= 2:
                samples[mode].append(times)
            if first != (work / "program").read_bytes():
                raise ValueError(f"{mode} changed the program bytes")
        modes.reverse()
    if lists() != before:
        raise ValueError("a cache hit changed the files")
    for mode, values in samples.items():
        middle = [round(statistics.median(column), 3) for column in zip(*values, strict=True)]
        print(f"{width} siblings, {mode}, ms (wall, CPU, lookup), medians {middle}, samples {values}", flush=True)
    ratios = []
    for scan, index in zip(samples["scan"], samples["index"], strict=True):
        ratios.append([new / old for new, old in zip(index, scan, strict=True)])
    middle = [round(statistics.median(column), 4) for column in zip(*ratios, strict=True)]
    print(f"{width} siblings, median paired index/scan ratios (wall, CPU, lookup) {middle}", flush=True)
    (work / "low.rt").write_text("#![allow(unproved_code)]\n#[inline] pub fn value() -> u8 { 7 }\n")
    build("index")
    after = lists()
    changed = [path.read_bytes() for path, stem in after.items() if before.get(path) != stem]
    branch = (b"low.rt", b"west.rt", b"east.rt", b"mid.rt", b"app.rt")
    if after.keys() != before.keys() or len(changed) != 5 or not all(any(name in data for data in changed) for name in branch):
        raise ValueError("the edit should change only low and the four crates above it")
    if subprocess.run([work / "program"]).returncode != 14:
        raise ValueError("the build missed the edit to the shared dependency")
    edited = (work / "program").read_bytes()
    build("scan")
    if lists() != after or edited != (work / "program").read_bytes():
        raise ValueError("the reference did not reuse the candidate's edited graph")


if __name__ == "__main__":
    compiler = Path(os.environ["RATTLE"]).absolute()
    clock = time.get_clock_info("perf_counter")
    print(f"compiler SHA-256 {hashlib.sha256(compiler.read_bytes()).hexdigest()}, clock {clock}", flush=True)
    if not clock.monotonic or clock.adjustable or clock.resolution > 1e-6:
        raise ValueError("the clock is unsuitable")
    startup(compiler)
    for width in (32, 512, 1536, 3072):
        check(
            width,
            Path(sys.argv[1]).absolute() / str(width),
            compiler,
            Path(__file__).absolute().parents[2] / "library/core/core",
        )
    startup(compiler)
