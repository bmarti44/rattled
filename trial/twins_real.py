#!/usr/bin/env python3
"""TRIAL. One verdict step for a program and its variants against a step for each, with the commit's own compiler.

    twins_real.py ONE FOUR    ONE is how many programs with only a .baseline to take, and FOUR how many with all three variants

Bazel builds the programs both ways first. Then this runs the verdict steps' own commands by hand, with 4 threads, and compares
the executables byte for byte. First one program at a time, three rounds in turn, then as many at once as there are processors.
"""

import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RATTLE = ROOT / "rattle"
sys.path.insert(0, str(ROOT / "tools/ci"))
import twins  # noqa: E402

ROUNDS = 3


def bazel(*words, quiet=True):
    return subprocess.run(["bazelisk", *words], cwd=RATTLE, check=True, stdout=subprocess.PIPE if quiet else None, text=True).stdout


def commands(define, labels):
    """Each verdict step's words and environment, by its first output's name in bazel-out."""
    query = f'mnemonic("RattleVerdict", set({" ".join(labels)}))'
    said = json.loads(bazel("aquery", "--noshow_progress", f"--define=twins={define}", "--output=jsonproto", query))
    found = {}
    for action in said["actions"]:
        words = action["arguments"]
        if any(it.startswith("@") for it in words):
            sys.exit(f"the words are in a file: {words}")
        env = {it["key"]: it["value"] for it in action.get("environmentVariables", [])}
        found[words[words.index("--output") + 1]] = (words, env)
    return found


def run(root, words, env):
    """Runs a step into a folder of its own, and returns what it used and its executables' hashes, by their names."""
    folder = Path(tempfile.mkdtemp(prefix="twins-"))
    words, outputs = list(words), []
    for at, word in enumerate(words):
        if word == "--output":
            outputs.append(Path(words[at + 1]).name)
            words[at + 1] = str(folder / outputs[-1])
        elif word == "--threads":
            words[at + 1] = "4"
    began = time.perf_counter()
    with (folder / "said").open("w") as said:
        process = subprocess.Popen(words, cwd=root, env=env, stdout=subprocess.DEVNULL, stderr=said)
        _, status, used = os.wait4(process.pid, 0)
    seconds = time.perf_counter() - began
    process.returncode = os.waitstatus_to_exitcode(status)
    if process.returncode:
        sys.exit(f"status {process.returncode}: {(folder / 'said').read_text()[-3000:]}")
    made = {it: hashlib.sha256((folder / it).read_bytes()).hexdigest() for it in outputs}
    shutil.rmtree(folder)
    return {"seconds": seconds, "processor": used.ru_utime + used.ru_stime, "mib": used.ru_maxrss / 1024, "made": made}


def summed(steps):
    return {
        "seconds": sum(it["seconds"] for it in steps),
        "processor": sum(it["processor"] for it in steps),
        "mib": max(it["mib"] for it in steps),
        "made": {name: sha for it in steps for name, sha in it["made"].items()},
    }


def report(title, pairs):
    for what in ("processor", "seconds"):
        before, after = sum(it["apart"][what] for it in pairs), sum(it["together"][what] for it in pairs)
        print(f"{title}: {before:.1f} -> {after:.1f} {what}, {100 * (1 - after / before):.1f}% less", flush=True)
    most = {way: max(it[way]["mib"] for it in pairs) for way in ("apart", "together")}
    print(f"{title}: at most {most['apart']:.0f} MiB for a step apart, {most['together']:.0f} MiB for a shared one", flush=True)


def main(one, four):
    query = "attr(twins, '[a-z]', kind('^_binary rule$', //tests/...))"
    found = twins.programs(bazel("query", "--noshow_progress", "--output=streamed_jsonproto", query).splitlines())
    order = sorted(found, key=lambda it: hashlib.sha256(it.encode()).digest())
    chosen = [it for it in order if len(found[it]) == 1][:one] + [it for it in order if len(found[it]) == 3][:four]
    if len(chosen) != one + four:
        sys.exit(f"only {len(chosen)} programs")
    files = {it: twins.files_of(it, found[it]) for it in chosen}
    every = [f"//{path.parent}:{path.name}" for own in files.values() for path in own.values()]
    for define in ("apart", "together"):
        kept = ["--define=checked=keep"] if (RATTLE / "build/checked").exists() else []
        bazel("build", "--noshow_progress", "--norun_validations", f"--define=twins={define}", *kept, *every, quiet=False)
    ways = {define: commands(define, every) for define in ("apart", "together")}
    print({define: len(steps) for define, steps in ways.items()}, "verdict steps")
    root = Path(bazel("info", "execution_root").strip())

    steps = {}
    for label, own in files.items():
        names = [f"/{path}.verdict" for path in own.values()]
        apart = [next(it for out, it in ways["apart"].items() if out.endswith(name)) for name in names]
        together = [it for out, it in ways["together"].items() if any(out.endswith(name) for name in names)]
        if len(together) != 1 or together[0][0].count("--each") != len(names):
            sys.exit(f"{label}: {len(together)} shared steps")
        steps[label] = {"apart": apart, "together": together}

    def measure(label, define):
        return summed([run(root, *it) for it in steps[label][define]])

    kept, wrong = {}, []
    for label in chosen:
        rounds = []
        for number in range(ROUNDS):
            turns = ("apart", "together") if number % 2 == 0 else ("together", "apart")
            rounds.append({define: measure(label, define) for define in turns})
        wrong += [label for it in rounds if it["apart"]["made"] != it["together"]["made"]]
        kept[label] = {
            define: {what: statistics.median(it[define][what] for it in rounds) for what in ("seconds", "processor", "mib")}
            for define in ("apart", "together")
        }
        row = kept[label]
        print(
            f"{label} ({len(files[label])}): "
            + "; ".join(f"{it} {row[it]['processor']:.2f} s of processor, {row[it]['seconds']:.2f} s, {row[it]['mib']:.0f} MiB" for it in row)
            + f"; {len(set(rounds[0]['apart']['made'].values()))} different executables",
            flush=True,
        )

    many = os.cpu_count()
    busy = {label: {} for label in chosen}
    for define in ("apart", "together"):
        with ThreadPoolExecutor(many) as pool:
            jobs = {label: [pool.submit(run, root, *it) for it in steps[label][define]] for label in chosen}
            for label, own in jobs.items():
                busy[label][define] = summed([it.result() for it in own])
    wrong += [label for label, it in busy.items() if it["apart"]["made"] != it["together"]["made"]]

    groups = {"with a .baseline": chosen[:one], "with all four": chosen[one:]}
    for name, labels in groups.items():
        report(f"{name}, alone", [kept[it] for it in labels])
        report(f"{name}, {many} at once", [busy[it] for it in labels])
    Path("twins-real.json").write_text(json.dumps({"alone": kept, "busy": busy}))
    print("ERROR: other bytes for", sorted(set(wrong))) if wrong else print("every executable has the same bytes both ways")
    return 1 if wrong else 0


sys.exit(main(int(sys.argv[1]), int(sys.argv[2])))
