#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""tool.py COMMAND ARGUMENT...

command AQUERY STEP RESULT        the command of the one such step that Bazel lists.
argv COMMAND COMPILER OUTPUT [OPTION...]   it with another compiler and output, each word ended by a zero byte.
env COMMAND                       its variables, likewise.
watch FOLDER WORD...              runs the words, and notes twice a second what Linux says of the process and the machine.
steps FOLDER                      compares the four runs old-1, new-1, new-2 and old-2 of one theorem step.
refused OLD NEW RESULT [FEWEST]   compares what the recorders of two runs of the tests kept. It ends with 1 if anything differs.
differing RESULT                  the labels of the tests that differ.
"""
import collections
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

ORDER = ("old-1", "new-1", "new-2", "old-2")
FEWEST_REFUSED = 100  # The scripts of the tests name about 400. With fewer than this the recorder has missed most of them.


def need(ok, why):
    if not ok:
        raise SystemExit(f"error: {why}")


# ---- One step

def command(query, step, result):
    actions = [it for it in json.loads(Path(query).read_text(encoding="utf-8"))["actions"] if it["arguments"][1] == step]
    need(len(actions) == 1, f"{len(actions)} {step} steps")
    words = actions[0]["arguments"]
    need(words.count("--output") == 1 and words.count("--untracked") == 1, words[:6])
    need(not any(word.startswith("@") or word.endswith(".params") for word in words), "a word that stands for a file")
    need("--trial" not in words and "--no-module-files" not in words, "not the step of an ordinary build")
    env = {it["key"]: it.get("value", "") for it in actions[0].get("environmentVariables", [])}
    Path(result).write_text(json.dumps({"words": words, "env": env}, indent=1), encoding="utf-8")


def put(words):
    sys.stdout.write("".join(word + "\0" for word in words))


def argv(file, compiler, output, *more):
    words = json.loads(Path(file).read_text(encoding="utf-8"))["words"]
    words[0] = compiler
    words[words.index("--output") + 1] = output
    at = words.index("--untracked")  # where proofs.bzl puts the option
    put(words[:at] + list(more) + words[at:])


def env(file):
    put(f"{key}={value}" for key, value in json.loads(Path(file).read_text(encoding="utf-8"))["env"].items())


def fields(file, *names):
    try:
        text = Path(file).read_text(encoding="utf-8")
    except (OSError, ProcessLookupError):
        return None
    found = dict(re.findall(r"(?m)^(\w+):\s+(\d+)", text))
    return [int(found.get(it, 0)) for it in names]


def watch(folder, *words):
    """A line for each look: microseconds, then KiB: the process's resident memory and its swap, what the machine has
    available, and its free swap"""
    here = Path(folder)
    now = lambda: time.clock_gettime_ns(time.CLOCK_MONOTONIC) // 1000
    before = fields("/proc/meminfo", "MemAvailable", "SwapFree")
    began = now()
    with (here / "said").open("w", encoding="utf-8") as said, (here / "each").open("w", encoding="utf-8") as each:
        child = subprocess.Popen(words, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)

        def read():
            for line in child.stdout:
                said.write(f"{now()} {line.decode(errors='replace')}")

        reader = threading.Thread(target=read)
        reader.start()
        while True:
            pid, status, usage = os.wait4(child.pid, os.WNOHANG)
            if pid:
                break
            own = fields(f"/proc/{child.pid}/status", "VmRSS", "VmSwap")
            machine = fields("/proc/meminfo", "MemAvailable", "SwapFree")
            if own and machine:
                each.write(" ".join(map(str, [now(), *own, *machine])) + "\n")
            time.sleep(0.5)
        ended = now()
        reader.join()
    child.returncode = code = os.waitstatus_to_exitcode(status)
    result = {"status": code, "clock_s": round((ended - began) / 1e6, 1), "user_s": round(usage.ru_utime, 1), "system_s": round(usage.ru_stime, 1),
              "peak_kib": usage.ru_maxrss, "available_before_kib": before[0], "began": began}
    (here / "usage.json").write_text(json.dumps(result), encoding="utf-8")
    print(json.dumps(result))
    sys.exit(0 if code == 0 else 1)


def judge(old, new):
    """What four runs in the order old, new, new, old say: less or more only if both new ones are beyond both old ones"""
    says = "less" if max(new) < min(old) else "more" if min(new) > max(old) else "not resolved"
    return {"old": old, "new": new, "new_less_old": round(sum(new) / 2 - sum(old) / 2, 3), "says": says}


def steps(folder):
    runs, gib = {}, 1 << 20
    for tag in ORDER:
        here = Path(folder) / tag
        usage = json.loads((here / "usage.json").read_text(encoding="utf-8"))
        rows = [[int(it) for it in line.split()] for line in (here / "each").read_text(encoding="utf-8").splitlines()]
        need(usage["status"] == 0 and len(rows) > usage["clock_s"], (tag, usage["status"], len(rows), "looks"))
        least = min(row[3] for row in rows)
        runs[tag] = {"clock_s": usage["clock_s"], "user_s": usage["user_s"], "system_s": usage["system_s"],
                     "peak_gib": round(usage["peak_kib"] / gib, 3), "least_available_gib": round(least / gib, 3),
                     "taken_from_the_machine_gib": round((usage["available_before_kib"] - least) / gib, 3),
                     "most_swapped_gib": round(max(row[2] for row in rows) / gib, 3)}
    found = {key: judge([runs["old-1"][key], runs["old-2"][key]], [runs["new-1"][key], runs["new-2"][key]]) for key in runs["old-1"]}
    for key, it in found.items():
        print(f"{key:28} old {it['old'][0]:8} {it['old'][1]:8}   new {it['new'][0]:8} {it['new'][1]:8}   {it['new_less_old']:+8} {it['says']}")
    (Path(folder) / "compared.json").write_text(json.dumps(found, indent=1), encoding="utf-8")


# ---- What refused steps print

def plain(data):
    """Bazel numbers its sandboxes, and a test may name a folder by chance. Nothing else may differ."""
    data = re.sub(rb"/sandbox/([a-z-]+)/\d+/", rb"/sandbox/\1/N/", data)
    return re.sub(rb"/tmp\.[A-Za-z0-9]{6,10}\b", b"/tmp.N", data)


def records(root):
    """Of each test and shard, how often each step was run: its words, its folder, its status, what it printed and wrote"""
    found, texts = {}, {}
    for archive in sorted(Path(root).rglob("outputs.zip")):
        name = str(archive.parent.parent.relative_to(root))
        count = found[name] = collections.Counter()
        with zipfile.ZipFile(archive) as kept:
            names = set(kept.namelist())
            for entry in sorted(it.removesuffix("words") for it in names if re.search(r"(^|/)recorded/log/[^/]+/words$", it)):
                # A test may stop a step. Then it has no status.
                row = [plain(kept.read(entry + it)) if entry + it in names else b"-" for it in ("words", "folder", "status", "said", "errors", "output")]
                key = tuple(hashlib.sha256(it).hexdigest()[:20] for it in row)
                count[key] += 1
                texts[key] = [it.decode(errors="replace") for it in row]
    return found, texts


def refused(old, new, result, fewest=FEWEST_REFUSED):
    (a, texts), (b, more) = records(old), records(new)
    texts.update(more)
    need(a and a.keys() == b.keys(), ("other tests", sorted(a.keys() ^ b.keys())[:10]))
    differ, out = {}, []
    for name in a:
        if a[name] != b[name]:
            differ[name] = [[side, number, *texts[key]] for side, rest in (("old", a[name] - b[name]), ("new", b[name] - a[name])) for key, number in rest.items()]
    ends = collections.Counter()
    for count in a.values():
        for key, number in count.items():
            ends[texts[key][2].strip()] += number
    errors = {key[4] for count in a.values() for key in count if texts[key][2].strip() == "1"}
    out.append(f"{sum(ends.values())} theorem steps in {len(a)} tests, by status {dict(ends)}, {len(errors)} different texts of refused ones")
    out.append(f"{len(differ)} tests differ: {' '.join(sorted(differ))}")
    print("\n".join(out))
    Path(result).write_text(json.dumps({"said": out, "steps": {name: sum(count.values()) for name, count in a.items()}, "differ": differ}, indent=1), encoding="utf-8")
    need(ends["1"] >= int(fewest), "too few refused steps to say anything")
    sys.exit(1 if differ else 0)


def differing(result):
    names = {re.sub(r"/shard_\d+_of_\d+$", "", it) for it in json.loads(Path(result).read_text(encoding="utf-8"))["differ"]}
    print("\n".join("//" + ":".join(it.rsplit("/", 1)) for it in sorted(names)))


if __name__ == "__main__":
    {"command": command, "argv": argv, "env": env, "watch": watch, "steps": steps, "refused": refused, "differing": differing}[sys.argv[1]](*sys.argv[2:])
