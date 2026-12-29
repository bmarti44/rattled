#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""TRIAL. The theorem step in a process that loads the library, waits, does this one step and ends.

    waits.py OLD NEW [PROGRAM...]     as for loop.py

The next process starts after the answer, and in one row when the step begins, to see what that costs the step. In another row
as many other programs work as there are processors. Each edit comes some time after the last answer. Its time goes from the word that asks for the step to the answer. Each answer is compared with a
fresh step's: how it ended, its errors, and the theorem's bytes. Once the next process waits, the copy form and a fresh step do
the same edit on the same machine. `places` asks only what stands in the result's place.
"""

import hashlib
import os
import random
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

PLACES_ONLY = "places" in sys.argv[3:]
PROGRAMS = [it for it in sys.argv[3:] if it != "places"] or ["small", "medium"]
SOURCE = (Path(__file__).resolve().parent / "loop.py").read_text()
sys.argv[3:] = ["small"]
scope = {"__name__": "loop", "__file__": __file__}
exec(compile(SOURCE.replace("\n\nmain()\n", "\n"), "loop.py", "exec"), scope)
inner = scope["scope"]
WORK, BODY, SAME = scope["WORK"], scope["BODY"], scope["SAME"]
Session = scope["Session"]
fresh, compare, new_folder, words_in, errors_of, middle, rows_of = (
    scope[it] for it in ("fresh", "compare", "new_folder", "words_in", "errors_of", "middle", "rows_of"))
TOLD = {}
IS_LINUX = sys.platform == "linux"
LOADED, PREPARED = "waits: the library is loaded", "waits: the step could begin"


class Process:
    """One that waits."""

    def __init__(self, folder, words, number, stops_at=""):
        self.folder, self.said = folder, folder / f"said-{number}"
        environment = {**os.environ, "TRIAL_WAITS": "1", "TRIAL_PHASES": "1", "TRIAL_STOPS_AT": stops_at}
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

    def comes_to(self, mark):
        """Whether it does, within 30 s."""
        for _ in range(600):
            if any(it[0] == mark for it in self.marks()):
                return True
            if self.process.poll() is not None:
                break
            time.sleep(0.05)
        return False

    def ends(self):
        """What it still says: a word or nothing, its status, and its errors."""
        said = self.process.stdout.read().strip()
        return said, self.process.wait(), errors_of(self.said.read_text(errors="replace"), self.folder)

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


def told(what):
    """Once in full, and then only counted."""
    TOLD[what] = TOLD.get(what, 0) + 1
    SAME[0] = False
    if TOLD[what] == 1:
        print(f"   {what}", flush=True)


def sum_of(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16] if path.exists() else None


class Chain:
    def __init__(self, words, threads, at_begin):
        self.folder, self.at_begin, self.count = new_folder("waits"), at_begin, 0
        self.words, self.output = words_in(self.folder, words, threads)
        self.stands = None
        self.next = self.new()
        self.ask(0)

    def new(self, stops_at=""):
        self.count += 1
        return Process(self.folder, self.words, self.count, stops_at)

    def ask(self, wait):
        """So long after the last answer."""
        time.sleep(wait)
        self.stays()
        now, self.last = self.next, self.next
        now.asks()
        if self.at_begin:
            self.next = self.new()
        is_ok, seconds, text = now.answer()
        # (before the next process starts, so that a fault of that one has a name of its own)
        before, self.stands = self.stands, sum_of(self.output)
        theorem = self.output.read_bytes() if is_ok and self.stands else b""
        if is_ok and not self.stands:
            told("A YES WITHOUT A RESULT")
        if not is_ok and self.stands:
            told(f"A REFUSED STEP LEFT A RESULT, {'the one of the step before' if self.stands == before else 'another one than the step before'}")
        if not self.at_begin:
            self.next = self.new()
        lines = "\n".join(it for it in text.splitlines() if not it.startswith("from what is held"))
        errors = re.sub(r"FOLDER/[^ ]*\.session-[^/ ]*/step-1/", "FOLDER/", errors_of(lines, self.folder))
        return seconds, (is_ok, errors, theorem), text

    def stays(self):
        """Nobody but a step that was asked for touches what the last one left."""
        now = sum_of(self.output)
        if now != self.stands:
            told("THE NEXT PROCESS TOOK THE RESULT AWAY" if now is None else "THE NEXT PROCESS CHANGED THE RESULT")
            self.stands = now

    def rests(self):
        while self.next.ready_after() is None:
            if self.next.process.poll() is not None:
                print(f"IT ENDED: {self.next.said.read_text()[-4000:]}")
                raise SystemExit(1)
            time.sleep(0.05)
        time.sleep(0.3)
        self.stays()

    def end(self):
        self.next.process.stdin.close()
        self.next.process.wait()
        self.stays()
        left = [it.name for it in self.folder.iterdir() if ".session-" in it.name]
        if left:
            print(f"   IT LEFT {left}")
            SAME[0] = False


def places(source, words):
    """What stands in the result's place, whatever becomes of a process."""
    text = source.read_text()
    good = lambda it: source.write_text(text.replace(BODY, f"        x + {it}\n"))
    bad = lambda it: source.write_text(text.replace(BODY, f"        x + 0 * {it}\n"))
    chain = Chain(words, 4, False)
    seen = []

    def expects(what, is_right):
        seen.append(is_right)
        print(f"   {'as it should be' if is_right else 'WRONG'}: {what}", flush=True)

    good(2)
    chain.ask(0)
    first = chain.stands
    chain.rests()
    expects("a theorem stays while the next process loads and waits", first is not None and sum_of(chain.output) == first)
    chain.next.process.stdin.close()
    chain.next.process.wait()
    expects("and when that one ends without a question", sum_of(chain.output) == first)
    chain.next = chain.new()
    chain.next.process.kill()
    chain.next.process.wait()
    expects("and when one is killed while it loads", sum_of(chain.output) == first)

    chain.next = chain.new()
    chain.rests()
    bad(3)
    _, result, _ = chain.ask(0)
    expects("a refused step leaves none", not result[0] and chain.stands is None)
    for how in ("at once", "once the next process waits"):
        good(2)
        _, passed, _ = chain.ask(0)
        if how != "at once":
            chain.rests()
        before = sum_of(chain.output)
        bad(3)
        _, result, _ = chain.ask(0)
        what = "none" if chain.stands is None else "THE ONE BEFORE" if chain.stands == first else "ANOTHER"
        expects(f"refused {how} after a step that passed: its theorem was {'there' if before == first else 'NOT THERE'} before the question, "
                f"and after the answer there is {what}", passed[0] and before == first and not result[0] and chain.stands is None)
    good(3)
    _, result, _ = chain.ask(0)
    second = chain.stands
    expects("the next one that passes leaves its own", result[0] and second not in (None, first))

    # Stopped at a place, and killed there.
    for mark, right in (("a question came", "the old one"), ("asked for", "none"), ("the result is in its place", "the new one")):
        good(3)
        chain.ask(0)
        chain.next.process.kill()
        chain.next.process.wait()
        old = sum_of(chain.output)
        chain.next = chain.new(mark)
        good(4)
        chain.next.asks()
        has_come = chain.next.comes_to(mark)
        chain.next.process.kill()
        said, status, _ = chain.next.ends()
        now = sum_of(chain.output)
        left = "none" if now is None else "the old one" if now == old else "the new one" if chain.output.read_bytes() == fresh(words, 4)[1][2] else "ANOTHER"
        expects(f"killed at '{mark}' ({'it came there' if has_come else 'IT NEVER CAME THERE'}): {said or 'no answer'}, {left}",
                has_come and not said and left == right)
        # (what no answer leaves to the caller)
        chain.next, chain.stands = chain.new(), now
        bad(5)
        chain.ask(0)
        expects("   and a refused step after that leaves none", chain.stands is None)

    # An old result that can't be removed.
    good(3)
    chain.ask(0)
    chain.rests()
    old = sum_of(chain.output)
    bad(4)
    chain.folder.chmod(0o500)
    chain.next.asks()
    said, status, why = chain.next.ends()
    chain.folder.chmod(0o700)
    expects(f"an old theorem that can't be removed: {said or 'no answer'}, status {status}, {why[:200]!r}",
            not said and status != 0 and "can't remove" in why and sum_of(chain.output) == old)
    chain.next = chain.new()

    # An output that is a source file. No theorem step takes such a name, so it ends before it loads anything.
    victim = chain.folder / "victim.rs"
    victim.write_text("fn main() {}\n")
    mistaken = Process(chain.folder, [str(victim) if it == str(chain.output) else it for it in chain.words], 9999)
    said, status, why = mistaken.ends()
    expects(f"an output that is a source file: {said or 'no answer'}, status {status}, {why[:200]!r}",
            not said and status != 0 and "would overwrite an input" in why)
    expects("   and that file is as it was", victim.exists() and victim.read_text() == "fn main() {}\n")

    # An output that becomes the program's source while the process waits.
    good(2)
    chain.rests()
    chain.output.unlink(missing_ok=True)
    os.link(source, chain.output)
    chain.next.asks()
    said, status, why = chain.next.ends()
    expects(f"an output that has become an input: {said or 'no answer'}, status {status}, {why[:200]!r}",
            not said and status != 0 and "would overwrite an input" in why)
    expects("   and nobody has touched it", chain.output.exists() and chain.output.samefile(source))
    chain.output.unlink()
    chain.stands = None
    chain.next = chain.new()

    # Killed at any time after the question: no answer, and an old theorem, none or the whole new one.
    good(4)
    whole = fresh(words, 4)[1][2]
    left = {}
    for ms in (0, 10, 50, 150, 250, 350, 450, 550):
        good(3)
        chain.rests()
        chain.ask(0)
        chain.rests()
        good(4)
        chain.next.asks()
        time.sleep(ms / 1000)
        chain.next.process.kill()
        said = chain.next.process.stdout.read().strip()
        chain.next.process.wait()
        now = chain.output.read_bytes() if chain.output.exists() else b""
        kind = "none" if not now else "the new one" if now == whole else "the old one" if sum_of(chain.output) == second else "ANOTHER"
        left[ms] = f"{said or 'no answer'}, {kind}"
        if kind == "ANOTHER" or said and kind != "the new one":
            expects(f"killed after {ms} ms: {left[ms]}", False)
        chain.stands = sum_of(chain.output)
        chain.next = chain.new()
    expects(f"killed after so many ms: {left}", True)

    # The library changes while a process waits.
    good(5)
    chain.rests()
    file = next(Path(it) for it in words if "/build/release/" in it and Path(it).is_file())
    os.utime(file, ns=(file.stat().st_atime_ns, file.stat().st_mtime_ns))
    chain.next.asks()
    said, status, why = chain.next.ends()
    expects(f"no answer and no theorem after {file.name} was touched: {said!r}, status {status}, {why[:200]!r}",
            not said and status != 0 and "has changed" in why and not chain.output.exists())
    chain.stands = sum_of(chain.output)
    chain.next = chain.new()

    # Many, each at a time of its own, with the next process already there.
    chain.at_begin = True
    wrong = 0
    for it in range(60):
        (bad if it % 3 == 1 else good)(it + 6)
        _, result, _ = chain.ask(random.Random(it).random() * 1.5)
        wrong += result[0] != (it % 3 != 1)
    chain.rests()
    expects(f"60 edits, passing or not, with two processes at a time: {wrong} wrong answers", wrong == 0)
    source.write_text(text)
    chain.end()
    SAME[0] &= all(seen)


def ours_now():
    """MiB of all our processes at this moment, with a shared page counted once."""
    total = 0
    for it in Path("/proc").iterdir():
        if not it.name.isdigit():
            continue
        try:
            if os.readlink(it / "exe").endswith("build/rattle"):
                rows = (it / "smaps_rollup").read_text().splitlines()
                total += next(int(row.split()[1]) for row in rows if row.startswith("Pss:"))
        except OSError:
            pass  # (it has ended)
    return total // 1024


def most_of(does):
    """The most that they hold while it goes on. This slows them, so no such time is counted."""
    found, is_over = [ours_now()], threading.Event()

    def looks():
        while not is_over.wait(0.01):
            found.append(ours_now())

    looker = threading.Thread(target=looks)
    looker.start()
    does()
    is_over.set()
    looker.join()
    return max(found)


def memory_of_all(source, text, words, threads, at_begin):
    """Of each form alone: at rest, and the most from a question until it is ready for the next one."""
    source.write_text(text)
    session = Session(words, threads)
    session.at_rest()
    rows = [("the copy form", ours_now(), most_of(lambda: (session.ask(), session.at_rest())))]
    session.end()
    chain = Chain(words, threads, at_begin)
    chain.rests()
    rows.append(("the waiting form", ours_now(), most_of(lambda: (chain.ask(0), chain.rests()))))
    chain.end()
    rows.append(("a fresh step", 0, most_of(lambda: fresh(words, threads))))
    for what, rest, most in rows:
        print(f"   memory of {what}: {rest} MiB at rest, at most {most} MiB", flush=True)


def edits(name, source, words, threads, at_begin, is_busy):
    text = source.read_text()
    assert text.count(BODY) == 1
    times = {"small": 7, "medium": 3, "large": 1}[name]
    chain = Chain(words, threads, at_begin)
    others = [subprocess.Popen([sys.executable, "-c", "while True: pass"]) for _ in range(os.cpu_count() if is_busy else 0)]
    ready, number = [], 1
    # (macOS allows no copies)
    session = Session(words, threads) if IS_LINUX else None
    for what, wait in (("2 s", 2), ("1 s", 1), ("at once", 0), ("when it was ready", None)):
        for kind in ("passes", "fails"):
            ours, copys, theirs = [], [], []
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
                    # (these would take the processor from the next process, so only here)
                    chain.rests()
                    if session:
                        session.at_rest()
                        seconds, copy_said, _ = session.ask()
                        copys.append(seconds)
                    seconds, answer = fresh(words, threads)
                    theirs.append(seconds)
                    compare(f"{kind} {number}", result, answer)
                    if session:
                        compare(f"a copy, {kind} {number}", copy_said, answer)
                elif result[0] != (kind == "passes"):
                    print(f"      WRONG: {kind}, {result[1][:600]}")
                    SAME[0] = False
            if session and wait is not None:
                # (once the other form is at rest)
                chain.rests()
                for _ in range(times):
                    number += 1
                    source.write_text(text.replace(BODY, f"        x + {number}\n" if kind == "passes" else f"        x + 0 * {number}\n"))
                    time.sleep(wait)
                    seconds, copy_said, _ = session.ask()
                    copys.append(seconds)
                    if copy_said[0] != (kind == "passes"):
                        print(f"      WRONG, a copy: {kind}, {copy_said[1][:600]}")
                        SAME[0] = False
            beside = (f"; a copy {middle(copys)}" if copys else "") + (f"; a fresh step {middle(theirs)}" if theirs else "")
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
    if session:
        session.end()
        memory_of_all(source, text, words, threads, at_begin)
    for it in others:
        it.kill()
        it.wait()


def split(said):
    """Seconds of the phases that make the proofs, and of antt, of the last step that this text tells of."""
    at = {}
    for line in said.splitlines():
        if line.startswith("phase\t"):
            _, what, when, *_ = line.split("\t")
            at[what] = float(when)
    before = {"select, read_all": "plan", "generate": "begin_project: the library handed over", "checked and assembled": "cite, layers"}
    return [at[what] - at[last] for what, last in before.items()]


def contracts(name, source, words, threads):
    """An edit of a lower function's contract, which its caller still meets. Then a body edit."""
    text = source.read_text()
    low = "fn low(x: usize) -> usize\n        requires { x < 100 }"
    assert text.count(low) == 1 and text.count(BODY) == 1
    os.environ["TRIAL_PHASES"] = "1"
    chain = Chain(words, threads, False)
    session = Session(words, threads) if IS_LINUX else None
    for what, new in (("a contract", lambda it: text.replace(low, low.replace("100", str(100 + it)))),
                      ("a body", lambda it: text.replace(BODY, f"        x + {it + 1}\n"))):
        rows = {"waiting": [], "copy": [], "fresh": []}
        for it in range(1, 4):
            source.write_text(new(it))
            chain.rests()
            seconds, result, said = chain.ask(0)
            rows["waiting"].append([seconds, *split(said)])
            chain.rests()
            folder = new_folder("fresh")
            its_words, output = words_in(folder, words, threads)
            began = time.perf_counter()
            done = subprocess.run(its_words, capture_output=True, text=True, errors="replace", check=False)
            rows["fresh"].append([time.perf_counter() - began, *split(done.stderr)])
            answer = done.returncode == 0, errors_of(done.stderr, folder), output.read_bytes() if done.returncode == 0 else b""
            compare(f"{what} {it}", result, answer)
            if session:
                session.at_rest()
                seconds, result, said = session.ask()
                rows["copy"].append([seconds, *split(said)])
                compare(f"a copy, {what} {it}", result, answer)
            if not answer[0]:
                told(f"{what} DOESN'T PASS")
        for form, all_ in rows.items():
            for it in all_:
                print(f"   {what}, {form}: {it[0]:.2f} s; read_all {it[1]:.2f}, generate {it[2]:.2f}, antt {it[3]:.2f}", flush=True)
    source.write_text(text)
    chain.rests()
    chain.end()
    if session:
        session.end()
    del os.environ["TRIAL_PHASES"]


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
    if "large" in programs:
        os.environ["TRIAL_LOAD_THREADS"] = "1"
        print(f"== large, {min(4, os.cpu_count())} threads, what its phases take", flush=True)
        contracts("large", *programs.pop("large"), min(4, os.cpu_count()))
    for name, (source, words) in programs.items():
        # threads of the step, threads for loading, starts when the step begins, others work too
        most = min(4, os.cpu_count())
        if name == "small":
            print("== the result's place", flush=True)
            places(source, words)
            if PLACES_ONLY:
                break
        rows = [(most, 1, False, False), (most, 1, False, True), (1, 1, False, False)]
        if name == "small":
            rows += [(1, 1, False, True), (most, most, False, True), (most, 1, True, False), (most, 1, True, True)]
        for threads, loads, at_begin, is_busy in rows:
            os.environ["TRIAL_LOAD_THREADS"] = str(loads)
            how = "when the step begins" if at_begin else "after the answer"
            busy = f"; {os.cpu_count()} other programs work all the time" if is_busy else ""
            print(f"== {name}, {threads} threads; the next process starts {how}, and loads with {loads}{busy}", flush=True)
            edits(name, source, words, threads, at_begin, is_busy)
    for what, times in TOLD.items():
        print(f"{times} times: {what}")
    print("all answers are those of fresh steps" if SAME[0] else "SOMETHING IS WRONG")
    sys.exit(not SAME[0])


main()
