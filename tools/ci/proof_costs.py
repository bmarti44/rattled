# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What each proof step of a run cost and what came out of it, to compare with the next run. It takes nothing from anywhere.

tests.py uses it in a run of all tests, which writes proofs-PART.json.gz. Two such files answer how much of a run's work an
edit really changed, in processor minutes:

- `steps` has the processor seconds of each step of `rattle`, by its output. A look every 2 seconds finds them, so a short
  step is missing, and the last 2 seconds of a long one are.
- `kinds` has what Bazel itself counted for each kind of step, with nothing missing.
- `outputs` has the size and three hashes of each file that such a step wrote. None has the name of the compiler, with which
  each file starts. The first is of the list of the logic's libraries, which comes next in a proof's file, the second of all
  that follows, and the third of the same without the names of AnTT's build. Two files that are equal so were made alike,
  which is no reason to take one for the other: another compiler can mean something else by the same bytes.

Hashing ends after 45 seconds, whatever is left. No fault here changes how a run ends.
"""

import gzip
import hashlib
import json
import mmap
import multiprocessing
import os
import re
import threading
import time
from pathlib import Path

EVERY, MOST_SECONDS = 2, 45
# Callers read contracts, so whether these stay the same decides the most. They come first.
WANTED = ("contracts", "below", "layouts", "records", "typing", "rti", "rtc", "theorem", "linked-theorem")
HEADER = re.compile(rb"rattle [0-9a-f]+ ([a-z-]+)\n(.{8})", re.DOTALL)  # and how long the versions are that follow
BUILD = re.compile(rb"src-[0-9a-f]+\.bid-[0-9A-Za-z]+")


class Watch:
    """Looks at the processes of one checkout's Bazel until `record`."""

    def __init__(self, rattle, proc="/proc"):
        self.rattle, self.proc, self.done = rattle, Path(proc), threading.Event()
        self.found, self.spent = {}, 0.0
        self.thread = threading.Thread(target=self.look_again, daemon=True)
        self.thread.start()

    def look_again(self):
        while not self.done.wait(EVERY):
            began = time.thread_time()
            self.look()
            self.spent += time.thread_time() - began

    def look(self):
        for process in self.proc.glob("[0-9]*"):
            try:
                if (process / "comm").read_bytes() != b"rattle\n":
                    continue
                words = (process / "cmdline").read_bytes().decode(errors="replace").split("\0")
                numbers = (process / "stat").read_text().rpartition(")")[2].split()
            except OSError:  # it has ended
                continue
            if "--output" in words[:-1]:
                step = (words[words.index("--output") + 1], process.name, numbers[19])  # when it started
                self.found[step] = (int(numbers[11]) + int(numbers[12])) / os.sysconf("SC_CLK_TCK")

    def record(self, events, file):
        self.done.set()
        self.thread.join()
        try:
            began = time.monotonic()
            steps = {}
            for (output, *_), seconds in self.found.items():
                steps[output] = round(steps.get(output, 0) + seconds, 1)
            outputs, left = hashes(self.rattle)
            content = {"processors": os.cpu_count(), "kinds": kinds(events), "steps": steps, "outputs": outputs, "left": left}
            with gzip.open(file, "wt", encoding="utf-8") as text:
                json.dump(content, text)
            size = sum(it[0] for it in outputs.values()) / 1e9
            print(
                f"Recorded the processor time of {len(steps)} proof steps, in {self.spent:.0f} s of one processor, and hashed "
                f"{len(outputs)} of their files, {size:.1f} GB, in {time.monotonic() - began:.0f} s; {len(left)} are left out"
            )
        except Exception as error:  # it says nothing about the tests
            print(f"What the proofs cost isn't recorded: {error!r}")


def kinds(events):
    """Of each kind of step, how many ran and their processor seconds, as Bazel counted them, or None if it couldn't."""
    found = {}
    for event in events:
        for kind in event.get("buildMetrics", {}).get("actionSummary", {}).get("actionData", []):
            times = [kind[it] for it in ("userTime", "systemTime") if it in kind]
            seconds = round(sum(float(it.removesuffix("s")) for it in times), 1) if times else None
            found[kind["mnemonic"]] = (int(kind.get("actionsExecuted", 0)), seconds)
    return found


def files(rattle):
    """The outputs of proof steps and what they read of other crates, but not AnTT's folders beside them."""
    for top in (rattle / "bazel-out").glob("*/bin"):
        for folder, folders, names in os.walk(top):
            folders[:] = [it for it in folders if not it.endswith((".cache", ".checked", ".record", ".runfiles"))]
            for name in names:
                if (kind := name.rpartition(".")[2]) in WANTED:
                    path = os.path.join(folder, name)
                    yield WANTED.index(kind), os.path.getsize(path), path


def hashes(rattle, most_seconds=MOST_SECONDS):
    """Of each file its size and three hashes, and the files for which there was no time."""
    wanted = [path for _, _, path in sorted(files(rattle))]
    until, found = time.monotonic() + most_seconds, {}
    with multiprocessing.Pool() as pool:  # its end also ends what still runs
        results = pool.imap_unordered(hash_file, wanted)
        try:
            for _ in wanted:
                path, *result = results.next(timeout=max(0.0, until - time.monotonic()))
                found[path] = result
        except multiprocessing.TimeoutError:
            pass
    start = f"{rattle}/"
    left = [path.removeprefix(start) for path in wanted if path not in found]
    return {path.removeprefix(start): result for path, result in found.items()}, left


def hash_file(path):
    size = os.path.getsize(path)
    if not size:
        return path, 0, "", "", ""
    with open(path, "rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as content, memoryview(content) as view:
        body, start = 0, ""
        if header := HEADER.match(content):
            body = min(size, header.end() + int.from_bytes(header[2], "little"))
            if header[1] == b"proof":
                body = max(body, content.find(b"\0", body))  # where the list of libraries ends
            start = hashlib.sha256(header[1] + view[header.start(2) : body]).hexdigest()
        whole, without_builds, place = hashlib.sha256(view[body:]), hashlib.sha256(), body
        while (dot := content.find(b".bid-", place)) >= 0:
            build = BUILD.search(content, max(place, dot - 80), dot + 200)
            begin, end = build.span() if build else (dot, dot + 1)
            without_builds.update(view[place:begin])
            without_builds.update(b"-")  # so that a name can't be taken out without a trace
            place = end
        without_builds.update(view[place:])
        return path, size, start, whole.hexdigest(), without_builds.hexdigest()
