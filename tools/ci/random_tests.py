#!/usr/bin/env python3
"""Makes random programs, runs each in every way that has to agree, and compares what they print.

    tools/ci/random_tests.py night TOOLS SEED MINUTES   every topic, with seeds from this one on, for so long
    tools/ci/random_tests.py one TOOLS SEED TOPIC       one program again
    tools/ci/random_tests.py sum MACHINES FOLDER        adds up what so many machines found in a night

TOOLS has the compiler, the generator and the built library. What is found goes to the folder "random".

Most lines of a new program are wrong. Those that a compiler refuses are blanked until it accepts the rest, and a
night says how often it gave each reason, since a line that is right may be among them. In one program of four, Rattle
only gets what Rust takes. So there, under "Only Rattle", every line was right in Rust. A topic's program has 100 small
cases, and each runs in a process of its own. A comparison is one case, or one program without a topic, that ran to its
end both without optimization and in one other way.

Rust doesn't get a case that says ONLY_RATTLE. A case of the topic "faults" goes wrong on purpose, and may only return,
panic with a message, or say that it ran out of memory if it asks for more than there can be. So any other ending is a
finding, even if all ways agree on it. A night counts the cases that a check stopped, by the kind of fault that the reason
on standard error names, and each kind has to have happened. Only those count that Rust stopped too.

Where Rust disagrees, KNOWN may explain it by rows of docs/known-problems.csv that are open or a limit. All else is
new, and fails.
"""

import csv
import functools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RANDOM = ROOT / "rattle/tests/random"
LIBRARY = ["core", "os", "access", "heap", "global", "alloc", "std"]
NAMED = ["core", "std", "access"]  # those that a program may name
PLAIN = "plain"  # the programs of two crates, which have no topic
# Not foreign: its functions need Rust's linker, and the interpreter runs no foreign code.
TOPICS = re.findall(r"^mod (?!foreign;)(\w+);", (RANDOM / "src/topics.rt").read_text(encoding="utf-8"), re.MULTILINE)
# Nothing proves these programs. It is on the line of the dialect, so a crate's other lines keep their numbers.
ALLOWED = "#![allow(unproved_code)]"
DIALECT = f"#![dialect(Rust)] {ALLOWED}"
ONLY_RATTLE = "// only Rattle"
TWIN = "// twin: "  # before the line that Rust gets instead
# Lines that stay. Rust blames the first if it refused the library, and without the others all cases would go.
USE_LIBRARY = "use library::*;"
RUN, RUN_END = "pub fn run(case: u32) { match case {", "_ => {} } } // the end of `run`"

BUILDS = {"unoptimized": ["--baseline"], "dev": [], "O3": ["-O3"], "unchecked": ["-O3", "--unchecked"]}
WAYS = ["dev", "O3", "unchecked", "interpreter", "Rust"]  # each is compared with "unoptimized"
# How a run ends that got to its end. Any other ending, such as "ran out of time", allows no comparison.
FINISHED = ("returned ", "panicked", "died ", "faulted: ", "deadlocked")
NO_MESSAGE = "died without a message"
CLEAR = ("returned ", "panicked")  # those that the topic "faults" allows

with (ROOT / "docs/known-problems.csv").open(encoding="utf-8") as rows:
    STANDING = {row["id"] for row in csv.DictReader(rows) if row["status"] in ("open", "limit")}
DROPS = r"(?:^drop #\d+\n)+", lambda drops: "".join(sorted(drops[0].splitlines(keepends=True)))


def drop_of(clone):
    """The line that a clone's drop logs."""
    return f"drop #{int(clone.partition('#')[2]) + 1000}" if clone.startswith("clone #") else None


def without_comparing(ours, rust):
    """Leaves out what an iterator's `eq` or `ne` does before it knows the result, if Rust asked for no elements there.

    That is each `eq` and each call of a closure, and each clone, or new value that Rust hasn't, with its drop. The other
    drops may come in another order. Values that are made later have lower numbers in Rust, by one for each that it hasn't.
    """
    # Each line that isn't about a value, with the lines before it that are.
    ours, rust = texts = [re.findall(r"((?:(?:clone|eq|drop|call|new) .*\n)*)(.*\n?)", text) for text in (ours, rust)]
    if len(ours) == len(rust):
        gone = []  # the numbers of the values that only ours made, each as it is without those before it here
        for at, (_, line) in enumerate(ours):
            ours[at] = tuple(re.sub(r"#(\d+)", lambda found: numbered(int(found[1]), gone), text) for text in ours[at])
            has_result = line == "false: bool\n" and ours[at + 1] in (("", "true: bool\n"), ("", "false: bool\n"))
            if has_result and not re.search("^(eq|call) ", rust[at][0], re.MULTILINE):
                others = re.findall("^new .*", rust[at][0], re.MULTILINE)
                for text in texts:
                    text[at] = without_elements(text[at][0], others, gone), text[at][1]
    return ["".join(events + line for events, line in text) for text in texts]


def numbered(number, gone):
    """The number of a value, or of its clone, without the values that are gone. One of those has none that Rust could show."""
    for value in gone:
        if number % 1000 == value:
            return f"#{number} is gone"
        number -= number % 1000 > value
    return f"#{number}"


def without_elements(events, others, gone):
    """The events, sorted, without those of the elements that a comparison asked for. Adds the numbers of new ones to `gone`."""
    lines, numbers = [line for line in events.splitlines() if not line.startswith(("eq ", "call "))], []
    for made in [line for line in lines if re.fullmatch(r"(new .*|clone )#\d+", line) and line not in others]:
        drop = drop_of(made) or re.sub("^new .*#", "drop #", made)
        if drop in lines:
            lines.remove(made)
            lines.remove(drop)
            if made.startswith("new "):
                numbers.append(int(made.rpartition("#")[2]))
    gone += sorted(numbers, reverse=True)
    return "".join(f"{line}\n" for line in sorted(lines))


def without_unused_clones(ours, rust):
    """Leaves out each clone of ours, or pair of clones, that is dropped at once, where Rust doesn't have the same."""
    lines, others, kept = ours.split("\n"), rust.split("\n"), []
    while lines:
        for count in (1, 2):
            unused = lines[: 2 * count]
            if unused[count:] == [drop_of(clone) for clone in unused[:count]] and others[: 2 * count] != unused:
                del lines[: 2 * count]
                break
        else:
            kept.append(lines.pop(0))
            others = others[1:]
    return "\n".join(kept), rust


def without_heap_order(ours, rust):
    """Leaves out each comparison. Names an element by its value if both drop the same ones, since equal ones may swap."""
    kept = [re.sub(r"^(partial_)?cmp #\d+ #\d+\n", "", text, flags=re.MULTILINE) for text in (ours, rust)]
    if len({tuple(sorted(re.findall(r"^drop #\d+$", text, re.MULTILINE))) for text in kept}) > 1:
        return kept
    # A clone's number is that of its original and 1000.
    values = {int(number): value for value, number in re.findall(r"^new (\d+)#(\d+)$", ours, re.MULTILINE)}
    return [re.sub(r"#(\d+)", lambda number: f"#{values.get(int(number[1]) % 1000, number[1])}", text) for text in kept]


def with_ended(ours, rust):
    """Takes Rust's text for ours if it only shows an iterator where ours has a `Fuse` that dropped it."""
    ended = re.escape("Fuse { iter: None }")
    same = re.fullmatch(re.escape(ours).replace(ended, r"Fuse \{ iter: (?:None|Some\(.*\)) \}"), rust)
    return (rust, rust) if same else (ours, rust)


def drops_before_guard(source, ours, rust):
    """RT11 also shows when take_while refuses the clone and Fuse drops the original before its Guard.

    In support.rt the guard says 6 when borrowed, 4 when dropped. Only the order of the last two drops may differ.
    """
    repeat = re.search(
        r"let mut x = std::iter::repeat_n\(loud\((\d)\),[2-9]\)\.take_while\(\{\|v\| "
        r"\{ +key\((\d+), &v\) == (\d) \} \}\)\.fuse\(\);",
        source,
    )
    if not repeat or repeat[1] == repeat[3] or "Guard(x).next();" not in source:
        return False
    value, call, _ = repeat.groups()
    # The repeated value is the first one made. Its first clone has number 1001. Both have to be dropped exactly here.
    cloned = f"\n6\nclone #1\ncall {call} {value}#1001\ndrop #1001\n"
    end = "false: bool\nNone: Option<Loud>\n0 live\n"
    before, seen, after = ours.partition(cloned)
    return (
        before.startswith(f"returned 0\nnew {value}#1\n")
        and "\ndrop #1\n" not in before
        and bool(seen)
        and after == "drop #1\n4\n" + end
        and rust == before + cloned + "4\ndrop #1\n" + end
    )


BACKWARD_SPLIT = r"\.split_inclusive\(\|c:char\|asked\((\d+),c\).*\.(?:rev|next_back)\(\)"


def without_last_asked(ours, rust):
    """Leaves out the one character that only Rust's closure saw, and then the one that ours saw a second time.

    The line after each has to be the one that the other side has there.
    """
    lines, others = ours.split("\n"), rust.split("\n")

    def one_more(some, other):
        at = next((index for index, pair in enumerate(zip(some, other)) if pair[0] != pair[1]), 0)
        return at if some[at + 1 : at + 2] == other[at : at + 1] and some[at].startswith("asked ") else 0

    if last := one_more(others, lines):
        del others[last]
        again = one_more(lines, others)
        # (it asks again last of all before it gives a piece)
        if lines[again] in lines[last - 1 : again] and "&str" in lines[again + 1]:
            del lines[again]
    return "\n".join(lines), "\n".join(others)


# For each known problem, what a program has to have for it to show, and what it changes in the output: the text that
# this finds, and what to put there so that both sides are the same. Or a function makes them so, from ours and Rust's.
KNOWN = {
    "FE29": (r"\[\.\., [^\]\n]+, [^\]\n]+\]", *DROPS),
    "FE40": (r"(^|\{ |\)\] )\[.*\].*=>|\blet \[", *DROPS),
    "RT1": (r"\.strip_(prefix|suffix)\(", r"^eq (#\d+) (#\d+)$", lambda eq: "eq " + " ".join(sorted(eq.groups()))),
    "RT2": (r"\bArc::new[^\0]*\w==\w", r"^eq (#\d+) \1\n", ""),
    "RT3": (r"\bBinaryHeap::", without_heap_order),
    "RT4": (
        r"\{x:#?\?\}",
        r'^".*\b(Once|FlattenCompat) \{.*": String$|^".*\bItem \{ opt: .*": String$|\bStepBy \{( |\\n +)iter: \d+\.\.\d+',
        "an iterator",
    ),
    "RT5": (BACKWARD_SPLIT, without_last_asked),
    "RT6": (r"\.take\(\d+\)\.rev\(\)", *DROPS),
    # An argument that is a reference is none of an iterator's. No program has `(&mut x).eq(..)`.
    "RT7": (r"\bx\.(eq|ne)\((?![&\"])", without_comparing),
    "RT12": (
        r"\brepeat_n\([^\0]*\.(count|nth|skip|step_by|take\(\d+\)[^\0]*\.(next_back|rev|rfind|rfold|rposition))\(",
        without_unused_clones,
    ),
    "RT11": (r"\.fuse\(\)", with_ended),  # the last, since it compares all of both texts
}
ASKS_TOO_MUCH = re.compile(r"(\b(reserve|repeat|with_capacity)\(|\bvec!\[[^;\n]*; )(i\()?usize::MAX")

REFUSED = "a line went for "  # before each reason of a compiler's
COMPILING = 120  # seconds for one step of a compiler
RUNNING = 10  # seconds for one run
WHOLE = 90  # minutes on each machine. A shorter run is a trial, and has to meet none of the minimums below.
NIGHT = 300_000  # comparisons that a night has to finish. The first ones finished 390,000 to 720,000.

STOPPED = "stopped as in Rust: "  # before the reason of each case of "faults" that a check stopped
STOPPED_ALONE = "stopped without Rust's word: "
# The kinds of faults, each with what tells its reasons from the library's others, and how many cases a night needs.
# Four machines gave 1145, 1220 and 848 in 75 minutes. Of the last, 363 were an `unwrap`. A night of 90 minutes has about
# 436 of those, which alone is too few.
KINDS = {
    "a bad index or range": (r"\bindex\b|\brange (end|out|start)|mid > len|char boundary", 600),
    "a result that doesn't fit": (r"^(?!.*zero).*(overflow|with loss)", 600),
    "a broken requirement of the library": ("", 500),
}
OTHER = "another reason"  # a text of the program itself, or one that `library_reasons` misses


class Stuck(Exception):
    """A compiler crashed, ran out of time, or refused a program without blaming a line of it. Has that and a report."""


# ---- Programs


class Program:
    """The lines of each crate. A blanked line stays as an empty one, so the others keep their numbers."""

    def __init__(self, seed, topic, crates, only_rattle=frozenset()):
        self.seed, self.topic, self.crates, self.only_rattle = seed, topic, crates, only_rattle
        self.refusals = Counter()
        self.said = {}  # by each case, on standard error without optimization
        # Then Rattle only gets what Rust takes. The other order costs less, and finds what Rattle shouldn't take.
        self.rust_first = seed % 4 == 0 and topic != PLAIN and not only_rattle and TWIN not in self.source()

    @classmethod
    def parse(cls, seed, topic, text):
        if topic == PLAIN:
            library, start, app = text.partition("use library::{a, base};")
            return cls(seed, topic, {"library": [ALLOWED, *library.split("\n")], "app": [ALLOWED, *(start + app).split("\n")]})
        # A case's part lies in either crate, and is `pub` in the lower one.
        library, cases, only_rattle = [DIALECT], [DIALECT, USE_LIBRARY], set()
        for piece in re.split(r"^(?=(?:pub )?mod (?:part|case)\d+ \{)", text, flags=re.MULTILINE):
            (library if piece.startswith("pub ") else cases).extend(piece.split("\n"))
            if ONLY_RATTLE in piece:
                only_rattle.add(int(re.search(r"\d+", piece)[0]))
        arms = [f"{number} => case{number}::run()," for number in re.findall(r"^mod case(\d+)", text, re.MULTILINE)]
        cases += [RUN, *arms, RUN_END]
        return cls(seed, topic, {"library": library, "cases": cases}, only_rattle)

    def cases(self):
        """The numbers of the cases that are left. A program without a topic is one case."""
        if self.topic == PLAIN:
            return [0]
        return [int(match[1]) for match in (re.match(r"(\d+) => case", line) for line in self.crates["cases"]) if match]

    def source(self):
        return "\n".join(line for lines in self.crates.values() for line in lines)

    def only(self, cases):
        """A copy without the other cases."""
        copy = Program(self.seed, self.topic, {name: list(lines) for name, lines in self.crates.items()}, self.only_rattle)
        for name, lines in copy.crates.items():
            for index, line in enumerate(lines):
                match = re.match(r"(?:(?:pub )?mod (?:part|case))?(\d+) (?:\{|=> case)", line)
                if match and int(match[1]) not in cases:
                    copy.blank(name, index)
        return copy

    def blank(self, name, index):
        """Blanks a line, with the rest of a block that it opens or closes."""
        lines, first, last = self.crates[name], index, index
        pairs = brackets(lines)
        while cut := [pair for pair in pairs if (first <= pair[0] <= last) != (first <= pair[1] <= last)]:
            first, last = min(first, *(pair[0] for pair in cut)), max(last, *(pair[1] for pair in cut))
        lines[first : last + 1] = [""] * (last + 1 - first)

    def main(self, case="support::start()"):
        """The crate with `main`. The interpreter gives a program no arguments, so there it names the case."""
        if self.topic == PLAIN:
            return "\n".join(self.crates["app"])
        return f"{DIALECT} fn main() {{ cases::run({case}); support::finish() }}\n"

    def write(self, folder):
        """Writes it for both compilers."""
        texts = {name: "\n".join(lines) for name, lines in self.crates.items()} | {"app": self.main()}
        rust = self.only(set(self.cases()) - self.only_rattle) if self.only_rattle else self
        if self.topic == PLAIN:
            shutil.copy(RANDOM / "sample/base.rt", folder)
        else:
            texts["support"] = (RANDOM / "support.rt").read_text(encoding="utf-8")
        for name, text in texts.items():
            (folder / f"{name}.rt").write_text(text, encoding="utf-8")
            lines = rust.crates.get(name) or text.split("\n")
            (folder / f"{name}.rs").write_text("\n".join(map(in_rust, lines)), encoding="utf-8")


def in_rust(line):
    """A line's twin, if it has one. Rust has no dialects, no such lint and no named impls, so a name's impls there are a type's."""
    line = line.partition(TWIN)[2] or re.sub(r"#!\[(dialect\(\w+\)|allow\(unproved_code\))\] ?", "", line)
    line = re.sub(r"\bpub (impl(?:<[^{]*?>)? [^{]*? for) P as (\w+)", r"\1 \2", line)
    return re.sub(r"\bpub (impl<[^{]*?> [^{]*? for) T as (\w+)", r"\1 \2<T>", line)


def brackets(lines):
    """The first and last line of each pair of brackets that spans several."""
    pairs, opened = [], []
    for index, line in enumerate(lines):
        code = re.sub(r"""b?"(?:\\.|[^"\\])*"|'(?:\\.[^']*|[^'\\])'|//.*""", "", line)
        for letter in re.findall(r"[(){}\[\]]", code):
            if letter in "({[":
                opened.append(index)
            elif opened and (first := opened.pop()) != index:
                pairs.append((first, index))
    return pairs


# ---- Compiling


def ways_to_run(topic):
    """What applies to a topic's programs. In Rust's dialect each program has the checks, and only that is Rust too."""
    return [way for way in WAYS if way != ("Rust" if topic == PLAIN else "unchecked")]


def crates(topic):
    """Each crate of a program, with those of the others that it names."""
    if topic == PLAIN:
        return {"library": [], "app": ["library"]}
    return {"support": [], "library": ["support"], "cases": ["support", "library"], "app": ["support", "cases"]}


def refused_lines(report):
    """The file and line of each error, in either compiler's report. In a macro's text, its outermost call counts."""
    places = set()
    for error in re.split(r"^error: ", report, flags=re.MULTILINE)[1:]:
        if at := re.findall(r"^(?: *-->|note: in the macro call at) ([^/\n]+):(\d+):\d+$", error, re.MULTILINE):
            places.add((at[-1][0], int(at[-1][1])))
    for error in [json.loads(line) for line in report.splitlines() if line.startswith("{")]:
        for span in error["spans"] if error["level"] == "error" else []:
            while span["is_primary"] and span["expansion"]:
                span = span["expansion"]["span"] | {"is_primary": True}
            if span["is_primary"]:
                places.add((span["file_name"], span["line_start"]))
    return places


def errors_said(report, ours="Rattle"):
    """What each error says, in either compiler's report, without the names in it."""
    said = [f"{ours}: {text}" for text in re.findall(r"^error: (.*)", report, re.MULTILINE)]
    for error in [json.loads(line) for line in report.splitlines() if line.startswith("{")]:
        if error["level"] == "error" and error["spans"]:
            said.append(f"Rust: {error['message']}")
    return [re.sub("`[^`]*`", "`_`", text) for text in said]


def blamed_lines(program, report):
    """The crate and index of each line that a report blames, if the program can go without it."""
    kept = ("", ALLOWED, DIALECT, *(() if program.topic == PLAIN else (USE_LIBRARY, RUN, RUN_END)))
    lines = {(name, index) for name, text in program.crates.items() for index, line in enumerate(text) if line not in kept}
    return lines & {(Path(file).stem, line - 1) for file, line in refused_lines(report)}


def blank_refused(program, report, ours="Rattle"):
    if "#[allow(unproved_code)]" in report:  # Else each line with unsafe code would go, and nothing would say so.
        raise Stuck("Rattle wants a proof of a line", report)
    blamed = blamed_lines(program, report)
    if not blamed:
        raise Stuck("refused" if report.startswith("{") else "Rattle refused it and named none of its lines", report)
    program.refusals.update(errors_said(report, ours))
    for name, index in blamed:
        program.blank(name, index)


def step(command, folder):
    """Runs one step of a compiler. Gives its report if it refuses the program, and nothing if it doesn't."""
    compiler = "Rust" if command[0] == "rustc" else "Rattle"
    try:
        done = subprocess.run(command, cwd=folder, capture_output=True, text=True, errors="replace", timeout=COMPILING)
    except subprocess.TimeoutExpired:
        raise Stuck(f"{compiler} ran out of time", str(command)) from None
    if done.returncode not in (0, 1):
        raise Stuck(f"{compiler} crashed", f"{command}\nexit status {done.returncode}\n{done.stderr}")
    if compiler == "Rattle" and re.search("bug in the compiler|compiler bug|internal error", done.stderr):
        raise Stuck("Rattle reported a bug of its own", f"{command}\n{done.stderr}")
    return done.stderr + "\n" if done.returncode else ""


class Compilers:
    """The commands that make a program, each for a folder that has its sources."""

    def __init__(self, tools):
        self.tools = Path(tools).resolve()
        self.rattle = str(self.tools / "rattle")

    def generate(self, seed, topic):
        words = [self.tools / "random_program", str(seed), *([] if topic == PLAIN else [topic])]
        return Program.parse(seed, topic, subprocess.run(words, capture_output=True, text=True, check=True).stdout)

    def build(self, topic, way):
        """All of a program in one step."""
        built = [f"{name}={self.tools}/library/{name}/{name}.rti" for name in LIBRARY]
        own = [f"{name}={name}.rt,{','.join(NAMED + others)}" for name, others in crates(topic).items()]
        words = ["--unproved", "--threads", "1", "--library-crates", ",".join(LIBRARY), "--crate-name", "app"]
        return [self.rattle, "build", *words, *BUILDS[way], "--output", way, *built, *own]

    def one_crate(self, what, name, others, *outputs, source=None):
        """One crate, for the interpreter."""
        below = [f"{self.tools}/library/{other}/{other}" for other in NAMED] + others
        words = [word for it in below for word in ("--interface", f"{it}.rti", "--codegen-interface", f"{it}.rtc")]
        return [self.rattle, what, "--crate-name", name, *words, "--output", *outputs, source or f"{name}.rt"]

    def interpret(self, topic):
        built = [f"{self.tools}/library/{name}/{name}.rtm" for name in LIBRARY]
        own = [f"{name}.rtm" for name in crates(topic) if name != "app"]
        return [self.rattle, "interpret", "--crate-name", "app", "--output", "ending", *built, *own, "main.rtm"]

    def rust(self, name, others):
        """It shows no warning, but keeps the lints that are errors to every user, such as a literal that overflows."""
        kind = "bin" if name == "app" else "lib"
        words = ["--edition=2024", "-Awarnings", "--error-format=json", "-Cpanic=abort", "-L.", f"--crate-type={kind}"]
        return ["rustc", *words, "--crate-name", name, *[f"--extern={other}" for other in others], f"{name}.rs"]

    def compile(self, program, folder):
        """Blanks lines until both compilers accept the rest, and makes the program for each way to run it."""
        topic, needs = program.topic, crates(program.topic)
        refusable = [self.build(topic, "unoptimized")]
        if topic != PLAIN:
            refusable += [self.rust(name, others) for name, others in needs.items()]
        if program.rust_first:
            refusable.append(refusable.pop(0))

        # Only the generated crates lose lines. Once Rust accepts support.rs it has the same inputs on each retry.
        support = self.rust("support", needs["support"]) if topic != PLAIN else None

        def refusals():
            for command in refusable.copy():
                if why := step(command, folder):
                    yield why
                elif command == support:
                    refusable.remove(command)

        while True:
            program.write(folder)
            reports = refusals()
            report = next(reports, "")
            if not report:
                break
            # Asked first, Rust took all of this text if the first report is Rattle's.
            ours = "Only Rattle" if program.rust_first and not report.startswith("{") else "Rattle"
            if not blamed_lines(program, report):  # Another may name one. If none does, Rattle's counts, which is kept.
                ranks = {it: (bool(blamed_lines(program, it)), not it.startswith("{")) for it in (report, *reports)}
                report = max(ranks, key=ranks.get)
            blank_refused(program, report, ours)

        rest = [self.build(topic, way) for way in ways_to_run(topic) if way in BUILDS]
        for name, others in needs.items():
            if name != "app":
                rest.append(self.one_crate("interface", name, others, f"{name}.rti", "--codegen-output", f"{name}.rtc"))
                rest.append(self.one_crate("mir", name, others, f"{name}.rtm"))
        for command in rest:
            if report := step(command, folder):
                raise Stuck("Rattle refused later what it had accepted", f"{command}\n{report}")


# ---- Running


def furnish(folder):
    """The few files that each case of the topic `files` starts with."""
    (folder / "text").write_text("abc\n", encoding="utf-8")
    (folder / "binary").write_bytes(b"\xff\x00\xfe")
    (folder / "folder").mkdir()
    (folder / "folder/long").write_text("long\n" * 5000, encoding="utf-8")
    (folder / "empty").mkdir()
    for name, target in {"link": "text", "dangling": "nowhere", "loop": "loop"}.items():
        (folder / name).symlink_to(target)


def execute(command, cwd):
    """How a program ended, what it printed, and what it said about its end."""
    limited = ["prlimit", "--nofile=32", *command]  # the topic `files` counts on this limit
    try:
        done = subprocess.run(limited, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, timeout=RUNNING)
    except subprocess.TimeoutExpired:
        return "ran out of time", "", ""
    output, status, message = done.stdout.decode(errors="replace"), done.returncode, done.stderr.decode(errors="replace")
    # Rattle's programs die of SIGTRAP if they run out of stack or memory, or if generic code's types or tables are too
    # large, and of SIGILL if they panic. Rust's die of SIGABRT either way.
    ran_out = {-5: (b"ran out of stack", b"its tables are full"), -6: (b"has overflowed its stack",)}
    if any(words in done.stderr for words in ran_out.get(status, ())):
        return "ran out of stack", output, message
    if status in (-4, -6):
        return "panicked" if message else NO_MESSAGE, output, message
    return f"returned {status}" if status >= 0 else f"died of signal {-status}", output, message


def run_case(compilers, program, case, folder):
    """How each way to run a case ended, and what it printed."""
    results = {}
    skipped = ("interpreter", "Rust") if case in program.only_rattle else ("interpreter",)
    for way in [way for way in ("unoptimized", *ways_to_run(program.topic)) if way not in skipped]:
        with tempfile.TemporaryDirectory(dir=folder) as cwd:
            if program.topic == "files":
                furnish(Path(cwd))
            ending, output, message = execute([folder / ("app" if way == "Rust" else way), str(case)], cwd)
            results[way] = ending, output
            if way == "unoptimized":
                program.said[case] = message

    (folder / "main.rt").write_text(program.main(case), encoding="utf-8")
    if report := step(compilers.one_crate("mir", "app", crates(program.topic)["app"], "main.rtm", source="main.rt"), folder):
        raise Stuck("Rattle refused later what it had accepted", report)
    ending, output, message = execute(compilers.interpret(program.topic), folder)
    if ending == "returned 0":
        ending = (folder / "ending").read_text(encoding="utf-8").split("\n")[0]
        panicked = "panicked" if message else NO_MESSAGE
        ending = {"aborted: UserAbort": panicked}.get(ending, ending.replace("exited with status", "returned"))
    else:
        ending = f"the interpreter {ending}"
    results["interpreter"] = ending, output
    return results


# ---- Judging


def judge(results, topic=""):
    """The ways that can be compared with the first, those that disagree with it or end wrongly, and why others can't."""
    first = results["unoptimized"]
    compared, wrong, others = [], [], []
    for way in [way for way in WAYS if way in results]:
        stopped = [ending for ending, _ in (first, results[way]) if not ending.startswith(FINISHED)]
        if not first[0].startswith(FINISHED):
            others.append(f"{way}: unoptimized {first[0]}")
        elif stopped:
            others.append(f"{way}: {stopped[0]}")
        elif way == "unchecked" and first[0] == "panicked":
            others.append("unchecked: a check may have stopped the others")
        elif results[way] == first and first[1] in ("", "0 live\n"):
            others.append(f"{way}: printed nothing")  # as when neither could start
        else:
            compared.append(way)
            wrong += [way] if results[way] != first else []
        # An undefined step is wrong, even with nothing to compare it with, and so is an interpreter that fails itself.
        if re.match(r"faulted|the interpreter (?!ran out of )", results[way][0]) and way not in wrong:
            wrong.append(way)
        # So is optimized code that hangs or fills its stack where the other ends, if no check stopped that one.
        checked = first[0] if way == "unchecked" else ""
        if way in BUILDS and stopped and first[0].startswith(FINISHED) and checked != "panicked":
            wrong.append(way)
    # So is code that only optimization lets end. With nothing to compare it with, a wrong output of the others would go unseen.
    if not first[0].startswith(FINISHED) and any(results[way][0].startswith(FINISHED) for way in ("dev", "O3") if way in results):
        wrong.insert(0, "unoptimized")
    if topic == "faults":
        unclear = [way for way, (ending, _) in results.items() if way != "Rust" and not ending.startswith(CLEAR)]
        wrong += [way for way in unclear if way not in wrong]
    return compared, wrong, others


@functools.cache
def library_reasons():
    """Each text that the library panics with, or its start if a number or a value follows. The longest come first."""
    calls = re.compile(r'\b(?:abort|abort_bounds|expect|failed)\(\s*"([^"]+)"|"(attempt to [^"]+)"')
    texts = [file.read_text(encoding="utf-8") for file in (ROOT / "rattle/library").glob("**/src/**/*.rt")]
    found = [call for text in texts for call in calls.findall(re.sub(r"^\s*//.*", "", text, flags=re.MULTILINE))]
    return sorted({text or operator for text, operator in found}, key=lambda reason: (-len(reason), reason))


def reason_of(message):
    """Why a program panicked: the library's text, or else the first line without its numbers."""
    said = re.search(r"^panicked(?: at .*:\n|: )(.*)", message, re.MULTILINE)
    reason = said[1] if said else message.partition("\n")[0]
    return next((text for text in library_reasons() if reason.startswith(text)), re.sub(r"\d+", "_", reason))


def kind_of(reason):
    if reason not in library_reasons():
        return OTHER
    return next(kind for kind, (pattern, _) in KINDS.items() if re.search(pattern, reason))


def exhausted_range(source, ours, rust):
    """RT24. Only into_inner's endpoints after the last value are unspecified. Check every line in both traces."""
    match = re.search(r"^let mut x = \(([1-9][0-9]{0,2})\.\.=\1u8\);", source, re.MULTILINE)
    if not match or (value := int(match[1])) > 255:
        return False
    # The generator also tests the first method in a dead branch. Require both calls in the live code.
    rival = "trait Rival: Drop { fn unused(&mut self) -> u16 { 777 } }"
    back = f"{rival} let mut r = x.next_back();"
    show = "show(&Probe(&r).is_reference()); show(&r);"
    body = (
        f"let mut x = ({value}..={value}u8); if false {{ {back} return; }} "
        f"{{ {back} {show} drain(r); }} {{ {rival} let mut r = x.into_inner(); {show} }}"
    )
    if "pub fn run() { " + body + " } }" not in " ".join(source.split()):
        return False

    def trace(end):
        return f"returned 0\nfalse: bool\nSome({value}): Option<u8>\n{value}: u8\nfalse: bool\n({value}, {end}): (u8, u8)\n0 live\n"

    return ours == trace(value) and rust == trace(value - 1)


def explain(source, first, second):
    """The standing rows of known problems that explain all of the difference between two outputs, or nothing."""
    if "RT24" in STANDING and exhausted_range(source, first, second):
        return "RT24"
    if "RT11" in STANDING and drops_before_guard(source, first, second):
        return "RT11"
    closures = set(re.findall(r"\b(?:key|called)\((\d+),", source))
    # The operators of `support.rt` log calls too, but the same ones on both sides.
    ours, rust = (set(re.findall(r"^call (\d+)", text, re.MULTILINE)) for text in (first, second))
    if not closures.issuperset(ours ^ rust):
        return ""  # the program has no closure that logs this
    # "RT5" excuses a line that begins with "asked", and that is only so of the closures that it is about.
    others = rf"^asked (?!({'|'.join(re.findall(BACKWARD_SPLIT, source))}) )"
    first, second = (re.sub(others, "another asked ", text, flags=re.MULTILINE) for text in (first, second))
    rows = [row for row in KNOWN if row in STANDING and re.search(KNOWN[row][0], source, re.MULTILINE)]
    for some in [*([row] for row in rows), rows]:  # one alone, if that is enough
        alike = [first, second]
        for row in some:
            change = KNOWN[row][1:]
            alike = change[0](*alike) if callable(change[0]) else [re.sub(*change, text, flags=re.MULTILINE) for text in alike]
        if alike[0] == alike[1]:
            return " and ".join(some)
    return ""


def ran_out_of_memory(source, texts):
    """Whether the case asks for too much, and every way of ours said so where Rust panicked."""
    ends = {way: text.partition("\n") for way, text in texts.items() if way != "Rust"}
    expected = {"interpreter": "aborted: HeapOverflow"}
    return (
        ASKS_TOO_MUCH.search(source)
        and len({output for _, _, output in ends.values()}) == 1
        and all(ending == expected.get(way, "ran out of stack") for way, (ending, _, _) in ends.items())
        and texts.get("Rust") == "panicked\n" + ends["interpreter"][2]
    )


def keep(program, what, case, texts):
    """Keeps a finding: the program, with only this case, or whole for the case 0, and every output."""
    first = min(program.cases(), default=0)  # two halves of a program may fail
    folder = Path("random") / f"{program.seed}-{program.topic}-{case or f'from-{first}'}"
    folder.mkdir(parents=True)
    program = program.only([case]) if case else program
    program.write(folder)
    for name, text in texts.items():
        (folder / f"{name}.txt").write_text(text, encoding="utf-8")
    known = explain(program.source(), texts["unoptimized"], texts["Rust"]) if what == "Rust disagreed" else ""
    print(f"FOUND {folder.name}: {what}, {known or 'NEW'}", flush=True)
    return {"seed": program.seed, "topic": program.topic, "case": case, "what": what, "known": known}


def test(compilers, program):
    """Tests every case. Gives how many were compared in each way, how many weren't and why, and the findings."""
    compared, others, findings, tried, made = Counter(), Counter(), [], {}, len(program.cases())
    try:
        with tempfile.TemporaryDirectory() as scratch:
            compilers.compile(program, Path(scratch))
            for case in program.cases():
                tried[case] = run_case(compilers, program, case, Path(scratch))
    except Stuck as stuck:
        (what, report), cases = stuck.args, program.cases()
        if what.startswith("Rattle"):  # It is kept whole, since a part of it may not show this.
            others[what] += 1
            findings.append(keep(program, what, 0, {"report": report}))
        elif len(cases) > 1:  # Which of them is to blame?
            for half in (cases[: len(cases) // 2], cases[len(cases) // 2 :]):
                for total, part in zip((compared, others, findings), test(compilers, program.only(half))):
                    total += part
        else:
            others[what] += 1
    others["refused"] += made - len(program.cases())
    others.update({f"{REFUSED}{reason}": count for reason, count in program.refusals.items()})
    for case, results in tried.items():
        ways, wrong, reasons = judge(results, program.topic)
        compared.update(ways)
        texts = {way: f"{ending}\n{output}" for way, (ending, output) in results.items()}
        if wrong and ran_out_of_memory(program.only([case]).source(), texts):
            wrong, reasons = [], ["ran out of memory, as it had to"]
        others.update(reasons)
        if wrong:
            findings.append(keep(program, f"{' and '.join(wrong)} disagreed", case, texts))
        elif program.topic == "faults" and results["unoptimized"][0] == "panicked":
            as_in_rust = "Rust" in results and results["Rust"][0] == "panicked"
            others[(STOPPED if as_in_rust else STOPPED_ALONE) + reason_of(program.said[case])] += 1
    return compared, others, findings


def night(tools, first, minutes):
    """Tests programs until the time is over, on every processor."""
    compilers, end, processors = Compilers(tools), time.monotonic() + minutes * 60, os.cpu_count()

    def work(seed):
        found = []
        while True:
            for topic in [PLAIN, *TOPICS]:
                if time.monotonic() > end:
                    return found
                program = compilers.generate(seed, topic)
                start = time.monotonic()
                found.append([topic, *test(compilers, program)])
                print(f"{seed} {topic}: {time.monotonic() - start:.0f} s", flush=True)
            seed += processors

    with ThreadPoolExecutor(processors) as pool:
        found = [result for results in pool.map(work, range(first, first + processors)) for result in results]
    Path("random").mkdir(exist_ok=True)
    Path("random/result.json").write_text(json.dumps(found), encoding="utf-8")


def print_faults(others):
    """Prints how many cases of "faults" a check stopped, by kind and reason. Gives the kinds that a night has too few of."""
    few = []
    for stopped in (STOPPED, STOPPED_ALONE):
        print(f"Cases of faults that a check {stopped.removesuffix(': ')}:")
        kinds = {kind: Counter() for kind in [*KINDS, OTHER]}
        for reason, count in others.items():
            if reason.startswith(stopped):
                said = reason.removeprefix(stopped)
                kinds[kind_of(said)][said] += count
        for kind, reasons in kinds.items():
            total, least = sum(reasons.values()), KINDS[kind][1] if stopped == STOPPED and kind in KINDS else 0
            need = f", and a night needs {least:,}" if total < least else ""
            print(f"- {total:,} for {kind}{need}: " + ", ".join(f"{said} {count}" for said, count in reasons.most_common()))
            if need:
                few.append(f"faults: {total:,} cases showed {kind}{need}")
        print()
    return few


def add_up(machines, folder):
    """Prints what these machines compared and found. Gives whether anything is wrong."""
    # One artifact alone gets no folder of its own.
    results = [json.loads(file.read_text(encoding="utf-8")) for file in Path(folder).rglob("result.json")]
    compared, others, alike = {topic: Counter() for topic in [PLAIN, *TOPICS]}, Counter(), {}
    for topic, ways, reasons, findings in [it for result in results for it in result]:
        compared[topic].update(ways)
        others.update(reasons)
        for found in findings:
            alike.setdefault((topic, found["what"], found["known"]), []).append((found["seed"], found["case"]))

    print("| Compared with no optimization | " + " | ".join(WAYS) + " |\n|" + "---|" * (len(WAYS) + 1))
    for topic, ways in [*compared.items(), ("**All**", sum(compared.values(), Counter()))]:
        print(f"| {topic} | " + " | ".join(str(ways[way]) for way in WAYS) + " |")
    told_below = (REFUSED, STOPPED, STOPPED_ALONE)
    reasons = [f"{reason} {count}" for reason, count in others.most_common() if not reason.startswith(told_below)]
    print("\nNot compared: " + ", ".join(reasons) + "\n")
    few_faults = print_faults(others)

    useful = sum(any(any(ways.values()) for _, ways, _, _ in result) for result in results)
    wrong = [f"{useful} of {machines} machines compared anything"] if useful != machines else []
    count = sum(sum(ways.values()) for ways in compared.values())
    few = f", and a night needs {NIGHT:,}" if count < NIGHT else ""
    if int(os.environ["MINUTES"]) >= WHOLE:
        wrong += ["too few comparisons"] if few else []
        wrong += few_faults
    for topic, counts in compared.items():
        missing = [way for way in ways_to_run(topic) if not counts[way]]
        wrong += [f"{topic}: nothing was compared with {' or '.join(missing)}"] if missing else []
    for (topic, what, known), places in sorted(alike.items()):
        seed, case = min(places)
        again = f"gh workflow run random-tests.yml -f seed={seed} -f topic={topic}"
        line = f"{topic}: {what}, {len(places)} times. The first is seed {seed}, case {case or 'all'}. Again: `{again}`"
        if known:
            print(f"Known, {known}. {line}\n")
        else:
            wrong.append(f"NEW. {line}")
    print("\n".join([f"{'FAIL' if wrong else 'PASS'} {count:,} comparisons{few}", *(f"- {reason}" for reason in wrong)]))

    print("\nErrors that lines went for:")
    refusals = [(reason.removeprefix(REFUSED), count) for reason, count in others.most_common() if reason.startswith(REFUSED)]
    for reason, count in sorted(refusals, key=lambda it: it[0].split(":")[0]):  # Rattle's first, and then the most frequent
        print(f"- {count} {reason}")
    return bool(wrong)


def main():
    if len(sys.argv) == 5 and sys.argv[1] == "night":
        return night(sys.argv[2], int(sys.argv[3]), float(sys.argv[4]))
    if len(sys.argv) == 5 and sys.argv[1] == "one":
        compilers = Compilers(sys.argv[2])
        compared, others, findings = test(compilers, compilers.generate(int(sys.argv[3]), sys.argv[4]))
        print(f"Compared: {dict(compared)}. Not compared: {dict(others)}")
        return any(not found["known"] for found in findings) or not compared
    if len(sys.argv) == 4 and sys.argv[1] == "sum":
        return add_up(int(sys.argv[2]), sys.argv[3])
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main())
