# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Collect only the five selected actions. Time four short ones with both release builds."""

import hashlib
import json
import os
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TRAIN = (
    "bazel/checked_logic.logic",
    "library/std/std.contracts",
    "library/std/std.theorem",
    "tests/programs/reports/reports.theorem",
    "tests/programs/reports/reports.verdict",
)
SAMPLE = ("compiler/base/base.theorem", "compiler/base/base.contracts", "library/os/os.theorem", "library/os/os.contracts")


def training(root, args):
    if "--output" in args:
        output = args[args.index("--output") + 1]
        for path in TRAIN:
            if output.endswith("/" + path):
                if args[0] != Path(path).suffix[1:] or args.count("--threads") != 1:
                    raise ValueError(f"unexpected command for {path}")
                dest = root / Path(path).name
                dest.mkdir()  # Fail if a second action would replace the first one's counts.
                words = args.copy()
                words[words.index("--threads") + 1] = "1"
                return words, dest / "counts.profraw"
    return args, None


def counters(root):
    files = [root / Path(path).name / "counts.profraw" for path in TRAIN]
    for path in files:
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"missing counters for {path.parent.name}")
    return files


def commands(rows):
    found = {}
    for row in rows:
        args = row.get("arguments", [])
        if "--output" not in args:
            continue
        value = args[args.index("--output") + 1]
        for path in SAMPLE:
            if value.endswith("/" + path):
                verb = Path(path).suffix[1:]
                if path in found or row["mnemonic"] != "Rattle" + verb.title():
                    raise ValueError(f"wrong or duplicate action for {path}")
                words = args[args.index(verb) :]
                if (
                    words.count("--threads") != 1
                    or words.count("--output") != 1
                    or "--no-module-files" in words
                    or "--trial" in words
                    or any(w.startswith("@") or w.endswith(".params") for w in words)
                ):
                    raise ValueError(f"incomplete action for {path}")
                env = {v["key"]: v.get("value", "") for v in row.get("environmentVariables", [])}
                found[path] = words, env
    if found.keys() != set(SAMPLE):
        raise ValueError(f"missing actions {set(SAMPLE) - found.keys()}")
    return found


def manifest(output):
    files = {}
    for item in output.parent.glob(output.name + "*"):
        for path in item.rglob("*") if item.is_dir() else [item]:
            if path.is_file():
                files[str(path.relative_to(output.parent))] = hashlib.sha256(path.read_bytes()).digest()
    if output.name not in files or not any(name.endswith(".oantt") for name in files):
        raise ValueError(f"incomplete proof for {output}")
    return files


def cpu():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime


def measure(work, repeats, pair):
    control, candidate = pair
    old, new = [commands(json.loads((work / arm / "actions.json").read_bytes())["actions"]) for arm in pair]
    if old != new:
        raise ValueError("old and new proof commands differ")
    total = dict.fromkeys(pair, 0.0)
    wins = 0
    for sweep in range(repeats):
        used_cpu = dict.fromkeys(pair, 0.0)
        for path, (words, env) in old.items():
            for arm in pair + pair[::-1]:
                root = work / arm / "base/execroot/_main"
                args = words.copy()
                index = args.index("--output") + 1
                before = root / args[index]
                with tempfile.TemporaryDirectory(dir=work) as dest:
                    after = Path(dest) / before.name
                    args[index] = str(after)
                    start, used = time.monotonic(), cpu()
                    subprocess.run([work / arm / "rattle", *args], cwd=root, env=env, check=True)
                    wall, seconds = time.monotonic() - start, cpu() - used
                    # Each build has its own stamp. Compare to its own untimed Bazel run.
                    if manifest(before) != manifest(after):
                        raise ValueError(f"{arm} changed the outputs of {path}")
                    print(sweep, path, arm, seconds, wall, flush=True)
                    used_cpu[arm] += seconds
                    total[arm] += seconds
        wins += used_cpu[candidate] < used_cpu[control]
    change = 100 * (total[candidate] / total[control] - 1)
    print(f"Measured CPU change of {candidate} against {control} {change:+.2f}%, lower in {wins}/{repeats} sweeps")
    return wins


if __name__ == "__main__":
    mode, directory, *args = sys.argv[1:]
    work = Path(directory)
    if mode == "collect":
        argv, file = training(work / "raw", args)
        if file:
            # LLVM's counters are not atomic. Use one worker on one CPU for these actions.
            os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
            os.environ["LLVM_PROFILE_FILE"] = str(file)
        compiler = work / "T/rattle"
        os.execv(compiler, [compiler, *argv])
    elif mode == "merge":
        subprocess.run([args[0], "merge", "-sparse", "-o", work / "new.profdata", *counters(work / "raw")], check=True)
    elif mode == "measure":
        measure(work, 3, args[0])
    else:
        raise SystemExit(mode)
