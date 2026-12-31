#!/usr/bin/env python3
"""quick.py FILES WORK RATTLE..: how soon a session that watches answers an edit of a file that wasn't edited lately, and
which share of a processor it takes while nobody edits. For each compiler, in turn, twice.
The folder `core` beside each has its core."""

import os
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

files, work, rattles = int(sys.argv[1]), Path(sys.argv[2]).absolute(), [Path(it).absolute() for it in sys.argv[3:]]


def spent(process):
    fields = Path(f"/proc/{process}/stat").read_text().rsplit(")", 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")


def put(number, value):
    Path("new").write_text(f"pub fn get() -> u8 {{ {value} }}\n")
    os.replace("new", f"f{number}.rs")


for rattle in rattles * 2:
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    os.chdir(work)
    for number in range(files):
        put(number, 1)
    names = "".join(f"mod f{number};\n" for number in range(files))
    Path("app.rt").write_text(f"#![allow(unproved_code)]\n{names}fn main() -> u8 {{ f0::get() }}\n")
    time.sleep(4)
    session = subprocess.Popen(
        [rattle, "build", "--unproved", "--threads=4", "--watch", "--disk-cache=off", "--crate-name", "app"]
        + ["--output", "out", f"core={rattle.parent}/core/core.rti", "app=app.rt,core"],
        env={"HOME": str(work), "PATH": "/usr/bin:/bin"},
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    assert session.stdout.readline() == "ok\n"
    time.sleep(5)
    before, start = spent(session.pid), time.monotonic()
    time.sleep(20)
    share = (spent(session.pid) - before) / (time.monotonic() - start)
    took = []
    for turn in range(40):
        time.sleep(0.2 + turn * 0.0137)
        start = time.monotonic()
        put(turn % files, 2 + turn // files)
        assert session.stdout.readline() == "ok\n"
        took.append((time.monotonic() - start) * 1000)
    session.kill()
    session.wait()
    took.sort()
    name = rattle.parent.name
    print(f"{files} files, {name}: answer after {statistics.median(took):.1f} ms, 90% within {took[35]:.1f}, idle {share:.2%}", flush=True)
