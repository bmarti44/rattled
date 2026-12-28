#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""TRIAL. The whole theorem step after an edit, in a process that holds the library, against fresh steps.

    loop.py OLD NEW [PROGRAM...]     as for session.py

A session is `rattle theorem --incremental`. The time of a job goes from the line that asks for it to its answer, when the
theorem is written. Each answer is compared with that of a fresh step: how it ended, its errors, and the theorem's bytes.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

PROGRAMS = sys.argv[3:] or ["small", "medium", "large"]
SOURCE = (Path(__file__).resolve().parent / "session.py").read_text()
sys.argv[3:] = ["small"]
scope = {"__name__": "session", "__file__": __file__}
exec(compile(SOURCE.replace("\n\nmain()\n", "\n"), "session.py", "exec"), scope)
PLACE, WORK, NEW = (scope[it] for it in ("PLACE", "WORK", "NEW"))
AXIOM, USE, LIB = (scope[it] for it in ("AXIOM", "USE", "LIB"))
run, commands = scope["run"], scope["commands"]
BODY = "        x + 1\n"
SAME = [True]


def words_in(folder, words, threads):
    old = str(Path(words[words.index("--output") + 1]).parent) + "/"
    words = [f"{folder}/{it[len(old):]}" if it.startswith(old) else it for it in words]
    words[words.index("--threads") + 1] = str(threads)
    return [str(NEW / "build/rattle"), *words], Path(words[words.index("--output") + 1])


def errors_of(said, folder):
    lines = [it for it in said.splitlines() if it and not it.startswith("phase\t")]
    return "\n".join(lines).replace(str(folder), "FOLDER")


def new_folder(name, start=None):
    folder = WORK / name
    scope["shutil"].rmtree(folder, ignore_errors=True)
    if start:
        run(["cp", "-a", start, folder])
    else:
        folder.mkdir()
    return folder


def fresh(words, threads, start=None):
    folder = new_folder("fresh", start)
    words, output = words_in(folder, words, threads)
    began = time.perf_counter()
    done = subprocess.run(words, capture_output=True, text=True, errors="replace", check=False)
    seconds = time.perf_counter() - began
    theorem = output.read_bytes() if done.returncode == 0 else b""
    return seconds, (done.returncode == 0, errors_of(done.stderr, folder), theorem)


class Session:
    def __init__(self, words, threads):
        self.folder = new_folder("session")
        words, self.output = words_in(self.folder, words, threads)
        self.said = WORK / "session.stderr"
        self.reads = 0
        self.stderr = self.said.open("w")
        began = time.perf_counter()
        self.process = subprocess.Popen([*words, "--incremental"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.stderr, text=True)
        self.first = self.answer(began)

    def answer(self, began):
        word = self.process.stdout.readline().strip()
        seconds = time.perf_counter() - began
        text = self.said.read_text(errors="replace")
        new, self.reads = text[self.reads:], len(text)
        if word not in ("ok", "failed"):
            print(f"THE SESSION ENDED: {word!r}, status {self.process.poll()}\n{new[-6000:]}")
            raise SystemExit(1)
        theorem = self.output.read_bytes() if word == "ok" else b""
        return seconds, (word == "ok", errors_of(new, self.folder), theorem), new

    def ask(self):
        began = time.perf_counter()
        self.process.stdin.write("\n")
        self.process.stdin.flush()
        return self.answer(began)

    def memory(self):
        """Of the session, when it has loaded."""
        rows = Path(f"/proc/{self.process.pid}/status").read_text().splitlines()
        return next(int(it.split()[1]) // 1024 for it in rows if it.startswith("VmRSS"))

    def at_rest(self):
        """Until it has loaded what the next job goes on from: no processor time in half a second."""
        def used():
            return sum(map(int, Path(f"/proc/{self.process.pid}/stat").read_text().rsplit(") ", 1)[1].split()[11:13]))
        before = -1
        while (now := used()) != before:
            before = now
            time.sleep(0.5)

    def end(self):
        self.process.stdin.close()
        self.process.wait()
        self.stderr.close()


WAYS = {
    "as before": ["TRIAL_NO_SPARE", "TRIAL_NO_PAGES"],
    "with a spare copy": ["TRIAL_NO_PAGES"],
    "with a spare copy and its pages": [],
    "with both, and one thread in antt": ["TRIAL_ANTT_THREADS"],
    "as before, and one thread in antt": ["TRIAL_NO_SPARE", "TRIAL_NO_PAGES", "TRIAL_ANTT_THREADS"],
}


def compare(what, ours, theirs):
    if ours == theirs:
        return
    SAME[0] = False
    print(f"   {what}: DIFFERS from a fresh step's: ok {ours[0]} and {theirs[0]}, theorem of {len(ours[2])} and {len(theirs[2])} bytes")
    print(f"      session said: {ours[1][:1500]}\n      fresh said: {theirs[1][:1500]}")


def middle(all_):
    all_ = sorted(all_)
    return f"{all_[len(all_) // 2]:.3f} s ({all_[0]:.3f} to {all_[-1]:.3f})"


def rows_of(marks):
    """Each phase's ms, and in brackets its page faults, and its ms in the system, of all threads."""
    rows, before = [], marks[0] if marks else None
    for mark in marks[1:]:
        ms, faults, system = 1000 * (mark[1] - before[1]), mark[2] - before[2], (mark[4] - before[4]) / 1000
        used = f" ({faults}, {system:.0f})" if faults > 200 else ""
        # (a copy counts anew)
        rows.append(f"{ms:.0f}{used if faults >= 0 and system >= 0 else ''} {mark[0]}")
        before = mark
    return "; ".join(rows)


def phases(said):
    marks = []
    for line in said.splitlines():
        if line.startswith("phase\t"):
            _, what, at, faults, own, system = line.split("\t")
            marks.append((what, float(at), int(faults), int(own), int(system)))
    names = [it[0] for it in marks]
    asked = names.index("asked for") if "asked for" in names else 0
    here = "the copy's answer is here"
    end = names.index(here, asked) + 1 if here in names[asked:] else len(names)
    before = [it for it in marks[:asked] if it[0].startswith("spare") or it[0] == "copy: begins"]
    text = rows_of(marks[asked:end])
    return text + (f"\n      before the job, ms: {rows_of(before)}" if before else "")


def children(process):
    found = []
    for task in Path(f"/proc/{process}/task").iterdir():
        found += (task / "children").read_text().split()
    return found


def spares_memory(process):
    """MiB that a waiting copy has for itself, and that it shares."""
    for child in children(process):
        rows = dict(it.split(":", 1) for it in Path(f"/proc/{child}/smaps_rollup").read_text().splitlines()[1:])
        mib = lambda name: int(rows[name].split()[0]) // 1024
        return f"a spare copy waits, with {mib('Private_Dirty')} MiB of its own and {mib('Shared_Clean') + mib('Shared_Dirty')} shared"
    return "no copy waits"


def edits(name, source, words, threads, grow=False):
    text = source.read_text()
    assert text.count(BODY) == 1
    times = {"small": 9, "medium": 3, "large": 1}[name]
    good = [text.replace(BODY, f"        x + {it}\n") for it in range(2, 2 + times)]
    bad = [text.replace(BODY, f"        x + 0 * {it}\n") for it in range(1, 1 + times)]
    source.write_text(text)
    run(["rm", "-rf", WORK / "warm"])
    seconds, _ = fresh(words, threads)
    print(f" {threads} threads: from nothing, a fresh step: {seconds:.2f} s", flush=True)
    session = Session(words, threads)
    seconds, *_ = session.first
    print(f"   the session's first answer: {seconds:.2f} s", flush=True)
    session.at_rest()
    print(f"   it holds {session.memory()} MiB", flush=True)
    for what, all_ in (("a body that passes", good), ("a body whose proof fails", bad)):
        ours, theirs = [], []
        for nth, it in enumerate(all_):
            source.write_text(it)
            taken, result, said = session.ask()
            ours.append(taken)
            if "copy: begins" not in said and "spare: goes" not in said:
                print(f"      NO COPY WAS MADE: {errors_of(said, session.folder)[:600]}")
                SAME[0] = False
            if nth == len(all_) - 1:
                print(f"      ms: {phases(said)}")
            seconds, theirs_ = fresh(words, threads)
            theirs.append(seconds)
            compare(f"{what} {nth}", result, theirs_)
        print(f"   {what}: {middle(ours)} in the session; {middle(theirs)} from nothing", flush=True)
    source.write_text(text)
    taken, result, _ = session.ask()
    compare("back to the first text", result, fresh(words, threads)[1])
    session.at_rest()
    print(f"   back to the first text: {taken:.3f} s; it holds {session.memory()} MiB; {spares_memory(session.process.pid)}", flush=True)
    if grow:
        grows(source, text, session)
    session.end()


def grows(source, text, session):
    """The process that goes on must not grow with each check."""
    sizes, times = [], []
    for nth in range(200):
        source.write_text(text.replace(BODY, f"        x + {nth % 7 + 1}\n" if nth % 3 else f"        x + 0 * {nth}\n"))
        taken, result, _ = session.ask()
        times.append(taken)
        assert result[0] == bool(nth % 3)
        sizes.append(session.memory())
    source.write_text(text)
    print(f"   200 checks: it holds {sizes[9]} MiB after 10 more, {sizes[99]} after 100, {sizes[-1]} after 200", flush=True)
    print(f"   each asked as soon as the last was answered: {middle(times)}", flush=True)
    if sizes[-1] > 1.1 * sizes[9]:
        print("   IT GROWS")
        SAME[0] = False


def isolation(source, words):
    """A job must not learn what another one stated."""
    lib = source / "proofs/Lib.antt"
    cases = {"plain": "", "axiom": AXIOM, "both": f"{AXIOM}\n\n{USE}", "use": USE}
    answers = {}
    for case, it in cases.items():
        lib.write_text(LIB.replace("-- HERE", it))
        answers[case] = fresh(words, 1)[1]
    lib.write_text(LIB.replace("-- HERE", ""))
    session = Session(words, 1)
    compare("the first", session.first[1], answers["plain"])
    accepted = []
    for case in ("axiom", "use", "both", "use", "plain", "axiom", "use", "plain"):
        lib.write_text(LIB.replace("-- HERE", cases[case]))
        _, result, _ = session.ask()
        compare(case, result, answers[case])
        accepted += [case] if result[0] else []
    print(f" isolation: accepted {accepted}")
    SAME[0] &= accepted == ["plain", "plain"]
    session.end()


def main():
    PLACE.mkdir(exist_ok=True)
    scope["shutil"].rmtree(WORK, ignore_errors=True)
    (WORK / "programs").mkdir(parents=True)
    texts, programs = scope["texts"](), {}
    for name in ("small", "medium", "large"):
        source = WORK / "programs" / f"{name}.rt"
        source.write_text(texts[name])
        programs[name] = (source, commands(source))
    folder = WORK / "programs/proofs"
    for it in ("src", "proofs"):
        (folder / it).mkdir(parents=True)
    (folder / "src/main.rt").write_text(texts["small"])
    (folder / "proofs/Lib.antt").write_text(LIB)
    programs["proofs"] = (folder, commands(folder))
    if scope["OLD"] != NEW:
        scope["adopt"](programs["small"][1])
    os.environ["TRIAL_PHASES"] = "1"
    isolation(*programs["proofs"])
    for name in PROGRAMS:
        print(f"== {name}: {len(texts[name].splitlines())} lines", flush=True)
        ways = list(WAYS) if name == "small" else ["as before", "with a spare copy and its pages"] if name == "medium" else ["with a spare copy and its pages"]
        for way in ways:
            print(f" --- {way}")
            os.environ.update(dict.fromkeys(WAYS[way], "1"))
            for threads in (4, 1):
                edits(name, *programs[name], threads, grow=name == "small" and threads == 4)
            for it in WAYS[way]:
                del os.environ[it]
    print("all answers are those of fresh steps" if SAME[0] else "SOME ANSWERS DIFFER")
    sys.exit(not SAME[0])


main()
