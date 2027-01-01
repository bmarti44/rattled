#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""once.py STEP FOLDER OUT PROGRAM AFTER: starts the real step with the library and ends it by SIGSEGV after AFTER seconds, as the crash on main
came after 33. It has to end by that signal, and the library has to keep all. The file is deleted then. The last line begins with ONCE."""
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import known  # noqa: E402
from limited import look  # noqa: E402

step, cwd, out, program, after = sys.argv[1:]
folder = Path(out).resolve() / "once"
shutil.rmtree(folder, ignore_errors=True)
words = [it.decode() for it in Path(step).read_bytes().split(b"\0")]
output, core = folder / Path(words[words.index("--output") + 1]).name, folder / "core"
(folder / f"{output.name}.cache").mkdir(parents=True)
words[0], words[words.index("--output") + 1], words[words.index("--threads") + 1] = program, str(output), "3"
env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": os.environ["HOME"], "DYLD_INSERT_LIBRARIES": str(folder.parent / "keep.dylib"), "KEEP_AT": str(core)}
with open(folder / "log", "wb") as log:
    started = subprocess.Popen(words, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    time.sleep(float(after))
    runs = started.poll() is None
    began = time.time()
    if runs:
        started.send_signal(signal.SIGSEGV)
    try:
        status = started.wait(240)
    except subprocess.TimeoutExpired:
        look(started.pid)
        started.kill()
        started.wait()
        status = "HANGS"
took = time.time() - began
wrong = [] if runs else ["the step had ended before the signal"]
wrong += [] if status == -signal.SIGSEGV else [f"status {status}, not {-signal.SIGSEGV}"]
size = core.stat().st_size if core.exists() else 0
if not size:
    wrong.append("no file was kept")
else:
    with open(core, "rb") as file:
        head = file.read(4 << 20).partition(b"\nmemory\n")[0].decode(errors="replace").splitlines()
    threads, images = (sum(line.startswith(it) for line in head) for it in ("other pc ", "image "))
    vectors = sum(len(known.vectors(line)) == 32 for line in head if line.startswith(("crashed-vectors ", "other-vectors ")))
    wrong += [] if known.ends(core) else ["the file has no end"]
    wrong += [] if threads and vectors == threads + 1 else [f"{threads} other threads, but vector registers of {vectors}"]
    wrong += [] if images > 3 else [f"{images} images"]
    print(f"kept: {threads} other threads, {images} images, the address is {known.ends(core)}")
if wrong:
    print((folder / "log").read_bytes()[-4000:].decode(errors="replace"))
shutil.rmtree(folder)
print(f"ONCE {'RED: ' + '; '.join(wrong) if wrong else 'green'}: after {after} s, {size / 2**30:.2f} GiB kept in {took:.1f} s", flush=True)
sys.exit(bool(wrong))
