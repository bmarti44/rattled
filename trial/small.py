#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The proof steps of tiny crates, as Bazel runs them, again and by themselves.

    small.py plan GRAPH ROOT PLAN              takes each step's command and environment from what `bazelisk aquery` says
    small.py run PLAN WORK OUT TURNS STEP... [--label=WORD]   runs each step in turn, TURNS times, and adds a line for each run to OUT
    small.py again PLAN WORK OUT TURNS STEP    the same for one step, for `perf` to watch
    small.py keep PLAN WORK STEP [OTHER]       gives a step the folder of checked files that Bazel's own run of it left, or of OTHER
    small.py drop WORK STEP                    takes it away again
    small.py program PLAN                      the compiler's own file, which all steps have to share
    small.py table OUT > TABLE                 the medians

A step is called `theorem over_core`, after what it does and its crate, or a tiny crate's package. It runs in Bazel's own folder, reads the files that Bazel
made for it, and writes into a new folder of ours. Only `keep` gives a step something that an earlier run checked.
"""
import collections
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROW = re.compile(r"^rattle-time-v1 (?:\d+ )?\S+ (\w+)\.([\w-]+) (\d+)$", re.M)
CHECK = re.compile(r"^antt-time-v1 \d+ check (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)$", re.M)
DEAREST = re.compile(r"^antt-time-v1 \d+ (module|declaration) (\d+) (\d+) (\d+) (\d+) (\S+) (\S+)$", re.M)


def plan(graph, root, out):
    graph = json.loads(Path(graph).read_text())
    labels = {it["id"]: it["label"] for it in graph["targets"]}
    steps = {}
    for it in graph["actions"]:
        package, _, name = labels[it["targetId"]].removeprefix("@@").removeprefix("//").partition(":")
        step = it["mnemonic"].removeprefix("Rattle").lower()
        words = it["arguments"]
        at = [i for i, word in enumerate(words) if word == "--output"]
        if len(at) != 1 or words[1] != step or "--untracked" not in words and step not in ("typing", "verdict"):
            raise SystemExit(f"error: a step of an unknown form: {words[:12]}")
        key = f"{step} {Path(package).name if name == 'tiny' else name}"
        if key in steps:
            raise SystemExit(f"error: two steps are called {key}")
        env = {pair["key"]: pair["value"] for pair in it.get("environmentVariables", [])}
        steps[key] = dict(name=name, root=root, words=words, output=at[0] + 1, env=env)
    Path(out).write_text(json.dumps(steps, indent=1))
    for key, it in sorted(steps.items()):
        print(f"{key}: {len(it['words'])} words, {sum(word == '--contracts' for word in it['words'])} contracts, environment {sorted(it['env'])}")


def counters(process):
    """What a process that has ended has read and written, before it is reaped."""
    try:
        lines = Path(f"/proc/{process}/io").read_text().splitlines()
        return {key: int(value) for key, value in (line.split(": ") for line in lines)}
    except (OSError, ValueError):
        return {}


def remove(folder):
    for path, folders, _ in os.walk(folder):
        os.chmod(path, 0o700)
    shutil.rmtree(folder, ignore_errors=True)


def once(steps, work, key, turn):
    it = steps[key]
    folder, kept = Path(work, "run"), Path(work, "kept", key.replace(" ", "-"))
    remove(folder)
    folder.mkdir(parents=True)
    words = list(it["words"])
    to = (kept if kept.exists() else folder) / Path(words[it["output"]]).name
    words[it["output"]] = str(to)
    with open(folder / "log", "wb") as log:
        began = time.monotonic()
        child = subprocess.Popen(words, cwd=it["root"], env=it["env"], stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
        clock, io = time.monotonic() - began, counters(child.pid)
        _, status, used = os.wait4(child.pid, 0)
        child.returncode = os.waitstatus_to_exitcode(status)
    text = (folder / "log").read_text(errors="replace")
    if child.returncode:
        print(text[-3000:], file=sys.stderr)
        raise SystemExit(f"error: {key} ended with {child.returncode}")
    row = dict(step=key, turn=turn, kept=kept.exists(), clock=round(clock, 4), user=round(used.ru_utime, 4), system=round(used.ru_stime, 4),
               minor=used.ru_minflt, major=used.ru_majflt, peak_mib=used.ru_maxrss // 1024, waits=used.ru_nvcsw, pushed_out=used.ru_nivcsw,
               read=io.get("rchar"), reads=io.get("syscr"), written=io.get("wchar"), writes=io.get("syscw"),
               phases={f"{step}.{phase}": int(n) for step, phase, n in ROW.findall(text)})
    check = CHECK.findall(text)
    if len(check) == 1:
        row.update(zip(("workers", "check_us", "declarations", "reused", "elaborator_us", "kernel_us"), map(int, check[0])))
    # (the eight dearest modules and the eight dearest declarations: how many, reused, elaborator and kernel in microseconds)
    row["dearest"] = [[kind, module, name, *map(int, numbers)] for kind, *numbers, module, name in DEAREST.findall(text)]
    remove(folder)
    return row


def run(plan, work, out, turns, *keys, label="alone"):
    if keys[-1].startswith("--label="):
        keys, label = keys[:-1], keys[-1].partition("=")[2]
    steps = json.loads(Path(plan).read_text())
    with open(out, "a") as file:
        for turn in range(int(turns)):
            # (every other turn backwards, so that no step always follows the same one)
            for key in keys if turn % 2 == 0 else keys[::-1]:
                file.write(json.dumps(once(steps, work, key, turn) | {"label": label}) + "\n")
                file.flush()


def drop(work, key):
    remove(Path(work, "kept", key.replace(" ", "-")))


def keep(plan, work, key, other=None):
    steps = json.loads(Path(plan).read_text())
    it, giver = steps[key], steps[other or key]
    output, source = (step["words"][step["output"]] for step in (it, giver))
    kept = Path(work, "kept", key.replace(" ", "-"))
    remove(kept)
    kept.mkdir(parents=True)
    copy = kept / (Path(output).name + ".cache")
    shutil.copytree(Path(giver["root"], source + ".cache"), copy)
    count = size = 0
    for path, _, files in os.walk(copy):
        os.chmod(path, 0o700)
        for name in files:
            os.chmod(Path(path, name), 0o600)
            count, size = count + 1, size + Path(path, name).stat().st_size
    if not count:
        raise SystemExit(f"error: Bazel's run of {key} left no checked file")
    print(f"{key} gets {count} files of {other or key}, {size / 1e6:.0f} MB")


def program(plan):
    found = {os.path.realpath(Path(it["root"], it["words"][0])) for it in json.loads(Path(plan).read_text()).values()}
    if len(found) != 1 or not os.access(*found, os.X_OK):
        raise SystemExit(f"error: not one compiler: {sorted(found)}")
    print(*found)


def table(out):
    rows = collections.defaultdict(list)
    for line in Path(out).read_text().splitlines():
        row = json.loads(line)
        rows[row["label"], row["step"], row["kept"]].append(row)
    print("medians; seconds, and MB read. `phases` is by the clock, `check` too.")
    print(f"{'':28}{'runs':>5}{'clock':>7}{'user':>7}{'system':>7}{'phases':>7}{'check':>7}{'in decl':>8}{'decl':>7}{'faults':>8}{'major':>6}{'MB':>7}{'reads':>8}{'MiB':>6}")
    for (label, step, kept), them in sorted(rows.items()):
        def middle(get):
            found = [value for value in map(get, them) if value is not None]
            return statistics.median(found) if found else 0
        name = f"{label} {step}{' kept' if kept else ''}"
        inside = middle(lambda r: (r.get("elaborator_us", 0) + r.get("kernel_us", 0)) / 1e6)
        print(f"{name:28}{len(them):5}{middle(lambda r: r['clock']):7.2f}{middle(lambda r: r['user']):7.2f}{middle(lambda r: r['system']):7.2f}"
              f"{middle(lambda r: sum(r['phases'].values()) / 1e6):7.2f}{middle(lambda r: r.get('check_us', 0) / 1e6):7.2f}{inside:8.2f}"
              f"{middle(lambda r: r.get('declarations', 0)):7.0f}{middle(lambda r: r['minor']):8.0f}{middle(lambda r: r['major']):6.0f}"
              f"{middle(lambda r: r['read'] and r['read'] / 1e6):7.0f}{middle(lambda r: r['reads']):8.0f}{middle(lambda r: r['peak_mib']):6.0f}")
        phases = {phase: middle(lambda r: r["phases"].get(phase, 0) / 1e6) for phase in them[0]["phases"]}
        print("      " + ", ".join(f"{phase} {n:.2f}" for phase, n in sorted(phases.items(), key=lambda it: -it[1]) if n >= .005))


if __name__ == "__main__":
    command, *args = sys.argv[1:]
    if command == "again":
        run(*args, label="sampled")
    else:
        {"plan": plan, "run": run, "keep": keep, "drop": drop, "program": program, "table": table}[command](*args)
