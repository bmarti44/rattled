# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Only for a trial. `verified mir`, which makes the MIR of the compiler, with driver/src/imports.rt as it was (old) and with the table
of starts (new). Both make the MIR of the same sources, compiled at O3 and at --baseline, alone on the machine, in the order old, new,
new, old. Then come the driver's own theorem, its tests, and the tests with a version in which the last crate wins."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RATTLE, ARMS = ROOT / "rattle", ROOT / "arms"
sys.path.insert(0, str(ROOT / "tools/ci"))
import kept_proofs
import tests

LISTED = "compiler/cli/verified/tests/listed"
CHANGED = "compiler/driver/src/imports.rt"
LEVELS = {"O3": ["-O3", "--whole-program"], "baseline": ["--baseline"]}
SPOILED = ("\n                    && *it == 0\n", "\n                    && *it < 0xffff\n")  # the last crate wins
NEW_TEST = "ids_that_start_alike_are_each_found"
OPTIONS = ["--noshow_progress", "--define=checked=run", tests.shared(), *kept_proofs.marking(RATTLE)]
TICKS = os.sysconf("SC_CLK_TCK")
bad, runs = [], []


def busy():
    """The processor seconds of everything on this machine, and those that the host took."""
    user, nice, system, _, _, irq, softirq, steal = map(int, Path("/proc/stat").read_text().split("\n")[0].split()[1:9])
    return (user + nice + system + irq + softirq) / TICKS, steal / TICKS


def timed(what, command, given, output, folder):
    """Runs it with that file as its input and another for its output. It has to succeed."""
    others, began = busy(), time.monotonic()
    with open(given, "rb") as source, open(output, "wb") as target:
        process = subprocess.Popen([str(word) for word in command], stdin=source, stdout=target, cwd=folder)
        _, status, used = os.wait4(process.pid, 0)
    seconds, now = time.monotonic() - began, busy()
    process.returncode = os.waitstatus_to_exitcode(status)
    its = {"what": what, "seconds": seconds, "processor_s": used.ru_utime + used.ru_stime, "mib": used.ru_maxrss / 1024}
    its |= {"beside_s": now[0] - others[0] - its["processor_s"], "stolen_s": now[1] - others[1], "status": process.returncode}
    its["made"] = hashlib.sha256(Path(output).read_bytes()).hexdigest()
    print(f"{what}: status {process.returncode}, {seconds:.1f} s, {its['processor_s']:.1f} processor s, {its['mib']:.0f} MiB, beside it "
          f"{its['beside_s']:.1f} s, taken by the host {its['stolen_s']:.1f} s, {Path(output).stat().st_size} bytes, {its['made'][:16]}", flush=True)
    if process.returncode:
        sys.exit(f"error: {what} failed")
    return its


def bazel(what, *words):
    began = time.monotonic()
    done = subprocess.run(["bazelisk", *words], cwd=RATTLE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print(f"\n{what}: status {done.returncode}, {time.monotonic() - began:.0f} s\n{done.stdout[-7000:]}", flush=True)
    return done


print(re.search(r"model name\s*: (.*)", Path("/proc/cpuinfo").read_text())[1], os.cpu_count(), "processors", flush=True)
if bazel("the sources", "build", *OPTIONS, "//compiler/cli/verified/tests:listed").returncode:
    sys.exit("error: there are no sources")
words = (RATTLE / "bazel-bin" / f"{LISTED}.crates").read_text().split()
paths = (RATTLE / "bazel-bin" / f"{LISTED}.paths").read_text().split()
library = ",".join(re.match("[^=]*", word)[0] for word in words if "=library/" in word)
print(len(words), "crates,", len(paths), "files. The library's:", library)
assert CHANGED in paths and len(words) > 190
for which in ("old", "new"):
    for path in paths:
        source = RATTLE / path if (RATTLE / path).exists() else RATTLE / "bazel-bin" / path
        (ARMS / which / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, ARMS / which / path)
shutil.copyfile(ROOT / "trial/imports.old.rt", ARMS / "old" / CHANGED)
assert (ARMS / "old" / CHANGED).read_bytes() != (ARMS / "new" / CHANGED).read_bytes()
subprocess.run(["bazelisk", "shutdown"], cwd=RATTLE, check=True)

for which in ("old", "new"):
    folder = ARMS / which
    with open(ARMS / f"{which}.tar", "wb") as target:
        tar = ["tar", "c", "--format=ustar", "--sort=name", "--mtime=@0", "--owner=0", "--group=0", *paths]
        subprocess.run(tar, cwd=folder, stdout=target, check=True)
    command = [RATTLE / "build/rattle", "build", "--unproved", "--unchecked", "--threads", "4", "--library-crates", library]
    subprocess.run([*command, "--crate-name", "verified", "--output", folder / "start", *words], cwd=folder, check=True)
    timed(f"{which}: its own MIR", [folder / "start", "mir", "--threads", "8", "--library-crates", library, *words], ARMS / f"{which}.tar", folder / "mir", folder)
    for level, options in LEVELS.items():
        timed(f"{which}: compiled at {level}", [folder / "start", "compile", "--threads", "8", "--unproved", *options], folder / "mir", folder / level, folder)
        (folder / level).chmod(0o755)

left = subprocess.run(["pgrep", "-fl", "bazel|java|rattle/|antt"], capture_output=True, text=True).stdout
print("still there:", left or "nothing", flush=True)
for level in LEVELS:
    for which in ("old", "new", "new", "old"):
        command = [ARMS / which / level, "mir", "--threads", "8", "--library-crates", library, *words]
        runs.append(timed(f"{level}, {which}", command, ARMS / "old.tar", ARMS / "made", ARMS) | {"level": level, "which": which})
        (ROOT / "runs.json").write_text(json.dumps(runs))
if len({it["made"] for it in runs}) != 1:
    bad.append("the MIR isn't the same")
print()
for level in LEVELS:
    for key in ("seconds", "processor_s", "mib"):
        old, new = ([round(it[key], 1) for it in runs if (it["level"], it["which"]) == (level, which)] for which in ("old", "new"))
        clear = "each new one is less than each old one" if max(new) < min(old) else "NOT each new one is less than each old one"
        print(f"{level}, {key}: old {old}, new {new}, {sum(new) / sum(old) - 1:+.1%}, {clear}")

if bazel("the driver's own theorem", "build", *OPTIONS, "--output_groups=crate_theorem", "//compiler/driver:driver").returncode:
    bad.append("the driver has no theorem")
checks = ["test", *OPTIONS, "--test_output=all", "//compiler/driver/tests:driver_tests_run"]
done = bazel("the driver's tests", *checks)
if done.returncode or not re.search(rf"ok +\S*{NEW_TEST}", done.stdout):
    bad.append("the driver's tests fail, or the new one didn't run")
text = (RATTLE / CHANGED).read_text(encoding="utf-8")
assert text.count(SPOILED[0]) == 1
(RATTLE / CHANGED).write_text(text.replace(*SPOILED), encoding="utf-8")
done = bazel("the same tests, if the last crate wins", *checks)
if not (done.returncode and re.search(rf"FAILED +\S*{NEW_TEST}", done.stdout)):
    bad.append("the new test doesn't notice that the last crate wins")
print("\n".join(bad) or "all is as it has to be")
sys.exit(bool(bad))
