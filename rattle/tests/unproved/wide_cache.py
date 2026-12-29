#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Check which crates see an edit in a wide graph and time a build that takes them all from the cache."""

import os
import statistics
import subprocess
import sys
import time
from pathlib import Path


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

    def build(mode="on"):
        start = time.monotonic_ns()
        done = subprocess.run([*command, "--disk-cache=" + mode], cwd=work, env=env, stderr=subprocess.PIPE, text=True)
        elapsed = (time.monotonic_ns() - start) / 1e6
        if done.returncode or "this build ran" in done.stderr:
            raise RuntimeError(done.stderr)
        return elapsed

    def compare():
        current = (work / "program").read_bytes()
        build("off")
        if current != (work / "program").read_bytes():
            raise ValueError("the cache changed the program")

    def lists():
        return {path: path.read_bytes()[:16] for path in work.glob(".cache/rattled/crates/*/list")}

    cold = build()
    before = lists()
    first = (work / "program").read_bytes()
    if len(before) != width + 5 or subprocess.run([work / "program"]).returncode != 12:
        raise ValueError("the first build missed a crate or gave another answer")
    compare()
    warm = []
    for _ in range(7):
        warm.append(build())
        if lists() != before or first != (work / "program").read_bytes():
            raise ValueError("a cache hit changed the files or the program")
    (work / "low.rt").write_text("#![allow(unproved_code)]\n#[inline] pub fn value() -> u8 { 7 }\n")
    edited = build()
    after = lists()
    changed = [path.read_bytes() for path, stem in after.items() if before.get(path) != stem]
    if after.keys() != before.keys() or len(changed) != 1 or b"low.rt" not in changed[0]:
        raise ValueError("only the MIR of low changed")
    if subprocess.run([work / "program"]).returncode != 14:
        raise ValueError("the build missed the edit to the shared dependency")
    compare()
    # A change visible in the interface must still reach every crate above it.
    before = after
    (work / "low.rt").write_text("#![allow(unproved_code)]\n#[inline] pub fn value() -> u8 { 8 }\npub fn new() {}\n")
    build()
    after = lists()
    changed = [path.read_bytes() for path, stem in after.items() if before.get(path) != stem]
    branch = (b"low.rt", b"west.rt", b"east.rt", b"mid.rt", b"app.rt")
    if after.keys() != before.keys() or len(changed) != 5 or not all(any(name in data for data in changed) for name in branch):
        raise ValueError("the edit should change only low and the four crates above it")
    if subprocess.run([work / "program"]).returncode != 16:
        raise ValueError("the build missed the interface change")
    compare()
    print(
        f"{width} independent crates, in ms, cold {cold:.1f}, edited {edited:.1f}, "
        f"warm median {statistics.median(warm):.1f}, samples {warm}"
    )


if __name__ == "__main__":
    for width in (32, 512, 1536):
        check(
            width,
            Path(sys.argv[1]).absolute() / str(width),
            Path(os.environ["RATTLE"]).absolute(),
            Path(__file__).absolute().parents[2] / "library/core/core",
        )
