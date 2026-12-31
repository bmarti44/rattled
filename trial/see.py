#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Stands before the compiler in variants_test, and writes down what each step said and took.

variants.sh calls it as $RATTLE. SEEN_RATTLE is the compiler, SEEN_MADE the folder with what the build made of the library,
and SEEN_OUT where the notes go: PROGRAM.jsonl with a line for each step, and PROGRAM/NUMBER.txt with all that the step wrote
to stderr. SEEN_THREADS, if it isn't empty, is how many threads each step gets in place of the script's number, and SEEN_LABEL a
name for what is measured. The step's own
stderr goes on as it is, but for the lines with times, and so does its exit status.

AnTT says when its check ends and how long it took, so the processor time that the step had used by then and at the check's
start divides it: before the check the prover makes the goals and proofs, and after it writes and links what was checked.
"""

import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

LIBRARY = ["core", "os", "access", "heap", "global", "alloc", "std"]
KEYS = ("module", "seal", "source", "content", "declarations", "kernel", "limits", "refused")


def head_of(file):
    """The first of each header line that says whether AnTT may take this file, and the tables that the module looks at."""
    head, seen = {}, {}
    with open(file, "rb") as lines:
        for line in lines:
            if not line.startswith(b"--@ "):
                break
            key, _, value = line[4:].decode(errors="replace").rstrip("\n").partition(" ")
            if key in ("import", "saw"):
                name, _, hashes = value.partition(" ")
                seen[f"{key} {name}"] = hashes
            elif key in KEYS:
                head.setdefault(key, value)
            elif key == "head":
                break
    return head, seen


def files_in(folder):
    """The files of checked modules, also of those with long names, but no records of single declarations."""
    return [it for it in sorted(folder.rglob("*.oantt")) if "records" not in it.relative_to(folder).parts]


def compared(folder, build):
    """For each module whether its file is the build's own, and if not, which lines of the header are different."""
    said = {}
    for file in files_in(folder):
        head, seen = head_of(file)
        row = [int(head.get("declarations", "0"))]
        earlier = build / file.relative_to(folder)
        if not earlier.exists():
            row.append("new")
        else:
            old, old_seen = head_of(earlier)
            if old["seal"] == head["seal"]:
                continue
            row += [key for key in ("kernel", "source", "limits") if old.get(key) != head.get(key)]
            row += sorted({name.split()[0] for name in seen.keys() | old_seen.keys() if seen.get(name) != old_seen.get(name)})
            row.append("other content" if old.get("content") != head.get("content") else "same content")
        if "refused" in head:
            row.append("refused")
        said[head.get("module", file.name)] = row
    return said


def used_by(process):
    """The processor seconds that this process has used so far, or None if it has ended or this system doesn't say."""
    try:
        fields = Path(f"/proc/{process}/stat").read_text(encoding="utf-8").rpartition(")")[2].split()
        return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
    except (OSError, IndexError):
        return None


def watch(process, samples, ended):
    while not ended.wait(0.05):
        if (used := used_by(process)) is not None:
            samples.append((time.monotonic(), used))


def used_at(samples, when):
    """The last sample before that, so it is at most a twentieth of a second old on a machine that keeps up."""
    return max((used for at, used in samples if at <= when), default=0.0)


def main():
    words = sys.argv[1:]
    step, output = words[0], Path(words[words.index("--output") + 1])
    crate = words[words.index("--crate-name") + 1]
    program = output.parent.parent.name
    notes = Path(os.environ["SEEN_OUT"])
    (notes / program).mkdir(parents=True, exist_ok=True)
    number = len(list((notes / program).glob("*.txt")))

    if threads := os.environ.get("SEEN_THREADS"):
        words[words.index("--threads") + 1] = threads
    env = dict(os.environ)
    if step in ("contracts", "theorem", "typing", "verdict"):
        env["RATTLED_PROOF_TIMES"] = "1"
    began = time.monotonic()
    ran = subprocess.Popen([os.environ["SEEN_RATTLE"], *words], stderr=subprocess.PIPE, env=env)
    samples, ended, checks, times, said = [], threading.Event(), [], [], []
    watcher = threading.Thread(target=watch, args=(ran.pid, samples, ended), daemon=True)
    watcher.start()
    for line in ran.stderr:
        if not re.match(rb"[a-z-]+-v1 ", line):
            said.append(line)
            continue
        times.append(line)
        if re.match(rb"antt-time-v1 \d+ check ", line):
            now, numbers = time.monotonic(), list(map(int, line.split()[3:]))
            checks.append((used_at(samples, now - numbers[1] / 1e6), used_at(samples, now), numbers))
    ended.set()
    _, status, used = os.wait4(ran.pid, 0)
    elapsed = time.monotonic() - began
    status = os.waitstatus_to_exitcode(status)

    (notes / program / f"{number:04}.txt").write_bytes(b"".join(said))
    total = used.ru_utime + used.ru_stime
    row = {
        "number": number, "label": os.environ.get("SEEN_LABEL", ""), "crate": crate, "step": step, "status": status, "elapsed": round(elapsed, 3),
        "cpu": round(total, 3), "kib": used.ru_maxrss, "samples": len(samples),
        "checks": [numbers for _, _, numbers in checks],
        "parts": {b" ".join(it.split()[1:3]).decode(): int(it.split()[3]) for it in times if it.startswith(b"rattle-time-v1 ")},
        "setup": [it.decode().split()[2:] for it in times if it.startswith(b"proof-setup-v1 ")],
    }  # fmt: skip
    if checks:
        row["divided"] = {"before": checks[0][0], "in checks": sum(it[1] - it[0] for it in checks), "after": total - checks[-1][1]}
    build = Path(os.environ["SEEN_MADE"]) / f"{crate}.{step}.cache"
    if crate in LIBRARY and step in ("contracts", "theorem"):
        cache = Path(f"{output}.cache")
        row["modules"] = len(files_in(cache))
        row["again"] = compared(cache, build)
        packs = [it.stat().st_size for it in (cache / "records").rglob("*.oantt")]
        row["packs"] = [len(packs), sum(packs)]
        row["options"] = [b for a, b in zip(words, words[1:]) if a == "--max-type-depth" or b.startswith("RattleLinuxHost=")]
    with open(notes / f"{program}.jsonl", "a", encoding="utf-8") as lines:
        lines.write(json.dumps(row) + "\n")
    sys.stderr.buffer.write(b"".join(said))
    sys.exit(status if status >= 0 else 128 - status)


if __name__ == "__main__":
    main()
