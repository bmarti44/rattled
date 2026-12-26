#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Throwaway. Has the whole compiler for ARM64 compile itself there, and compares every file with what x86-64 wrote.

    replay.py write IMAGE FOLDER    on x86-64, where build/rattle writes for ARM64 and Bazel has run its steps with it
    replay.py check FOLDER          on ARM64, in a checkout of the same commit

The first links the compiler with IMAGE. The second has that one do each step again, the link too.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from graphlib import TopologicalSorter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rattle/targets/aarch64-linux/tests"))
from compile import RATTLE, actions, after

ITSELF = "//compiler/cli/rattle:rattle.full"
KINDS = "^(RattleInterface|RattleCodegenInterface|RattleBodies|RattleObject|RattleLink)$"
OUTPUTS = ("--output", "--codegen-output", "--export-output")
IMAGE = "build/image-for-arm64"


def written(words):
    return [file for option in OUTPUTS for file in after(words, option)]


def sha(file):
    return hashlib.sha256((RATTLE / file).read_bytes()).hexdigest()


def do(job, words):
    for file in written(words):
        (RATTLE / file).parent.mkdir(parents=True, exist_ok=True)
        (RATTLE / file).unlink(missing_ok=True)
    done = subprocess.run([RATTLE / "build/rattle", *words], cwd=RATTLE, capture_output=True, text=True, errors="replace")
    if done.returncode:
        sys.exit(f"{job}: status {done.returncode}\n{done.stderr[:3000]}")


def write(image, folder):
    out = Path(folder).resolve()
    out.mkdir(parents=True)
    jobs = {}
    for action in actions(f'mnemonic("{KINDS}", deps({ITSELF}))', "--define=target=aarch64-linux").values():
        words = action["arguments"][1:]
        jobs[after(words, "--output")[0]] = words
    writer = {file: job for job, words in jobs.items() for file in written(words)}
    [link] = [job for job, words in jobs.items() if words[0] == "link"]
    shutil.copy(image, RATTLE / IMAGE)
    jobs[link] = [IMAGE if word == after(jobs[link], "--image")[0] else word for word in jobs[link]]

    chosen, sources = {}, set()

    def visit(job):
        if job in chosen:
            return
        # The library's object for a dev build is a link to the one at O3.
        words = [word[:-1] + "o" if word not in writer and word[:-1] + "o" in writer else word for word in jobs[job]]
        chosen[job] = words
        for word in words:
            if word in writer:
                visit(writer[word])
            elif word.startswith("bazel-out/"):
                sources.add(word)

    sys.setrecursionlimit(10000)
    visit(link)
    os.makedirs((RATTLE / "build/linked"), exist_ok=True)
    linked = "build/linked/rattle"
    chosen[linked] = [linked if word == link else word for word in chosen.pop(link)]
    do(linked, chosen[linked])
    hashes = {file: sha(file) for words in chosen.values() for file in written(words)}
    for source in sources:
        folder = Path(source).parent
        shutil.copytree(RATTLE / folder, out / "sources" / folder, dirs_exist_ok=True)
    shutil.copy(RATTLE / linked, out / "rattle")
    shutil.copy(image, out / "image")
    (out / "steps.json").write_text(json.dumps({"jobs": chosen, "hashes": hashes}), encoding="utf-8")
    print(len(chosen), "steps,", len(hashes), "files,", len(sources), "sources that Bazel wrote")
    print(hashes[linked], linked)


def check(name):
    folder = Path(name).resolve()
    known = json.loads((folder / "steps.json").read_text(encoding="utf-8"))
    jobs = known["jobs"]
    shutil.copytree(folder / "sources", RATTLE, dirs_exist_ok=True)
    (RATTLE / "build").mkdir(exist_ok=True)
    shutil.copy(folder / "image", RATTLE / IMAGE)
    shutil.copy(folder / "rattle", RATTLE / "build/rattle")
    (RATTLE / "build/rattle").chmod(0o755)
    writer = {file: job for job, words in jobs.items() for file in written(words)}
    order = TopologicalSorter({job: {writer[it] for it in words if it in writer} - {job} for job, words in jobs.items()})
    order.prepare()
    start = time.monotonic()
    with ThreadPoolExecutor(int(os.environ.get("JOBS", "3"))) as pool:
        running = {}
        while order.is_active():
            for job in order.get_ready():
                running[pool.submit(do, job, jobs[job])] = job
            for future in wait(running, return_when=FIRST_COMPLETED).done:
                future.result()
                order.done(running.pop(future))
    print(f"{len(jobs)} steps in {time.monotonic() - start:.0f} seconds")
    differ = [file for file, hash in known["hashes"].items() if sha(file) != hash]
    print(f"{len(known['hashes'])} files, {len(differ)} differ", *sorted(differ)[:50], sep="\n  ")
    print(sha("build/linked/rattle"), "build/linked/rattle")
    sys.exit(bool(differ))


if __name__ == "__main__":
    {"write": write, "check": check}[sys.argv[1]](*sys.argv[2:])
