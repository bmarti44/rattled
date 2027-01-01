#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""planted.py OUT TIMES: crashes a small program in each way, TIMES times each, with and without trial/keep.c. It has to end by the same signal
both times, never with 0 and never hang, and the library has to keep all that known.py looks for. `taken` is a crash whose address is in use
again when the memory is kept, since the library is told to take it. There, trial 3's library let the program go on.
It then runs trial 3's library and crasher once, and says what those do. That makes nothing red. The last line begins with PLANTED."""
import os
import shutil
import signal
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import known  # noqa: E402
from limited import run  # noqa: E402

out, times = Path(sys.argv[1]).resolve(), int(sys.argv[2])
core, clean = out / "planted.core", {"PATH": "/usr/bin:/bin", "HOME": os.environ["HOME"]}
SIGNALS = {"no-rights": (signal.SIGBUS,), "breakpoint": (signal.SIGTRAP,), "abort": (signal.SIGABRT,)}
CASES = ["16384", "32768", "49152", "65536", "131072", "262144", "null", "no-rights", "breakpoint", "abort", "sent", "taken"]


def crash(program, kind, library=None, seconds=30):
    """Its status as the shell would show it, or 124 if it hung. `sent` gets its signal from here, as from another process."""
    core.unlink(missing_ok=True)
    env = clean | {"DYLD_INSERT_LIBRARIES": str(library), "KEEP_AT": str(core)} if library else clean
    if kind == "taken":
        env, kind = env | {"KEEP_PLANT": "1"}, "16384"
    words = [str(program), *([kind] if kind else [])]
    if kind != "sent":
        return run(seconds, " ".join(["crasher", kind or "", "with", library.stem if library else "no library"]), words, env=env)
    started = subprocess.Popen(words, env=env, stdin=subprocess.DEVNULL)
    time.sleep(2)
    started.send_signal(signal.SIGSEGV)
    try:
        return 128 - started.wait(seconds)
    except subprocess.TimeoutExpired:
        started.kill()
        started.wait()
        return 124


wrong, ends, began = [], Counter(), time.time()
for kind in CASES:
    program = out / f"sig-{kind}"  # macOS writes only so many reports for one name
    shutil.copy(out / "sig", program)
    wanted = 128 + SIGNALS.get(kind, (signal.SIGSEGV,))[0]
    alone = crash(program, kind)
    if alone != wanted:
        wrong.append(f"{kind} alone: status {alone}, not {wanted}")
    for _ in range(times):
        status = crash(program, kind, out / "keep.dylib")
        lost = known.missing(core, kind not in ("abort", "sent")) if core.exists() else ["the file"]
        if status != wanted or lost:
            wrong.append(f"{kind} with the library: status {status}, not {wanted}; not kept: {', '.join(lost) or 'nothing'}")
        if (kind.isdigit() or kind in ("null", "taken")) and core.exists():
            end = known.ends(core)
            ends[end] += 1
            if {"null": "still dead", "taken": "in use"}.get(kind, end) != end:
                wrong.append(f"{kind}: its address is {end}")
            shutil.move(core, out / "planted-example.core")

told = []
for program, library, name in (("sig-3", "keep-3", "trial 3's crasher"), ("sig", "keep-3", "the new crasher")):
    status = crash(out / program, "", out / f"{library}.dylib", 20)
    said = {124: "HANGS", 0: "GOES ON and ends with 0"}.get(status, f"ends with {status}")
    if not core.exists():
        told.append(f"{name} {said}, without a file")
        continue
    told.append(f"{name} {said}, its address {'is' if known.is_mapped(core) else 'is not'} mapped again, and its file of {core.stat().st_size} bytes "
                f"{'is complete' if known.ends(core) else 'HAS NO END'}")
core.unlink(missing_ok=True)

time.sleep(20)  # macOS writes its reports a little later
folder = Path.home() / "Library/Logs/DiagnosticReports"
seen = Counter(path.name.split("-20")[0] for path in folder.glob("sig*.ips") if path.stat().st_mtime > began)
print("macOS's own reports:", ", ".join(f"{name} {number}" for name, number in sorted(seen.items())) or "none")
for it in wrong:
    print("WRONG", it)
print("With trial 3's library:", "; ".join(told))
print(f"PLANTED {'green' if not wrong else 'RED'}: {len(CASES)} kinds of crash, {times} times each with the library, {len(wrong)} wrong; "
      f"address still dead {ends['still dead']} times, in use again {ends['in use']} times | trial 3's library: {'; '.join(told)}", flush=True)
sys.exit(bool(wrong))
