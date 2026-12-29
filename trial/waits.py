#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""TRIAL. The theorem step in a process that loads the library, waits, does this one step and ends.

    waits.py OLD NEW [PROGRAM...]     as for loop.py

The next process starts after the answer, and in one row when the step begins, to see what that costs the step. In another row
as many other programs work as there are processors. Each edit comes some time after the last answer. Its time goes from the word that asks for the step to the answer. Each answer is compared with a
fresh step's: how it ended, its errors, and the theorem's bytes.
"""

import os
import re
import subprocess
import sys
import time
from pathlib import Path

PROGRAMS = sys.argv[3:] or ["small", "medium"]
SOURCE = (Path(__file__).resolve().parent / "loop.py").read_text()
sys.argv[3:] = ["small"]
scope = {"__name__": "loop", "__file__": __file__}
exec(compile(SOURCE.replace("\n\nmain()\n", "\n"), "loop.py", "exec"), scope)
inner = scope["scope"]
WORK, BODY, SAME = scope["WORK"], scope["BODY"], scope["SAME"]
fresh, compare, new_folder, words_in, errors_of, middle, rows_of = (
    scope[it] for it in ("fresh", "compare", "new_folder", "words_in", "errors_of", "middle", "rows_of"))
IS_LINUX = sys.platform == "linux"
LOADED, PREPARED = "waits: the library is loaded", "waits: the step could begin"


class Process:
    """One that waits."""

    def __init__(self, folder, words, number):
        self.folder, self.said = folder, folder / f"said-{number}"
        environment = {**os.environ, "TRIAL_WAITS": "1", "TRIAL_PHASES": "1"}
        self.began = time.time()
        with self.said.open("w") as said:
            self.process = subprocess.Popen([*words, "--incremental"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=said, text=True, env=environment)

    def marks(self):
        found = []
        # (the last line may be half written)
        whole = self.said.read_text(errors="replace").rpartition("\n")[0]
        for line in whole.splitlines():
            if line.startswith("phase\t"):
                _, what, at, *others = line.split("\t")
                found.append((what, float(at), *map(int, others)))
        return found

    def ready_after(self):
        """From its start until the library was loaded and the step's own part prepared, or None."""
        at = {it[0]: it[1] for it in self.marks()}
        return max(at[LOADED], at[PREPARED]) - self.began if LOADED in at and PREPARED in at else None

    def asks(self):
        self.asked = time.perf_counter()
        self.process.stdin.write("\n")
        self.process.stdin.flush()

    def answer(self):
        word = self.process.stdout.readline().strip()
        seconds = time.perf_counter() - self.asked
        self.process.wait()
        text = self.said.read_text(errors="replace")
        if word not in ("ok", "failed"):
            print(f"NO ANSWER: {word!r}, status {self.process.returncode}\n{text[-6000:]}")
            raise SystemExit(1)
        return word == "ok", seconds, text

    def memory(self):
        if not IS_LINUX:
            return int(subprocess.run(["ps", "-o", "rss=", "-p", str(self.process.pid)], capture_output=True, text=True, check=True).stdout) // 1024
        rows = Path(f"/proc/{self.process.pid}/status").read_text().splitlines()
        return next(int(it.split()[1]) // 1024 for it in rows if it.startswith("VmRSS"))


class Chain:
    def __init__(self, words, threads, at_begin):
        self.folder, self.at_begin, self.count = new_folder("waits"), at_begin, 0
        self.words, self.output = words_in(self.folder, words, threads)
        self.next = self.new()
        self.ask(0)

    def new(self):
        self.count += 1
        return Process(self.folder, self.words, self.count)

    def ask(self, wait):
        """So long after the last answer."""
        time.sleep(wait)
        now, self.last = self.next, self.next
        now.asks()
        if self.at_begin:
            self.next = self.new()
        is_ok, seconds, text = now.answer()
        if not self.at_begin:
            self.next = self.new()
        theorem = self.output.read_bytes() if is_ok else b""
        if is_ok != self.output.exists():
            print("   A REFUSED STEP LEFT A RESULT")
            SAME[0] = False
        lines = "\n".join(it for it in text.splitlines() if not it.startswith("from what is held"))
        errors = re.sub(r"FOLDER/[^ ]*\.session-[^/ ]*/step-1/", "FOLDER/", errors_of(lines, self.folder))
        return seconds, (is_ok, errors, theorem), text

    def rests(self):
        while self.next.ready_after() is None:
            if self.next.process.poll() is not None:
                print(f"IT ENDED: {self.next.said.read_text()[-4000:]}")
                raise SystemExit(1)
            time.sleep(0.05)
        time.sleep(0.3)

    def end(self):
        self.next.process.stdin.close()
        self.next.process.wait()
        left = [it.name for it in self.folder.iterdir() if ".session-" in it.name]
        if left:
            print(f"   IT LEFT {left}")
            SAME[0] = False


def edits(name, source, words, threads, at_begin, is_busy):
    text = source.read_text()
    assert text.count(BODY) == 1
    times = {"small": 7, "medium": 3, "large": 1}[name]
    chain = Chain(words, threads, at_begin)
    others = [subprocess.Popen([sys.executable, "-c", "while True: pass"]) for _ in range(os.cpu_count() if is_busy else 0)]
    ready, number = [], 1
    for what, wait in (("2 s", 2), ("1 s", 1), ("at once", 0), ("when it was ready", None)):
        for kind in ("passes", "fails"):
            ours, theirs = [], []
            for _ in range(times):
                number += 1
                source.write_text(text.replace(BODY, f"        x + {number}\n" if kind == "passes" else f"        x + 0 * {number}\n"))
                if wait is None:
                    chain.rests()
                    ready.append(chain.next.ready_after())
                taken, result, said = chain.ask(wait or 0)
                ours.append(taken)
                if "from what is held: true" not in said:
                    print(f"      IT BEGAN FROM NOTHING: {said[-800:]}")
                    SAME[0] = False
                if wait is None:
                    # (a fresh step beside it would take the processor from the next process, so only here)
                    seconds, answer = fresh(words, threads)
                    theirs.append(seconds)
                    compare(f"{kind} {number}", result, answer)
                elif result[0] != (kind == "passes"):
                    print(f"      WRONG: {kind}, {result[1][:600]}")
                    SAME[0] = False
            beside = f"; a fresh step {middle(theirs)}" if theirs else ""
            print(f"   {what} after the last answer, {kind}: {middle(ours)}{beside}", flush=True)
        if wait is None:
            marks = chain.last.marks()
            names = [it[0] for it in marks]
            asked = names.index("asked for")
            print(f"      the last one, ms: {rows_of(marks[asked:])}")
            print(f"      before it was asked, ms: {rows_of(marks[:asked])}")
    chain.rests()
    print(f"   ready after {middle(ready)}; a waiting one holds {chain.next.memory()} MiB", flush=True)
    source.write_text(text)
    chain.end()
    for it in others:
        it.kill()
        it.wait()


def main():
    inner["PLACE"].mkdir(exist_ok=True)
    inner["shutil"].rmtree(WORK, ignore_errors=True)
    (WORK / "programs").mkdir(parents=True)
    texts, programs = inner["texts"](), {}
    for name in PROGRAMS:
        source = WORK / "programs" / f"{name}.rt"
        source.write_text(texts[name])
        programs[name] = (source, inner["commands"](source))
    if inner["OLD"] != scope["NEW"]:
        inner["adopt"](programs[PROGRAMS[0]][1])
    for name, (source, words) in programs.items():
        # threads of the step, threads for loading, starts when the step begins, others work too
        most = min(4, os.cpu_count())
        rows = [(most, 1, False, False), (most, most, False, False), (1, 1, False, False)]
        if name == "small":
            rows += [(most, 1, True, False), (most, 1, False, True), (most, most, False, True)]
        for threads, loads, at_begin, is_busy in rows:
            os.environ["TRIAL_LOAD_THREADS"] = str(loads)
            how = "when the step begins" if at_begin else "after the answer"
            busy = f"; {os.cpu_count()} other programs work all the time" if is_busy else ""
            print(f"== {name}, {threads} threads; the next process starts {how}, and loads with {loads}{busy}", flush=True)
            edits(name, source, words, threads, at_begin, is_busy)
    print("all answers are those of fresh steps" if SAME[0] else "SOMETHING IS WRONG")
    sys.exit(not SAME[0])


main()
