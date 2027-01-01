# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What the compiler steps of a run cost and what came out of them, to compare with the next run, and the parts of one run with
each other. It takes nothing from anywhere.

tests.py writes proofs-PART.json.gz. The jobs that name their targets, including the proofs for ARM64 Linux and macOS,
keep only timings and the names that explain them. The files of two runs answer how much of the work an edit changed.

- `steps` has the processor seconds of each step of `rattle` that Bazel started, by its output. A look every 2 seconds finds
  them, so a short step is missing, and the last 2 seconds of a long one are. One that gives a program and its variants their
  verdicts stands once, by the program's name.
- `tests` has the same for the steps that tests start themselves: by the test, and then by the kind of step. Those of a
  Bazel that runs inside a test stand under that test's scratch folder, since Bazel names no test to its steps.
- `together` has, for a step that gives a program and its variants their verdicts, the variants' names by the program's.
- `kinds` has the counts and processor seconds Bazel reported for each kind of step, where available.
- `outputs` has the size and two hashes of each file that a step of Bazel's wrote. None has the name of the compiler, with which
  each file starts. The first is of the list of the logic's libraries, which comes next in a proof's file, and the second of
  all that follows. Two files that are equal so were made alike, which is no reason to take one for the other: another
  compiler can mean something else by the same bytes. Runs with different builds of AnTT can't be compared this way, since
  its name goes into most of its checksums.
- `left` has the files that weren't hashed, since that ends after 45 seconds, and `gone` those that a step wrote and that
  aren't there any more.

If parts share proofs, shares.py compares those without a key by these hashes, so they come first. It hashes what is left itself.

A merge waits for the part `first`, so that one has only the times. The part after it runs in the same folder and has all
files. The times of the two add up, since Bazel runs a step in only one of them. No fault in `Watch` changes how a run ends.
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
SHARES = Path(__file__).with_name("shares.json")  # the crates whose steps have a key if parts share proofs
FIRST = "proofs-first.json.gz"
# Callers read contracts, so whether these stay the same decides the most. They come first.
WANTED = ("contracts", "below", "layouts", "records", "typing", "rti", "rtc", "theorem", "linked-theorem", "verdict")
# What the contracts, typing and theorem steps write, by the crate's path below bazel-bin.
PROOF = re.compile(r"bazel-out/[^/]+/bin/(.+?)\.(?:contracts(?:\.(?:below|layouts|records))?|typing|theorem)")
HEADER = re.compile(rb"rattle [0-9a-f]+ ([a-z-]+)\n(.{8})", re.DOTALL)  # and how long the versions are that follow


class Watch:
    """Looks at this user's processes until `record`. Another job on the same machine has a user of its own."""

    def __init__(self, rattle, proc="/proc"):
        self.rattle, self.proc, self.done = rattle, Path(proc), threading.Event()
        self.found, self.places, self.others, self.spent = {}, {}, {}, 0.0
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
                if process.stat().st_uid != os.getuid() or (process / "comm").read_bytes() != b"rattle\n":
                    continue
                words = (process / "cmdline").read_bytes().decode(errors="replace").split("\0")
                numbers = (process / "stat").read_text().rpartition(")")[2].split()
            except OSError:  # it has ended
                continue
            if "--output" in words[:-1]:
                step = (words[words.index("--output") + 1], words[1], process.name, numbers[19])  # when it started
                self.found[step] = int(numbers[11]) + int(numbers[12])
                if step not in self.places:
                    self.places[step] = test_of(process)
                    self.others[step] = [name for word, name in zip(words, words[1:]) if word == "--output"][1:]

    def record(self, events, file, with_files=True):
        self.done.set()
        self.thread.join()
        try:
            began = time.monotonic()
            steps, tests, together = {}, {}, {}
            for step, ticks in self.found.items():
                test, (output, kind, *_) = self.places[step], step
                times, name = (tests.setdefault(test, {}), kind) if test else (steps, output)
                times[name] = times.get(name, 0) + ticks
                if self.others[step] and not test:
                    together[output] = self.others[step]
            # Many short checks by one test can each take less than half a tenth of a second.
            second = os.sysconf("SC_CLK_TCK")
            for times in (steps, *tests.values()):
                for name, ticks in times.items():
                    times[name] = round(ticks / second, 1)
            content = {"processors": os.cpu_count(), "kinds": kinds(events), "steps": steps, "together": together, "tests": tests}
            said = "nothing"
            if with_files:
                outputs, left = hashes(self.rattle)
                first = file.with_name(FIRST)
                before = json.loads(gzip.decompress(first.read_bytes()))["steps"] if first.exists() else {}
                gone = sorted(it for it in {*before, *steps} if not (self.rattle / it).exists())
                content.update(outputs=outputs, left=left, gone=gone)
                size = sum(it[0] for it in outputs.values()) / 1e9
                said = f"{len(outputs)} files, {size:.1f} GB; {len(left)} are left out and {len(gone)} are gone"
            with gzip.open(file, "wt", encoding="utf-8") as text:
                json.dump(content, text)
            totals = [(seconds, kind) for kind, (_, seconds) in content["kinds"].items() if seconds is not None]
            if totals:
                most = sorted(totals, reverse=True)[:5]
                print("Highest totals among the kinds of steps for which Bazel reported processor seconds (steps overlap)")
                for seconds, kind in most:
                    print(f"  {kind} {seconds:.1f} s")
            print(
                f"Recorded the processor time of {len(steps)} compiler steps and of steps in {len(tests)} tests, "
                f"in {self.spent:.0f} s of one processor, and hashed {said}, all in {time.monotonic() - began:.1f} s"
            )
        except Exception as error:  # it says nothing about the tests
            print(f"Compiler timing isn't recorded: {error!r}")


def test_of(process):
    """The test that started this process, or its scratch folder if there is a Bazel between them, or "" if none did."""
    try:
        variables = (process / "environ").read_bytes().split(b"\0")
        place = os.readlink(process / "cwd")
    except OSError:  # it has ended
        return ""
    named = [it.removeprefix(b"TEST_TARGET=").decode(errors="replace") for it in variables if it.startswith(b"TEST_TARGET=")]
    folder = re.search(r"/_tmp/[0-9a-f]{32}(?=/|$)", place)
    return named[0] if named else folder[0] if folder else ""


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
            folders[:] = [
                it for it in folders if not it.endswith((".cache", ".checked", ".record", ".compiler-record", ".runfiles"))
            ]
            for name in names:
                if (kind := name.rpartition(".")[2]) in WANTED:
                    path = os.path.join(folder, name)
                    yield WANTED.index(kind), os.path.getsize(path), path


def without_key(rattle, every=None):
    """The files that proof steps wrote of crates that aren't in shares.json. In a run that shares nothing else compares them."""
    groups = json.loads(SHARES.read_text(encoding="utf-8"))
    listed = {label.removeprefix("//").replace(":", "/") for group in groups for label in group}
    for *_, path in every or sorted(files(rattle)):
        match = PROOF.fullmatch(os.path.relpath(path, rattle))
        if match and match[1] not in listed:
            yield path


def hashes(rattle, most_seconds=MOST_SECONDS):
    """Of each file its size and two hashes, and the files for which there was no time."""
    until, found = time.monotonic() + most_seconds, {}
    every = sorted(files(rattle))
    wanted = list(dict.fromkeys([*without_key(rattle, every), *(path for *_, path in every)]))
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
        return path, 0, "", ""
    with open(path, "rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as content, memoryview(content) as view:
        body, start = 0, ""
        if header := HEADER.match(content):
            body = min(size, header.end() + int.from_bytes(header[2], "little"))
            if header[1] == b"proof":
                body = max(body, content.find(b"\0", body))  # where the list of libraries ends
            start = hashlib.sha256(header[1] + view[header.start(2) : body]).hexdigest()
        return path, size, start, hashlib.sha256(view[body:]).hexdigest()
