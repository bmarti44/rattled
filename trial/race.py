#!/usr/bin/env python3
"""TRIAL. A race between Blood and Rattled: the same program in both languages, edited one line at a time.

    race.py RATTLED BLOOD WORK LINES ROUNDS EDITS    RATTLED is the folder of a release, BLOOD the installed command

One text and five rules make both programs, so a line here is the same line there (RULES). Each program prints one number.
This script works that number out by itself, for each edit anew, and a wrong one is an error of the side that printed it.

What is timed starts when the edited file is closed. "Checked" ends when the tool says that the text is right, and "runs"
when the new executable has ended and has printed the new number. Both sides take turns on one machine.

- Blood: `blood check`, `blood build --dev` and `blood run`, each a process of its own over Blood's store, as its documents
  say, and `blood build --dev` once more with the backend that it has for this processor, which a variable switches on.
- Rattled: `rattle build --unproved`, once with --watch, which has to notice the edit by itself, once with --incremental,
  which is told by a line, and once as a new process, which keeps nothing.

Both leave their usual checks in the program. With ONCE=1, the last parts show those, and one function with a contract on
both sides. A row that can't run says why, and the others go on. The status is 3 if a side can't build the program at all.
"""

import collections
import hashlib
import json
import multiprocessing
import os
import random
import re
import select
import shutil
import signal
import statistics
import subprocess
import sys
import time
from pathlib import Path
from string import Template

RATTLED, BLOOD, WORK = (Path(it).resolve() for it in sys.argv[1:4])
LINES, ROUNDS, EDITS = (int(it) for it in sys.argv[4:7])
PER_FILE, PER_PACKAGE = (500, 20_000) if LINES > 2000 else (250, 500)  # a rehearsal also needs several of each
READERS = 100  # how many functions read the constant
PLACES = 5
ONCE = os.environ.get("ONCE") == "1"
REBUILDS = 5 if LINES <= 100_000 else 3  # from nothing
LIMIT = int(os.environ.get("LIMIT", "300"))  # seconds for one command
SAID = Path("/dev/shm/race")
ENVIRONMENT = {"HOME": os.environ["HOME"], "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "BLOOD_OFFLINE": "1"}

# ---------------------------------------------------------------------------------------------------- the two programs

# How Rattle spells it, and how Blood does. `~` stands before a mark that Blood hasn't.
RULES = [
    (r";$", ""),
    (r"\blet mut ", "let "),
    (r"::", "."),
    (r"~[&*]", ""),
    (r"#\[derive\(Clone, Copy\)\]", "@derive(Copy)"),
]

LEAF = """\
pub fn leaf$k(n: u64) -> u64 {
    n * $q % 257 + $c
}
"""
ARRAY = """\
pub fn work$k(n: u64) -> u64 {
    let table: [u64; 8] = [1, $table];
    let mut sum = n % $m + $edit;
    for i in 0..8 {
        if table[i] > $t {
            sum += table[i] * $q;
        } else {
            sum += $rate;
        }
    }
    sum % 1000003 + $call(n)
}
"""
STRUCT = """\
#[derive(Clone, Copy)]
pub struct S$k {
    pub a: u64,
    pub b: u64,
}

pub fn work$k(n: u64) -> u64 {
    let mut s = S$k { a: n % $m + 1, b: $c };
    while s.a < $t {
        s.a += s.b;
        s.b += 1;
    }
    s.a * $q + s.b + $call(n)
}
"""
ENUM = """\
#[derive(Clone, Copy)]
pub enum E$k {
    Round(u64),
    Flat { w: u64, h: u64 },
    Empty,
}

pub fn area$k(e: ~&E$k) -> u64 {
    match e {
        E$k::Round(r) => ~*r * $q,
        E$k::Flat { w, h } => ~*w * ~*h,
        E$k::Empty => $c,
    }
}

pub fn work$k(n: u64) -> u64 {
    let e = if n % 3 == 0 {
        E$k::Round(n % $m)
    } else if n % 3 == 1 {
        E$k::Flat { w: $t, h: n % $m }
    } else {
        E$k::Empty
    };
    area$k(~&e) + $call(n)
}
"""
GENERIC = """\
pub fn pick$k<T: Copy>(a: T, b: T, first: bool) -> T {
    if first {
        a
    } else {
        b
    }
}

pub fn work$k(n: u64) -> u64 {
    let big = pick$k(n % $m, $c, n % 2 == 0);
    let flag = pick$k(true, false, big > $t);
    if flag {
        big * $q + $call(n)
    } else {
        big + $c
    }
}
"""
RATTLE_MAIN = """\
#[unconfined]
fn main() {
    let mut sum: u64 = 0;
$calls    println!("{}", sum);
}
"""
BLOOD_MAIN = """\
namespace app
pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError } {
    let sum: u64 = 0
$calls    std.sys.Stdio.write_out("$$sum\\n")?
}
"""


def in_rattle(text):
    return text.replace("~", "")


def in_blood(text):
    for ours, theirs in RULES:
        text = re.sub(ours, theirs, text, flags=re.MULTILINE)
    return text


KINDS = {name: (Template(in_rattle(text)), Template(in_blood(text))) for name, text in (("leaf", LEAF), ("array", ARRAY), ("struct", STRUCT), ("enum", ENUM), ("generic", GENERIC))}


def leaf_value(it, n):
    return n * it["q"] % 257 + it["c"]


def value(it, rate):
    """What a function returns for its argument, worked out here and not taken from either program."""
    n, m, q, t, c = it["n"], it["m"], it["q"], it["t"], it["c"]
    called = leaf_value(it["leaf"], n)
    if it["kind"] == "array":
        own = rate if it["reads"] else it["other"]
        return (n % m + it["edit"] + sum(v * q if v > t else own for v in [1, *it["table"]])) % 1000003 + called
    if it["kind"] == "struct":
        a, b = n % m + 1, c
        while a < t:
            a, b = a + b, b + 1
        return a * q + b + called
    if it["kind"] == "enum":
        return [n % m * q, t * (n % m), c][n % 3] + called
    big = n % m if n % 2 == 0 else c
    return big * q + called if big > t else big + c


class Program:
    """The program in both languages, and the number that it has to print."""

    def __init__(self, lines):
        chance = random.Random(20261228)
        self.files, self.functions, leaves, count = [], [], [], 0
        while count < lines:
            package = count // PER_PACKAGE
            number = sum(it["package"] == package for it in self.files[-PER_PACKAGE // PER_FILE - 2:])
            leaf = {"k": len(leaves), "q": chance.randint(3, 99), "c": chance.randint(10, 99), "package": package, "number": number}
            leaves.append(leaf)
            file = {"package": package, "number": number, "leaf": leaf, "functions": []}
            size = 8
            while size < PER_FILE:
                kind = ("array", "struct", "enum", "generic")[len(self.functions) % 4]
                near = [it for it in leaves[-8:] if it["package"] == package]
                function = {
                    "kind": kind, "k": len(self.functions), "file": file, "leaf": chance.choice([*near, leaves[0]]),
                    "n": chance.randint(100, 9999), "m": chance.randint(50, 99), "q": chance.randint(3, 99), "t": chance.randint(20, 40),
                    "c": chance.randint(3, 19), "table": [chance.randint(2, 99) for _ in range(7)], "edit": chance.randint(10000, 19999),
                    "other": chance.randint(100, 999), "reads": False,
                }
                file["functions"].append(function)
                self.functions.append(function)
                size += KINDS[kind][0].template.count("\n") - KINDS[kind][0].template.count("\n\n") + 1
            self.files.append(file)
            count += size
        arrays = [it for it in self.functions if it["kind"] == "array"]
        self.readers = arrays[:: max(1, len(arrays) // READERS)][:READERS]
        for it in self.readers:
            it["reads"] = True
        self.rate = 10007
        self.last = self.files[-1]["package"]
        self.sizes = {"files": len(self.files), "functions": len(self.functions)}
        self.places = [next(it for it in file["functions"] if it["kind"] == "array") for file in self.spread()]

    def spread(self):
        last = len(self.files) - 1
        return [self.files[round(last * it / (PLACES - 1))] for it in range(PLACES)]

    def packages(self):
        return range(self.last + 1)


def written(lines):
    """Writes both copies in a process of its own. This one stays small, since Linux counts it in its children's memory."""
    program = Program(lines)
    copies = [Copy(program, WORK / name, name == "blood") for name in ("blood", "rattled")]
    program.files = program.functions = None
    for it in [*program.places, *program.readers]:
        it["file"] = None
    return copies


class Copy:
    """One side's own folder with the program, its own edits, and what it has to print after them."""

    def __init__(self, program, folder, blood):
        self.program, self.folder, self.blood = program, folder, blood
        self.rate, self.edits = program.rate, {it["k"]: it["edit"] for it in program.places}
        self.fresh = 20000  # no number comes twice, since a store may know the old answer
        self.offsets, self.lines, self.hash = {}, 0, hashlib.sha256()
        shutil.rmtree(folder, ignore_errors=True)
        for file in program.files:
            self.write(f"p{file['package']}", f"m{file['number']:04}", self.text(file))
        for package in program.packages():
            files = [it for it in program.files if it["package"] == package]
            calls = [f"{self.path(package, package, it['number'])}total()" for it in files]
            head = f"namespace p{package}\n" if blood else "".join(f"pub mod m{it['number']:04};\n" for it in files)
            self.write(f"p{package}", "lib", head + self.total(calls))
        calls = "".join(self.line(f"    sum += p{it}::total();\n") for it in program.packages())
        self.write("app", "main", Template(BLOOD_MAIN if blood else RATTLE_MAIN).substitute(calls=calls))
        if blood:
            names = [f"p{it}" for it in program.packages()]
            for name in names:
                needed = '    deps: [Dep { name: "p0" }]\n' if name != "p0" else ""
                (folder / name / "package.blood").write_text(f'Package {{\n    name: "{name}"\n{needed}}}\n')
            needed = ", ".join(f'Dep {{ name: "{it}" }}' for it in names)
            (folder / "app/package.blood").write_text(f'Package {{\n    name: "app"\n    entry: "app.main"\n    deps: [{needed}]\n}}\n')
            members = ", ".join(f'"{it}"' for it in [*names, "app"])
            (folder / "workspace.blood").write_text(f"Workspace {{ members: [{members}] }}\n")
        self.number = sum(value(it, self.rate) for it in program.functions)
        self.hash = self.hash.hexdigest()

    def line(self, text):
        return in_blood(text) if self.blood else in_rattle(text)

    def path(self, own, package, number):
        first = f"p{package}" if self.blood or package != own else "crate"
        return f"{first}.m{number:04}." if self.blood else f"{first}::m{number:04}::"

    def total(self, calls):
        inner = "".join(f"    sum += {it};\n" for it in calls)
        return self.line(f"pub fn total() -> u64 {{\n    let mut sum: u64 = 0;\n{inner}    sum\n}}\n")

    def name(self, package, stem):
        return self.folder / package / f"{stem}.blood" if self.blood else self.folder / package / "src" / f"{stem}.rt"

    def write(self, package, stem, text):
        path = self.name(package, stem)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        self.hash.update(text.encode())
        self.lines += sum(1 for it in text.splitlines() if it.strip() and not it.lstrip().startswith("//"))

    def text(self, file):
        package = file["package"]
        name = f"m{file['number']:04}"
        parts = [f"namespace p{package}.{name}\n" if self.blood else f"// {name}\n"]
        size = len(parts[0])
        if file is self.program.files[0]:
            parts.append(self.line(f"pub const RATE: u64 = {self.rate};\n"))
            self.offsets["rate"] = (self.name(f"p{package}", name), size + parts[-1].index(str(self.rate)))
            size += len(parts[-1])
        chosen = {it["k"] for it in self.program.places}
        rate = f"{self.path(package, 0, 0)}RATE"
        for it in [{**file["leaf"], "kind": "leaf"}, *file["functions"]]:
            values = {key: it[key] for key in ("k", "q", "c")}
            if it["kind"] != "leaf":
                leaf = it["leaf"]
                values |= {key: it[key] for key in ("m", "t", "edit")}
                values["table"] = ", ".join(map(str, it["table"]))
                values["rate"] = rate if it["reads"] else it["other"]
                values["call"] = f"{self.path(package, leaf['package'], leaf['number'])}leaf{leaf['k']}"
            parts.append("\n" + KINDS[it["kind"]][self.blood].substitute(values))
            if it["kind"] == "array" and it["k"] in chosen:
                self.offsets[it["k"]] = (self.name(f"p{package}", name), size + parts[-1].index(f" + {it['edit']}") + 3)
            size += len(parts[-1])
        parts.append("\n" + self.total([f"work{it['k']}({it['n']})" for it in file["functions"]]))
        return "".join(parts)

    def put(self, place, text):
        """Writes five characters over five others, in one step, and gives the time at which the file is closed."""
        path, offset = self.offsets[place]
        file = os.open(path, os.O_WRONLY)
        os.pwrite(file, text.encode(), offset)
        os.close(file)
        return time.perf_counter()

    def edit(self, place):
        """Changes one number. What the program has to print then is worked out before the clock starts."""
        self.fresh += 1
        if place == "rate":
            old, self.rate = self.rate, self.fresh
            self.number += sum(value(self.now(it), self.rate) - value(self.now(it), old) for it in self.program.readers)
        else:
            it = next(it for it in self.program.places if it["k"] == place)
            old = value(self.now(it), self.rate)
            self.edits[place] = self.fresh
            self.number += value(self.now(it), self.rate) - old
        return self.put(place, str(self.fresh))

    def now(self, it):
        return {**it, "edit": self.edits.get(it["k"], it["edit"])}

    def current(self, place):
        return str(self.rate if place == "rate" else self.edits[place])

    def where(self, place):
        path, offset = self.offsets[place]
        return path, path.read_text()[:offset].count("\n") + 1


# ------------------------------------------------------------------------------------------------------ running things


class Problem(Exception):
    pass


def shown(text, most=1500):
    """What another program said, so that GitHub takes no line of it for a command."""
    text = text.strip().replace("::", ": :")
    return text if len(text) <= most else text[: most // 2] + "\n[...]\n" + text[-most // 2:]


Ended = collections.namedtuple("Ended", "status said errors seconds processor mib")


def too_long(*_):
    raise TimeoutError


signal.signal(signal.SIGALRM, too_long)


def run(words, folder=None, check=True, more=None):
    """Runs a program to its end. Popen.wait with a limit would look only now and then, so an alarm stops it."""
    said, errors = SAID / "said", SAID / "errors"
    with said.open("wb") as out, errors.open("wb") as err:
        began = time.perf_counter()
        process = subprocess.Popen([str(it) for it in words], cwd=folder, env={**ENVIRONMENT, **(more or {})}, stdin=subprocess.DEVNULL, stdout=out, stderr=err)
        signal.alarm(LIMIT)
        try:
            _, status, usage = os.wait4(process.pid, 0)
        except TimeoutError:
            process.kill()
            process.wait()
            raise Problem(f"{Path(words[0]).name} {' '.join(map(str, words[1:4]))}: over {LIMIT} s") from None
        finally:
            signal.alarm(0)
        seconds = time.perf_counter() - began
    process.returncode = os.waitstatus_to_exitcode(status)
    ended = Ended(process.returncode, said.read_text(errors="replace"), errors.read_text(errors="replace"), seconds, usage.ru_utime + usage.ru_stime, usage.ru_maxrss / 1024)
    if check and ended.status:
        raise Problem(f"{Path(words[0]).name} {' '.join(map(str, words[1:4]))}: status {ended.status}\n{shown(ended.said + ended.errors)}")
    return ended


def has_to_print(executable, number):
    ended = run([executable])
    if ended.said.split() != [str(number)]:
        raise Problem(f"{executable} printed {shown(ended.said)} and not {number}")
    return time.perf_counter()


class Blood:
    name = "Blood"

    def __init__(self, copy):
        self.copy, self.executable = copy, WORK / "blood-app"

    def check(self, *what):
        return run([BLOOD, "check", *what], self.copy.folder)

    def build(self):
        return run([BLOOD, "build", "--dev", "app.main", "-o", self.executable], self.copy.folder)

    def runs(self, how="build"):
        """Builds the program and has it print the right number. Gives the time at which it had, and what the build took."""
        if how == "run":
            ended = run([BLOOD, "run", "app.main"], self.copy.folder)
            if ended.said.split()[-1:] != [str(self.copy.number)]:
                raise Problem(f"blood run printed {shown(ended.said + ended.errors)} and not {self.copy.number}")
            return time.perf_counter(), ended
        # With STRICT it fails where it would otherwise take LLVM without a word.
        own = how == "its own backend"
        executable = self.executable.with_name("blood-app-own") if own else self.executable
        more = {"BLOOD_DEV_BACKEND": "x64", "BLOOD_DEV_STRICT": "1"} if own else None
        ended = run([BLOOD, "build", "--dev", "app.main", "-o", executable], self.copy.folder, more=more)
        return has_to_print(executable, self.copy.number), ended

    @staticmethod
    def helpers():
        """Its processes that outlive a command. Their time would be missing here."""
        found = {}
        for it in Path("/proc").glob("[0-9]*"):
            try:
                if it.stat().st_uid == os.getuid() and int(it.name) != os.getpid():
                    found[int(it.name)] = (it / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")[:120]
            except OSError:
                pass
        return {pid: words for pid, words in found.items() if "blood" in words}

    def forget(self):
        """Empties its store of this program and its cache of machine code, and keeps what belongs to the installation."""
        for pid in self.helpers():
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        for it in ("v1/ws", "objs"):
            shutil.rmtree(Path(ENVIRONMENT["HOME"]) / ".cache/blood" / it, ignore_errors=True)
        self.executable.unlink(missing_ok=True)


class Rattled:
    name = "Rattled"

    def __init__(self, copy):
        self.copy, self.executable = copy, WORK / "rattled-app"
        library = (RATTLED / "build/release/crates").read_text().split()
        self.words = [RATTLED / "build/rattle", "build", "--unproved", "--library-crates", ",".join(library)]
        self.library = [f"{it}={RATTLED}/build/release/library/{it}.rti" for it in library]

    def command(self, *more):
        folder, packages = self.copy.folder, [f"p{it}" for it in self.copy.program.packages()]
        crates = [f"{it}={folder}/{it}/src/lib.rt,{'' if it == 'p0' else 'p0,'}core,std" for it in packages]
        main = f"app={folder}/app/src/main.rt,{','.join(packages)},core,std"
        return [*self.words, *more, "--crate-name", "app", "--output", self.executable, *self.library, *crates, main]

    def build(self):
        return run(self.command())


class Session:
    """Ours, which stays: with --watch it notices an edit by itself, and with --incremental a line tells it."""

    def __init__(self, side, option):
        self.side, self.watches = side, option == "--watch"
        self.errors = (SAID / f"session{option}").open("w+")
        began = time.perf_counter()
        self.process = subprocess.Popen([str(it) for it in side.command(option)], env=ENVIRONMENT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors, bufsize=0)
        self.answer("ok")
        self.first = time.perf_counter() - began

    def answer(self, wanted):
        if not select.select([self.process.stdout], [], [], LIMIT)[0]:
            raise Problem(f"no answer in {LIMIT} s")
        said = os.read(self.process.stdout.fileno(), 100).decode(errors="replace")
        now = time.perf_counter()
        if said != f"{wanted}\n":
            self.errors.seek(0)
            raise Problem(f"the session said {said!r} and not {wanted}\n{shown(self.errors.read())}")
        return now

    def tell(self):
        if not self.watches:
            self.process.stdin.write(b"\n")

    def quiet(self):
        if select.select([self.process.stdout], [], [], 0.05)[0]:
            raise Problem("the session built again without an edit")

    def used(self):
        fields = Path(f"/proc/{self.process.pid}/stat").read_text().rpartition(")")[2].split()
        most = re.search(r"VmHWM:\s+(\d+)", Path(f"/proc/{self.process.pid}/status").read_text())
        return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK"), int(most[1]) / 1024

    def end(self):
        self.process.kill()
        self.process.wait()
        self.errors.close()


# ----------------------------------------------------------------------------------------------------------- the race

samples = collections.defaultdict(list)  # (row, column) -> milliseconds
used = collections.defaultdict(list)  # (row, column) -> processor milliseconds and MiB
reasons = {}


def note(row, column, seconds, processor=None, mib=None):
    samples[row, column].append(seconds * 1000)
    if processor is not None:
        used[row, column].append((processor * 1000, mib))


def attempt(what, function, *arguments):
    """A side that can't do something says why, and the race goes on."""
    try:
        return function(*arguments)
    except (Problem, OSError) as problem:
        reasons[what] = str(problem)
        print(f"!! {what}: {problem}", flush=True)
        return None


BODY, CONSTANT, NOTHING = "one line of a function's body", "a constant that other functions read", "nothing edited"
MISTAKE, SCRATCH = "a mistake in one line, until it's reported", "from nothing"
WAYS = {"build": "Blood, runs", "run": "Blood, `blood run`", "its own backend": "Blood, its own backend, runs"}


def places(program, turns):
    return [program.places[it % PLACES]["k"] for it in range(turns)]


def blood_block(blood, turns):
    copy = blood.copy
    for row, chosen in ((BODY, places(copy.program, turns)), (CONSTANT, ["rate"] * turns)):
        blood.check()
        for place in chosen:
            began = copy.edit(place)
            ended = blood.check()
            note(row, "Blood, checked", time.perf_counter() - began, ended.processor, ended.mib)
        for place in chosen if row == BODY else []:
            began = copy.edit(place)
            ended = blood.check(copy.offsets[place][0].relative_to(copy.folder))
            note(row, "Blood, that file checked", time.perf_counter() - began, ended.processor, ended.mib)
        for how, column in list(WAYS.items()):
            try:
                blood.runs(how)  # so that the first sample has only its own edit to build
                for place in chosen:
                    began = copy.edit(place)
                    done, ended = blood.runs(how)
                    note(row, column, done - began, ended.processor, ended.mib)
            except Problem as problem:
                if how == "build":
                    raise
                del WAYS[how]
                reasons[column] = str(problem)
                print(f"!! {column}: {problem}", flush=True)
    for _ in range(turns):
        ended = blood.check()
        note(NOTHING, "Blood, checked", ended.seconds, ended.processor, ended.mib)
        began = time.perf_counter()
        done, ended = blood.runs()
        note(NOTHING, "Blood, runs", done - began, ended.processor, ended.mib)
    for place in places(copy.program, turns):
        path, line = copy.where(place)
        right = copy.current(place)
        began = copy.put(place, "false")
        ended = run([BLOOD, "check"], copy.folder, check=False)
        took = time.perf_counter() - began
        copy.put(place, right)
        said = ended.said + ended.errors
        if ended.status == 0 or path.name not in said or not re.search(rf"\b{line}\b", said):
            raise Problem(f"the mistake in {path.name}:{line} wasn't reported: status {ended.status}\n{shown(said)}")
        note(MISTAKE, "Blood, checked", took, ended.processor, ended.mib)
        blood.check()
    if blood.helpers():
        print("its processes that are left:", blood.helpers(), flush=True)


def session_block(rattled, option, turns):
    copy = rattled.copy
    column = "Rattled, watching" if option == "--watch" else "Rattled, told by a line"
    session = Session(rattled, option)
    try:
        note("a session's first build", f"{column}, checked", session.first)
        has_to_print(rattled.executable, copy.number)
        for row, chosen in ((BODY, places(copy.program, turns)), (CONSTANT, ["rate"] * turns), (NOTHING, [None] * turns)):
            if row == NOTHING and session.watches:
                continue
            before, _ = session.used()
            for place in chosen:
                session.quiet()
                began = copy.edit(place) if place is not None else time.perf_counter()
                session.tell()
                done = session.answer("ok")
                note(row, f"{column}, checked", done - began)
                note(row, f"{column}, runs", has_to_print(rattled.executable, copy.number) - began)
            after, mib = session.used()
            used[row, f"{column}, runs"].append(((after - before) * 1000 / len(chosen), mib))
        for place in places(copy.program, turns):
            session.quiet()
            path, line = copy.where(place)
            right = copy.current(place)
            began = copy.put(place, "false")
            session.tell()
            done = session.answer("failed")
            note(MISTAKE, f"{column}, checked", done - began)
            session.errors.flush()
            said = (SAID / f"session{option}").read_text()
            if f"{path.name}:{line}:" not in said:
                raise Problem(f"the mistake in {path.name}:{line} wasn't reported:\n{shown(said)}")
            copy.put(place, right)
            session.tell()
            session.answer("ok")
    finally:
        session.end()


def process_block(rattled, turns):
    for place in places(rattled.copy.program, turns):
        began = rattled.copy.edit(place)
        ended = rattled.build()
        note(BODY, "Rattled, new process, checked", time.perf_counter() - began, ended.processor, ended.mib)
        note(BODY, "Rattled, new process, runs", has_to_print(rattled.executable, rattled.copy.number) - began)


def from_nothing(blood, rattled):
    blood.forget()
    ended = blood.check()
    note(SCRATCH, "Blood, checked", ended.seconds, ended.processor, ended.mib)
    blood.forget()
    began = time.perf_counter()
    done, ended = blood.runs()
    note(SCRATCH, "Blood, runs", done - began, ended.processor, ended.mib)
    rattled.executable.unlink(missing_ok=True)
    began = time.perf_counter()
    ended = rattled.build()
    note(SCRATCH, "Rattled, new process, checked", time.perf_counter() - began, ended.processor, ended.mib)
    note(SCRATCH, "Rattled, new process, runs", has_to_print(rattled.executable, rattled.copy.number) - began)


# ------------------------------------------------------------------------------ what the programs check while they run

COUNT = """\
pub fn count(n: u64) -> u64 {
    let mut c: u64 = 0;
    while c < n {
        c += 1;
    }
    c
}
"""
# What each program works out, in Rattle and in Blood. No compiler can know the numbers without running `count`.
CHECKS = {
    "an index that is too large": ("[1u64, 2, 3, 4][count(9) as usize]", "[1u64, 2, 3, 4][count(9)]"),
    "a sum that doesn't fit": ("u64::MAX - count(3) + count(9)", "std.u64.MAX - count(3) + count(9)"),
    "a difference below zero": ("count(3) - count(9)", "count(3) - count(9)"),
    "a division by zero": ("count(9) / (count(3) - 3)", "count(9) / (count(3) - 3)"),
    "300 as a u8": ("count(300) as u8", "count(300).to_u8()"),
}


def checks(blood, rattled):
    print("\n== what the built programs check while they run: each of these has to stop its program, or the page says that it doesn't")
    for number, (what, (ours, theirs)) in enumerate(CHECKS.items()):
        folder = WORK / f"checks/ours{number}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "main.rt").write_text(f'{COUNT}\n#[unconfined]\nfn main() {{\n    let it = {ours};\n    println!("{{}}", it);\n}}\n')
        words = [*rattled.words, "--crate-name", "one", "--output", folder / "one", *rattled.library, f"one={folder}/main.rt,core,std"]
        if attempt(f"Rattled, {what}", run, words):
            ended = run([folder / "one"], check=False)
            print(f"Rattled, {what}: status {ended.status}, {shown(ended.said + ended.errors, 300)!r}")
        folder = WORK / f"checks/theirs{number}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "package.blood").write_text('Package {\n    name: "one"\n    entry: "one.main"\n}\n')
        main = f'pub fn main() needs {{ std.sys.Stdio }} fails {{ std.sys.IoError }} {{\n    let it = {theirs}\n    std.sys.Stdio.write_out("$it\\n")?\n}}\n'
        (folder / "main.blood").write_text(f"namespace one\n\n{in_blood(COUNT)}\n{main}")
        if attempt(f"Blood, {what}", run, [BLOOD, "build", "--dev", "one.main", "-o", folder / "one"], folder):
            ended = run([folder / "one"], check=False)
            print(f"Blood, {what}: status {ended.status}, {shown(ended.said + ended.errors, 300)!r}")


# ---------------------------------------------------------------------------------------- one function with a contract

# `midpoint` from rattle/docs/FIRST_PROGRAM.md. Blood's contract says the same.
OUR_GUIDE = """\
#[unconfined]
fn main() {
    println!("{}", midpoint(3, 5));
    println!("{}", midpoint(100, 200));
}

fn midpoint(low: u8, high: u8) -> u8
    requires { low ≤ high }
    ensures { result ≡ (low + high) / 2 }
{
    $body
}
"""
THEIR_GUIDE = """\
namespace guide

pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError } {
    std.sys.Stdio.write_out("$${midpoint(3, 5)}\\n")?
    std.sys.Stdio.write_out("$${midpoint(100, 200)}\\n")?
}

fn midpoint(low: u8, high: u8) -> u8
    requires low <= high
    ensures { r => r.to_u64() == (low.to_u64() + high.to_u64()) / 2 }
{
    $body
}
"""
RIGHT = "low + (high - low) / 2"
WRONG = "low / 2 + high / 2"  # false for 3 and 5, and not for 100 and 200
SAME = ["(high - low) / 2 + low", "high - (high - low) / 2 - (high - low) % 2", "low + (high - low - (high - low) % 2) / 2"]
CONTRACT = "one line of a function with a contract"


def contract(turns):
    print("\n== one function with a contract: Blood checks it for the values that come up, and Rattled proves it for all")
    ours, theirs = WORK / "ours/guide", WORK / "theirs/guide"
    (ours / "src").mkdir(parents=True, exist_ok=True)
    theirs.mkdir(parents=True, exist_ok=True)
    (theirs / "package.blood").write_text('Package {\n    name: "guide"\n    entry: "guide.main"\n}\n')
    whole, only = RATTLED / "rattle-run", RATTLED.parent / "newer/rattle-run"
    executable = WORK / "guide-app"

    def put(body):
        (theirs / "main.blood").write_text(Template(THEIR_GUIDE).substitute(body=body))
        (ours / "src/main.rt").write_text(Template(OUR_GUIDE).substitute(body=body))
        return time.perf_counter()

    def blood_built():
        return run([BLOOD, "build", "--dev", "guide.main", "-o", executable], theirs)

    def right(built, ended):
        if ended.said.split() != ["4", "150"]:
            raise Problem(f"printed {shown(ended.said + ended.errors)}")
        return built

    put(RIGHT)
    if not attempt("Blood, the contract", lambda: right(blood_built(), run([executable]))) or not attempt("Rattled, the contract", run, [only, "--only", "midpoint", ours]):
        return
    # Each of these is a new text with the same answers, since (high - low) / 2 is at most 127.
    bodies = [f"{RIGHT} % {200 + it}" for it in range(turns)]
    put(bodies[0])
    if not attempt(f"Rattled proves `{bodies[0]}`", run, [only, "--only", "midpoint", ours]):
        bodies = [SAME[it % len(SAME)] for it in range(turns)]
    for body in bodies:
        def timed(column, function):
            began = put(body)
            ended = function()
            note(CONTRACT, column, time.perf_counter() - began, ended.processor, ended.mib)

        attempt("Blood, checked", timed, "Blood, checked", lambda: run([BLOOD, "check"], theirs))
        put(RIGHT)
        blood_built()
        attempt("Blood, runs", timed, "Blood, runs", lambda: right(blood_built(), run([executable])))
        attempt("Rattled, that function is proved", timed, "Rattled, that function proved", lambda: run([only, "--only", "midpoint", ours]))

        def proved():
            ended = run([whole, ours])
            return right(ended, ended)

        attempt("Rattled, all is proved and runs", timed, "Rattled, all proved, runs", proved)
    put(WRONG)
    for what, function in (("Blood", lambda: (blood_built(), run([executable], check=False))[1]), ("Rattled", lambda: run([only, "--only", "midpoint", ours], check=False))):
        ended = attempt(f"{what}, a wrong body", function)
        if ended:
            print(f"{what}, `{WRONG}` under the same contract: status {ended.status}\n{shown(ended.said + ended.errors, 900)}")


# --------------------------------------------------------------------------------------------------------------- order


def why(blood):
    """Blood refuses the program. Each construct by itself shows all of its reasons, and not just the first."""
    for kind, (_, text) in KINDS.items():
        folder = WORK / f"alone/{kind}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "package.blood").write_text('Package {\n    name: "p0"\n}\n')
        values = {"k": 1, "q": 7, "c": 5, "m": 60, "t": 30, "edit": 10007, "table": "2, 3, 4, 50, 60, 70, 80", "rate": "RATE", "call": "leaf0"}
        leaf = KINDS["leaf"][1].substitute({**values, "k": 0})
        (folder / "lib.blood").write_text(f"namespace p0\npub const RATE: u64 = 10007\n\n{leaf}\n{text.substitute(values)}")
        ended = run([BLOOD, "check"], folder, check=False)
        print(f"-- {kind} alone: status {ended.status}\n{shown(ended.said + ended.errors, 3000)}\n{(folder / 'lib.blood').read_text() if ended.status else ''}")


def middle(values):
    return f"{statistics.median(values):,.1f} ({min(values):,.1f} to {max(values):,.1f}, {len(values)})"


def report():
    print("\n== milliseconds, median (fastest to slowest, number of samples)")
    for row in dict.fromkeys(row for row, _ in samples):
        print(f"\n{row}")
        for (its, column), values in samples.items():
            if its == row:
                more = used.get((row, column))
                cost = f"   processor {statistics.median(it[0] for it in more):,.0f} ms, memory {max(it[1] for it in more):,.0f} MiB" if more else ""
                print(f"  {column:34} {middle(values)}{cost}")
    for what, reason in reasons.items():
        print(f"\nNot run: {what}: {reason}")
    print("\nRAW " + json.dumps({"lines": LINES, "samples": [[*key, [round(it, 3) for it in values]] for key, values in samples.items()]}))


def main():
    for it in (WORK, SAID):
        shutil.rmtree(it, ignore_errors=True)
        it.mkdir(parents=True)
    with multiprocessing.get_context("fork").Pool(1) as pool:
        copies = pool.apply(written, (LINES,))
    program = copies[0].program
    for copy in copies:
        print(f"{copy.folder.name}: {copy.lines:,} lines without blanks and comments, {program.sizes['files']} files, {len(program.packages())} packages and a main one, "
              f"{program.sizes['functions']:,} functions, {len(program.readers)} read the constant, SHA-256 {copy.hash}")
        first = copy.name("p0", "m0000").read_text().splitlines()
        print("\n".join(f"  | {it}" for it in [*first[:64], "..."]))
    print(f"both have to print {copies[0].number}")
    blood, rattled = Blood(copies[0]), Rattled(copies[1])
    print(shown(run([BLOOD, "--version"]).said), "|", shown(run([RATTLED / "build/rattle", "--version"]).said))
    nothing = [run(["/bin/true"]).seconds * 1000 for _ in range(200)]
    print(f"starting a program that does nothing: {statistics.median(nothing):.2f} ms, which is in each time of a new process", flush=True)

    ready = attempt("Blood, the first check after its installation", blood.check)
    if ready:
        print(f"Blood's first check after its installation: {ready.seconds:.2f} s, {shown(ready.said + ready.errors, 400)!r}")
        ready = attempt("Blood, its first build", blood.runs)
        lint = run([BLOOD, "lint"], blood.copy.folder, check=False)
        print(f"blood lint: status {lint.status}\n{shown(lint.said + lint.errors, 2500)}")
        print("its processes that are left:", blood.helpers())
        place = blood.copy.program.places[0]["k"]
        for words in (["check"], ["build", "--dev", "app.main", "-o", blood.executable]) if ready else ():
            blood.copy.edit(place)
            profile = run([BLOOD, "--self-profile", *words], blood.copy.folder, check=False)
            print(f"blood --self-profile {words[0]}, one line edited:\n{shown(profile.said + profile.errors, 3000)}")
        for it in sorted((Path(ENVIRONMENT["HOME"]) / ".cache/blood").glob("*/*")):
            size = sum(file.stat().st_size for file in it.rglob("*") if file.is_file() and not file.is_symlink())
            print(f"  its cache: {it.parent.name}/{it.name} {size / 2**20:.1f} MiB")
    else:
        why(blood)
    ours = attempt("Rattled, its first build", lambda: (rattled.build(), has_to_print(rattled.executable, rattled.copy.number)))
    sys.stdout.flush()

    if ready and ours:
        for _ in range(REBUILDS):
            attempt(SCRATCH, from_nothing, blood, rattled)
    blocks = []
    if ready:
        blocks.append(("Blood", blood_block, blood))
    if ours:
        blocks += [("Rattled, watching", lambda it, turns: session_block(it, "--watch", turns), rattled),
                   ("Rattled, told by a line", lambda it, turns: session_block(it, "--incremental", turns), rattled),
                   ("Rattled, new process", process_block, rattled)]
    for turn in range(ROUNDS):
        for number in range(len(blocks)):
            name, block, side = blocks[(turn + number) % len(blocks)]
            attempt(f"{name}, round {turn + 1}", block, side, EDITS)
    if ONCE:
        attempt("the contract", contract, ROUNDS * EDITS)
        attempt("the checks", checks, blood, rattled)
    report()
    sys.exit(0 if ready and ours else 3)


if __name__ == "__main__":
    main()
