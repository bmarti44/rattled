"""proofs.py ROUNDS_OF_SMALL ROUNDS_OF_CORE ROUNDS_OF_TYPES: times three theorem steps with each of the compilers/, in turn.

Bazel first makes the inputs with each compiler, in a folder of its own, and prints the commands. Those run again here, alone."""

import hashlib
import os
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

TOP = Path.cwd()
VARIANTS = ["plain", "elab-16", "thin-16"]
STEPS = {"small": "//trial_small:small", "core": "//library/core:core", "types": "//compiler/types:types"}
ROUNDS = dict(zip(STEPS, map(int, sys.argv[1:])))


def command(log, label):
    """The words of this crate's theorem step, its folder and its variables."""
    found = [it for it in log.split("SUBCOMMAND: # ")[1:] if it.split(" [action ", 1)[0].split()[-1] == label and "mnemonic: RattleTheorem]" in it.split("\n")[0]]
    if len(found) != 1:
        sys.exit(f"{len(found)} theorem steps of {label}")
    text = re.search(r"\n\((cd .*?)\)\n(?:#|$)", found[0], re.S)[1].replace("\\\n", " ")
    words = shlex.split(text)
    folder, rest = words[1], words[words.index("-") + 1:]
    variables = {}
    while re.match(r"[A-Za-z_]\w*=", rest[0]):
        name, _, value = rest.pop(0).partition("=")
        variables[name] = value
    return folder, variables, rest


def run(variant, folder, variables, words):
    made = Path("/tmp/again")
    shutil.rmtree(made, ignore_errors=True)
    made.mkdir()
    words = [str(TOP / "compilers" / variant), *words[1:]]
    at = words.index("--output") + 1
    words[at] = str(made / Path(words[at]).name)
    words[words.index("--threads") + 1] = "4"
    began = time.monotonic()
    done = subprocess.Popen(words, cwd=folder, env=variables, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    said = done.stdout.read()
    _, status, used = os.wait4(done.pid, 0)
    seconds = time.monotonic() - began
    if status:
        sys.exit(f"{variant}: status {status}\n{said[-3000:].decode(errors='replace')}")
    if not Path(words[at]).stat().st_size:
        sys.exit(f"{variant}: an empty theorem")
    with open(words[at], "rb") as theorem:
        digest = hashlib.file_digest(theorem, "sha256").hexdigest()
    return seconds, used.ru_utime + used.ru_stime, used.ru_maxrss / 1024, digest


logs = {}
for variant in VARIANTS:
    began = time.monotonic()
    shutil.copy(TOP / "compilers" / variant, "src/rattle/build/rattle.new")
    os.replace("src/rattle/build/rattle.new", "src/rattle/build/rattle")
    done = subprocess.run(["bazelisk", f"--output_base={TOP}/bazel/{variant}", "build", "-s", "--noshow_progress", "--norun_validations",
                           "--nocheck_visibility", "--//bazel:rattle=//:bootstrapped", *(f"//trial_small:{it}_theorem" for it in STEPS)],
                          cwd="src/rattle", capture_output=True, text=True, errors="replace", check=False)
    (TOP / f"out/bazel-{variant}.log").write_text(done.stderr)
    if done.returncode:
        sys.exit(f"{variant}: {done.stderr[-5000:]}")
    subprocess.run(["bazelisk", f"--output_base={TOP}/bazel/{variant}", "shutdown"], cwd="src/rattle", check=True, capture_output=True)
    logs[variant] = done.stderr
    print(f"{variant}: Bazel took {(time.monotonic() - began) / 60:.1f} min for the inputs and each step once", flush=True)

different = []
for step, label in STEPS.items():
    commands = {it: command(logs[it], label) for it in VARIANTS}
    numbers = {it: [] for it in VARIANTS}
    for nth in range(ROUNDS[step]):
        shift = nth % len(VARIANTS)
        for variant in VARIANTS[shift:] + VARIANTS[:shift]:
            numbers[variant].append(run(variant, *commands[variant]))
            print(f"   {step}, {variant}: {numbers[variant][-1][0]:.2f} s, processor {numbers[variant][-1][1]:.2f} s", flush=True)
    digests = {it[3] for runs in numbers.values() for it in runs}
    print(f"{step}: theorem digests {sorted(digests)}", flush=True)
    if len(digests) != 1:
        different.append(step)
    base = [statistics.median(it[at] for it in numbers["plain"]) for at in (0, 1)]
    for variant, all_of in numbers.items():
        wall, used, mib = (statistics.median(it[at] for it in all_of) for at in range(3))
        print(f"{step}, {variant}: {wall:.2f} s ({100 * (wall / base[0] - 1):+.1f}%), processor {used:.2f} s ({100 * (used / base[1] - 1):+.1f}%), "
              f"{mib:.0f} MiB, medians of {len(all_of)}", flush=True)

if different:
    sys.exit(f"Theorems differed for {different}")
