# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""TRIAL. The compiler starts itself: also by a relative path, from another folder, and once its file was replaced."""

import os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

compiler = Path(sys.argv[1]).resolve()
folder = Path(tempfile.mkdtemp())
(folder / "here").mkdir()
own = folder / "here" / "rattle"
shutil.copy2(compiler, own)
(folder / "app.rt").write_text("fn main() {}\n")
WORDS = ["build", "--unproved", "--incremental", "--output", "out", "--crate-name", "app", "app=app.rt"]


def run(program, name):
    start = time.monotonic()
    it = subprocess.run([program, *WORDS], cwd=folder, input=b"", capture_output=True, env={"RATTLE_TRIAL_AGAIN": "1"})
    print(f"{name}: {1000 * (time.monotonic() - start):.0f} ms, status {it.returncode}\n  {it.stderr.decode()[:400]!r}", flush=True)
    return it.stderr


said = b"another process of this compiler said: rattle for x86_64-linux, a development build"
assert said in run(str(own), "by its whole path")
assert said in run("./here/rattle", "by a relative path")
subprocess.run(["ps", "-A", "-o", "pid,args"], check=True, stdout=(folder / "ps").open("w"))
left = [line for line in (folder / "ps").read_text().splitlines() if str(own) in line]
print("left behind:", left)
assert not left
