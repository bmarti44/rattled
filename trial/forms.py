#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Compare theorem checks on one Linux worker with the same compiler and library.

Use the release folder with build/rattle and build/release. Use --busy only on a dedicated
worker. It measures both quiet and busy runs. With --fixture, only check the source edits.
Run 'small --series all' for changes to the program, its imports and its size, with two
sessions and a fresh step over every text. Separately, run 'large --series bodies' to
time edits of one function in a large program without rebuilding all its siblings.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from statistics import median

SPEED = Path(__file__).resolve().parent.parent / "tools/ci/speed"
BODY = "        x + 1\n"
CONTRACT = "        ensures { x < result }\n    {\n        // first\n"
SAME = [True]
ADDED = """
mod added {
    fn low(x: usize) -> usize
        requires { x < 100 }
        ensures { x < result }
    {
        // first
        x + 1
    }

    pub fn high(x: usize) -> usize
        requires { x < 100 }
        ensures { x < result }
    {
        low(x)
    }
}
"""
CALL = """    let count = std::env::args().count();
    if count < 100 && added::high(count) == 77 {
        return;
    }
"""


def program(size):
    names = sorted(it.stem for it in SPEED.glob("*.rs"))
    if size == "small":
        text = (SPEED / "bodies.rs").read_text()
        head, body = text.split("pub fn main() {\n")
        text = head + "pub fn main() {\n" + CALL + body
    else:
        copies = 1 if size == "medium" else 10
        modules = [f"{name}_{copy}" for copy in range(copies) for name in names]
        text = "".join(f"mod {it} {{\n{(SPEED / it.rpartition('_')[0]).with_suffix('.rs').read_text()}}}\n" for it in modules)
        calls = "".join(f"    if chosen == {number} {{\n        {it}::main();\n    }}\n" for number, it in enumerate(modules, 1))
        text += "fn main() {\n    let chosen = std::env::args().count();\n" + CALL + calls + "}\n"
    # The attribute of a crate comes behind its `//!` lines.
    head = re.match(r"((?://.*\n|\n)*)", text)[1] if size == "small" else ""
    return head + "#![dialect(Rust)]\n" + text[len(head):] + ADDED


def commands(source):
    """Have the release give the theorem command. Only the measured runs that ask for it keep proofs."""
    copy = WORK / "rattle"
    (copy / "build").mkdir(parents=True)
    shutil.copy(RELEASE / "rattle-run", copy)
    (copy / "build/release").symlink_to(RELEASE / "build/release")
    seen = WORK / "seen"
    seen.mkdir()
    wrapper = copy / "build/rattle"
    wrapper.write_text("""#!/bin/bash
printf '%s\\0' "$@" > "$SEEN/$1"
exit 1
""")
    wrapper.chmod(0o755)
    run = subprocess.run([copy / "rattle-run", "--disk-cache=off", "--output", seen / "made", source],
                         env={**os.environ, "SEEN": str(seen)}, capture_output=True, text=True, check=False)
    if not (seen / "theorem").is_file():
        raise RuntimeError(f"could not get a theorem command: {run.stderr[-1200:]}")
    words = (seen / "theorem").read_text().split("\0")[:-1]
    assert words[0] == "theorem" and "--threads" in words
    assert not {"--keeps-proofs", "--incremental", "--holds-library"}.intersection(words)
    return words


def words_in(folder, words, threads):
    old = str(Path(words[words.index("--output") + 1]).parent) + "/"
    words = [f"{folder}/{it[len(old):]}" if it.startswith(old) else it for it in words]
    words[words.index("--threads") + 1] = str(threads)
    return [str(RELEASE / "build/rattle"), *words], Path(words[words.index("--output") + 1])


def errors_of(said, folder):
    return said.replace(str(folder), "FOLDER")


def new_folder(name, start=None):
    folder = WORK / name
    shutil.rmtree(folder, ignore_errors=True)
    if start:
        shutil.copytree(start, folder)
    else:
        folder.mkdir()
    return folder


def theorem_at(output, accepted):
    """A refused step must have removed even a previous result in the same folder."""
    if not accepted:
        if output.exists() or output.is_symlink():
            raise RuntimeError(f"{output}: a failed step left a theorem")
        return b""
    if output.is_symlink() or not output.is_file() or not output.stat().st_size:
        raise RuntimeError(f"{output}: an accepted step left no ordinary theorem")
    return output.read_bytes()


def fresh(words, threads, start=None):
    folder = new_folder("fresh", start)
    words, output = words_in(folder, words, threads)
    began = time.perf_counter()
    done = subprocess.run(words, capture_output=True, text=True, errors="replace", check=False)
    seconds = time.perf_counter() - began
    if done.returncode not in (0, 1):
        raise RuntimeError(f"compiler exited with {done.returncode}: {done.stderr[-1000:]}")
    theorem = theorem_at(output, done.returncode == 0)
    return seconds, (done.returncode == 0, errors_of(done.stderr, folder), theorem)


class Session:
    def __init__(self, words, threads):
        self.folder = new_folder("session")
        words, self.output = words_in(self.folder, words, threads)
        self.said = WORK / "session.stderr"
        self.reads = 0
        self.stderr = self.said.open("w")
        began = time.perf_counter()
        self.process = subprocess.Popen([*words, "--incremental", "--holds-library"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.stderr, text=True)
        self.first = self.answer(began)

    def answer(self, began):
        word = self.process.stdout.readline().strip()
        seconds = time.perf_counter() - began
        text = self.said.read_text(errors="replace")
        new, self.reads = text[self.reads:], len(text)
        if word not in ("ok", "failed"):
            print(f"THE SESSION ENDED: {word!r}, status {self.process.poll()}\n{new[-6000:]}")
            raise SystemExit(1)
        self.accepted = word == "ok"
        theorem = theorem_at(self.output, self.accepted)
        return seconds, (word == "ok", errors_of(new, self.folder), theorem), new

    def ask(self):
        began = time.perf_counter()
        self.process.stdin.write("\n")
        self.process.stdin.flush()
        return self.answer(began)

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
        status = self.process.wait()
        self.stderr.close()
        if status != (0 if self.accepted else 1):
            raise RuntimeError(f"unexpected final status {status}: {self.said.read_text()[-1000:]}")


def compare(what, ours, theirs):
    if ours == theirs:
        return
    SAME[0] = False
    print(f"   {what}: DIFFERS from a fresh step's: ok {ours[0]} and {theirs[0]}, theorem of {len(ours[2])} and {len(theirs[2])} bytes")
    print(f"      the theorems' bytes are {'the same' if ours[2] == theirs[2] else 'NOT the same'}")
    print(f"      session said: {ours[1][:1500]}\n      fresh said: {theirs[1][:1500]}")


def middle(all_):
    all_ = sorted(all_)
    return f"{median(all_):.3f} s ({all_[0]:.3f} to {all_[-1]:.3f})"


class Records(Session):
    """The other form. It names functions before each answer, in four lines."""

    def __init__(self, words, threads):
        self.folder = new_folder("records")
        ours, self.output = words_in(self.folder, words, threads)
        self.said = WORK / "records.stderr"
        self.reads, self.named = 0, []
        self.stderr = self.said.open("w")
        began = time.perf_counter()
        self.process = subprocess.Popen([*ours, "--incremental"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.stderr, text=True)
        self.first = self.answer(began)

    def answer(self, began):
        self.named = [self.process.stdout.readline().strip() for _ in range(4)]
        for prefix, line in zip(("made:", "moved:", "fixed:", "again:"), self.named):
            if not line.startswith(prefix):
                raise RuntimeError(f"unexpected records line {line!r}: {self.said.read_text()[-1000:]}")
        return super().answer(began)


def kept(words, threads, start):
    """A new process with the files of an earlier step. They are copied before the time begins."""
    folder = new_folder("kept", start)
    ours, output = words_in(folder, words, threads)
    began = time.perf_counter()
    done = subprocess.run([*ours, "--keeps-proofs"], capture_output=True, text=True, errors="replace", check=False)
    seconds = time.perf_counter() - began
    if done.returncode not in (0, 1):
        raise RuntimeError(f"compiler exited with {done.returncode}: {done.stderr[-1000:]}")
    return seconds, (done.returncode == 0, errors_of(done.stderr, folder), theorem_at(output, done.returncode == 0))


def ours_now():
    """MiB of all our processes at this moment, with a shared page counted once."""
    total = 0
    for it in Path("/proc").iterdir():
        if not it.name.isdigit():
            continue
        try:
            if os.readlink(it / "exe") == str((RELEASE / "build/rattle").resolve()):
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
    try:
        does()
    finally:
        is_over.set()
        looker.join()
    return max(found)


def alone(text, source, words, threads):
    """Memory of each form, with nothing else of ours there."""
    source.write_text(text)
    for what, kind in (("copies", Session), ("records", Records)):
        source.write_text(text)
        session = kind(words, threads)
        session.at_rest()
        rest = ours_now()

        def steps(session=session):
            for number in (901, 902, 903):
                source.write_text(text.replace(BODY, f"        x + {number}\n"))
                session.ask()
            session.at_rest()
        most = most_of(steps)
        print(f"   memory, {what}: {rest} MiB at rest, at most {most} MiB in three steps, {ours_now()} MiB after them", flush=True)
        session.end()
    source.write_text(text)
    print(f"   memory, new: at most {most_of(lambda: fresh(words, threads))} MiB", flush=True)


@contextmanager
def workload(busy):
    others = []
    try:
        if busy:
            for _ in range(os.cpu_count() or 1):
                work = "import os, sys\nwhile os.getppid() == int(sys.argv[1]): pass"
                others.append(subprocess.Popen([sys.executable, "-I", "-c", work, str(os.getpid())]))
        yield
    finally:
        for process in others:
            process.terminate()
            process.wait()


def contract_change(text, bound):
    """An added bound needs an ensures clause of its own."""
    clause = "        ensures { x < result }"
    both = clause + f"\n        ensures {{ result ≤ x + {bound} }}"
    return text.replace(CONTRACT, CONTRACT.replace(clause, both))


def edits(text, source, words, threads, rounds):
    kinds = {
        "one body": lambda it: text.replace(BODY, f"        x + {it}\n"),
        "one body, wrong": lambda it: text.replace(BODY, f"        x + 0 * {it}\n"),
        "one contract": lambda it: contract_change(text, it),
        "one line at the top": lambda it: text.replace("#![dialect(Rust)]\n", "#![dialect(Rust)]\n" + "// more\n" * (it % 40 + 1)),
    }
    source.write_text(text)
    began = kept(words, threads, None)
    assert began[1][0], began[1][1][:3000]
    start = new_folder("start", WORK / "kept")
    sessions = {"copies": Session(words, threads), "records": Records(words, threads)}
    for what, session in sessions.items():
        compare(f"{what} first", session.first[1], fresh(words, threads)[1])
    print("   first answer: " + ", ".join(f"{what} {it.first[0]:.2f} s" for what, it in sessions.items()), flush=True)
    number = 10
    for kind, edit in kinds.items():
        times = {}
        for turn in range(rounds):
            for moment, wait in (("ready", None), ("1 s after", 1), ("at once", 0)):
                # Each session sees the same edits in the same order. Alternate which goes first.
                number += 1
                changed = edit(number)
                order = list(sessions.items())
                for what, session in order if turn % 2 else reversed(order):
                    session.at_rest()
                    if wait is not None:
                        # (an answer comes first, and the time is counted from it)
                        source.write_text(text.replace(BODY, f"        x + {number + 1000}\n"))
                        _, before, _ = session.ask()
                        if not before[0]:
                            raise RuntimeError(f"{what}: refused the preceding edit: {before[1][:1000]}")
                        time.sleep(wait)
                    source.write_text(changed)
                    seconds, answer, said = session.ask()
                    times.setdefault((what, moment), []).append(seconds)
                    new = fresh(words, threads)
                    times.setdefault(("new", ""), []).append(new[0])
                    compare(f"{what}, {kind}, {moment}", answer, new[1])
                    if new[1][0] != (kind != "one body, wrong"):
                        raise RuntimeError(f"{kind} produced an unexpected answer: {new[1][1][:1000]}")
                    if "ran again" in said:
                        print(f"   A STEP RAN AGAIN: {said[-400:]}")
            seconds, answer = kept(words, threads, start)
            times.setdefault(("new, kept", ""), []).append(seconds)
            compare(f"new, kept, {kind}", answer, new[1])
        print(f"   {kind}{'' if new[1][0] else ' (refused)'}: made again: {len(sessions['records'].named[0].split()) - 1}", flush=True)
        for (what, moment), all_ in sorted(times.items()):
            print(f"      {what}{', ' if moment else ''}{moment}: {middle(all_)}", flush=True)
    for it in sessions.values():
        it.end()
    source.write_text(text)


def equal(text, source, words, threads):
    """Other edits of the same program, including a syntax error and a wrong contract."""
    ensures = lambda it: text.replace(CONTRACT, CONTRACT.replace("x < result", it))
    all_ = [text.replace(BODY, "        x + 500\n"), text.replace(BODY, "        x +\n"), text.replace(BODY, "        x\n"), ensures("result ≡ x + 1"), ensures("result ≡ x + 2"),
            text + "\nmod more {\n    pub fn a(it: Option<u8>) -> u8 { it.unwrap_or(3) }\n}\n",
            text + "\nmod more {\n    pub fn a(x: usize) -> usize {\n        let mut it = std::collections::BTreeMap::new();\n        it.insert(x, 1usize);\n        it.len()\n    }\n}\n", text]
    source.write_text(text)
    session = Session(words, threads)
    compare(f"the first, {threads} threads", session.first[1], fresh(words, threads)[1])
    passed = []
    for number, it in enumerate(all_):
        source.write_text(it)
        answer = session.ask()[1]
        compare(f"edit {number}, {threads} threads", answer, fresh(words, threads)[1])
        passed.append(answer[0])
    session.end()
    print(f"   {threads} threads, {len(all_)} other edits, each beside a new process; which pass: {passed}", flush=True)
    SAME[0] &= passed == [True, False, False, True, False, True, True, True]
    source.write_text(text)


EMPTY = "#![dialect(Rust)]\nfn main() {}\n"
IMPORTS = """
mod tables {
    use std::collections::BTreeMap;

    pub fn two(x: usize) -> usize {
        let mut table = BTreeMap::new();
        table.insert(x, 1usize);
        table.insert(x / 2, 2usize);
        table.len()
    }
}
"""
NEEDS = "    fn low(x: usize) -> usize\n        requires { x < 100 }\n"


# The cases come from trial/library-held-marks at 467e73930c. This comparison runs
# both sessions, using a single compiler with the usual checks and no instrumentation.
def changed_sources(text):
    """Edits of the small program, each of the text as it was: some hold, some don't."""
    assert text.count(BODY) == text.count(CONTRACT) == text.count(NEEDS) == 1

    def body(it):
        return text.replace(BODY, f"        {it}\n")

    def ensures(it):
        return text.replace(CONTRACT, CONTRACT.replace("x < result", it))

    def requires(it):
        return text.replace(NEEDS, NEEDS.replace("x < 100", it))

    def more(it):
        return text + f"\nmod more {{\n{it}\n}}\n"

    bodies = [
        "x + 2",
        "x + 77",
        "1 + x",
        "x",
        "x - 1",
        "x * 2",
        "2 * x + 1",
        "(x + 1) + 0",
        "{ let y = x; y + 1 }",
        "if x == 5 { 6 } else { x + 1 }",
        "if x == 5 { 5 } else { x + 1 }",
        "100",
        "99",
        "x | 128",
        "low(x)",
        "high(x)",
        "x +",
        "true",
        "y + 1",
        "x as u8 as usize + 1",
        "x + 1 // other",
    ]
    contracts = [
        "result ≡ x + 1",
        "result ≡ x + 2",
        "x ≤ result",
        "result ≤ 100",
        "result < 100",
        "x < result }\n        ensures { result ≤ 100",
        "\u22a4",
        "⊥",
        "x < y",
        "x <",
    ]
    needs = ["x < 101", "x < 99", "\u22a4", "⊥", "x < 100 }\n        requires { x < 50", "x ≡ 3"]
    added = [
        "pub fn a() -> usize { 1 }",
        "pub fn a() -> usize { b() }",
        "pub struct S { pub a: usize }\n    pub fn s(it: &S) -> usize { it.a }",
        "pub fn a(it: &[u8]) -> u8 { it[0] }",
        "pub fn a(it: Option<u8>) -> u8 { it.unwrap_or(3) }",
        "pub fn a(it: &str) -> usize { it.len() }",
        "pub fn a(it: Vec<u8>) -> usize\n        ensures { result ≡ 0 }\n    { it.len() }",
        "pub enum E { A, B(u8) }",
        "pub trait T { fn f(&self) -> u8; }",
        "pub fn a<T: Clone>(it: &T) -> T { it.clone() }",
    ]
    lines = [
        text + "\n// One more line at the end.\n",
        text.replace("#![dialect(Rust)]\n", "#![dialect(Rust)]\n// One more line.\n"),
        text.replace("// first", "// other"),
    ]
    all_ = [*map(body, bodies), *map(ensures, contracts), *map(requires, needs), *map(more, added), *lines]
    assert len(all_) == 50 and len(set(all_)) == 50, (len(all_), len(set(all_)))
    # Check representative answers explicitly, including a false contract, a wrong
    # body and a syntax error. Keep every other case as a comparison with a fresh run.
    known = {
        body("x + 2"): True,
        body("x"): False,
        body("x +"): False,
        body("true"): False,
        ensures("result ≡ x + 2"): False,
        ensures("result ≡ x + 1"): True,
        ensures("x < y"): False,
        more("pub fn a() -> usize { 1 }"): True,
    }
    assert set(known) <= set(all_)
    return [(text, True), *((case, known.get(case)) for case in all_), (text, True)]


def series_cases(asked, text):
    """Each list starts and ends with a known good program."""
    result = {}
    if asked == "bodies":
        if text.count(BODY) != 1:
            raise ValueError("the program must contain one body to edit")
        # Keep the same line and width. Each edit changes a single digit. The last undoes it.
        result["bodies"] = [(text.replace(BODY, f"        x + {n}\n"), True) for n in (1, 2, 3, 4, 1)]
    if asked in ("all", "edits"):
        result["edits"] = changed_sources(text)
    if asked in ("all", "imports"):
        result["imports"] = [(it, True) for it in (text, text + IMPORTS, text, text + IMPORTS, text)]
    if asked in ("all", "sizes"):
        large, medium = program("large"), program("medium")
        result["empty first"] = [(it, True) for it in (EMPTY, large, EMPTY, medium, text)]
        result["large first"] = [(it, True) for it in (large, EMPTY, text, medium)]
    assert result
    for name, changes in result.items():
        print(f"   {name}: {len(changes)} texts in sequence, each checked in two sessions and a new process", flush=True)
    return result


def comparisons(changes, source, words, threads, *, bodies=False):
    """From the same immutable texts, compare both processes with a new one after every edit."""
    source.write_text(changes[0][0])
    sessions = {"copies": Session(words, threads), "records": Records(words, threads)}
    samples = {name: [] for name in ("fresh", *sessions)}
    initial = []
    edited = []
    try:
        for number, (text, expected) in enumerate(changes):
            if number:
                source.write_text(text)
            seconds, clean = fresh(words, threads)
            if expected is not None and expected != clean[0]:
                raise RuntimeError(f"edit {number}: a fresh run should have passed: {expected}. It said: {clean[1][:2000]}")
            if not clean[0] and (not clean[1] or "compiler bug" in clean[1]):
                raise RuntimeError(f"edit {number}: missing diagnostic or compiler bug: {clean[1][:2000]}")
            times = {"fresh": seconds}
            order = reversed(sessions) if bodies and number % 2 else sessions
            for name in order:
                session = sessions[name]
                taken, found, _ = session.first if not number else session.ask()
                compare(f"{name}, edit {number}", found, clean)
                times[name] = taken
            if source.read_text() != text:
                raise RuntimeError(f"edit {number}: the source changed during the comparison")
            outcome = f"ok, {len(clean[2])} bytes" if clean[0] else "refused"
            made = sessions["records"].named[0].split()[1:]
            elapsed = ", ".join(f"{name} {times[name]:.3f}" for name in samples)
            print(f"   {number}: {outcome}, made {len(made)}, seconds: {elapsed}", flush=True)
            if bodies:
                if not number:
                    initial = made
                    continue
                if len(made) != 1 or len(initial) < 2 or made[0] not in initial or (edited and made != edited):
                    raise RuntimeError(f"edit {number}: expected just the same function to be made again, got {made}")
                edited = made
                for name, measured in samples.items():
                    measured.append(times[name])
    finally:
        for session in sessions.values():
            session.end()
    if bodies and SAME[0]:
        print(f"   {edited[0]} alone made again, {len(initial)} functions at first")
        for name, times in samples.items():
            print(f"      {name}, four edits after opening: {middle(times)}")


def main():
    global RELEASE, WORK
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("size", choices=("small", "medium", "large"))
    parser.add_argument("--threads", type=int, choices=(1, 4), default=4)
    parser.add_argument("--rounds", type=int)
    parser.add_argument("--busy", action="store_true")
    parser.add_argument("--fixture", action="store_true")
    parser.add_argument(
        "--series",
        choices=("edits", "imports", "sizes", "all", "bodies"),
        help="compare longer sequences of edits, independently of the timed runs",
    )
    args = parser.parse_args()
    if args.rounds is not None and args.rounds < 1:
        parser.error("--rounds needs a positive number")
    RELEASE = args.release.resolve()
    text = program(args.size)
    assert text.count(BODY) == text.count(CONTRACT) == 1 and "#![dialect(Rust)]\n" in text
    changed = contract_change(text, 23)
    assert changed.count("ensures { x < result }\n        ensures { result ≤ x + 23 }") == 1
    assert len(changed.splitlines()) == len(text.splitlines()) + 1
    print(f"{args.size}, {len(text.splitlines())} lines, {args.threads} threads", flush=True)
    if args.series and (args.rounds is not None or args.busy):
        parser.error("--series takes neither --rounds nor --busy")
    if args.series and args.series != "bodies" and args.size != "small":
        parser.error("only --series bodies can start with medium or large")
    cases = series_cases(args.series, text) if args.series else {}
    if args.fixture:
        return
    if not sys.platform.startswith("linux"):
        parser.error("copies of a process need Linux")
    rounds = args.rounds or {"small": 7, "medium": 5, "large": 3}[args.size]
    with tempfile.TemporaryDirectory(prefix="rattle-forms-") as folder:
        WORK = Path(folder)
        source = WORK / f"{args.size}.rt"
        source.write_text(text)
        words = commands(source)
        if cases:
            for name, changes in cases.items():
                print(f"== {name}", flush=True)
                comparisons(changes, source, words, args.threads, bodies=name == "bodies")
        else:
            alone(text, source, words, args.threads)
            equal(text, source, words, args.threads)
            for busy in (False, True) if args.busy else (False,):
                print("busy" if busy else "quiet", flush=True)
                with workload(busy):
                    edits(text, source, words, args.threads, rounds)
    if not SAME[0]:
        sys.exit("the answers differ")
    print("All answers agree with a fresh check.")


if __name__ == "__main__":
    main()
