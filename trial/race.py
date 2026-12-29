#!/usr/bin/env python3
"""TRIAL. A race between Blood and Rattled: the same program in both languages, edited one line at a time.

    race.py RATTLED BLOOD WORK LINES ROUNDS EDITS    RATTLED is the folder of a release, BLOOD the installed command

One text and five rules make both programs, so a line here is the same line there (RULES). Each program prints one number.
This script works that number out by itself, for each edit anew, and a wrong one is an error of the side that printed it.

What is timed starts when the edited file is closed. "Checked" ends when the tool says that the text is right, and "runs"
when the new executable has ended and has printed the new number. Both sides take turns on one machine.

- Blood: `blood check`, `blood build --dev` and `blood run`, each a process of its own over Blood's store, as its documents
  say, and `blood build --dev` once more with the backend that it has for this processor, which a variable switches on.
- Blood with its daemon: the same commands with BLOOD_DAEMON=1, which leaves a process running that serves them. A command that
  it can't serve runs without it, and nobody is told. So a series counts only if the daemon's own numbers show each command of
  it, and the script's status is 1 if they don't. It may hold as much memory as our session.
- Rattled: `rattle build --unproved`, once with --watch, which has to notice the edit by itself, once with --incremental,
  which is told by a line, and once as a new process, which keeps nothing.

An edit replaces a number, or adds a comment line at the top of a file, so that all that lies below moves. Then a function
that was only moved is made to stop, and has to name its line of now.

Both leave their usual checks in the program. With ONCE=1, the last parts show those, and one function with a contract on
both sides. A row that can't run says why, and the others go on. The status is 3 if a side can't build the program at all.
Then the other side still runs one round, so that the page can say what it does at that size.

A series is the samples of one row and column in one round. It ends after EDITS samples or after SERIES seconds, but has at
least one. That rule stood before the first run, and each row says how many samples it has. Before each edit both sides rest
for as long. Our watching session notices the first edit of a file later than the next ones, so those are a row of their own.

With CLAIM=FOLDER, it times only what Blood's README says of itself: one edited line in its own repository, which lies there.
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
from types import SimpleNamespace

RATTLED, BLOOD, WORK = (Path(it).resolve() for it in sys.argv[1:4])
LINES, ROUNDS, EDITS = (int(it) for it in sys.argv[4:7])
PER_FILE, PER_PACKAGE = (500, 20_000) if LINES > 2000 else (250, 500)  # a rehearsal also needs several of each
READERS = 100  # how many functions read the constant
PLACES = 5
ONCE = os.environ.get("ONCE") == "1"
CLAIM = os.environ.get("CLAIM")
REBUILDS = 5 if LINES <= 100_000 else 3  # from nothing
LIMIT = int(os.environ.get("LIMIT", "300"))  # seconds for one command
LARGE = LINES > 200_000
if LARGE:
    LIMIT = min(LIMIT, 600)
SERIES = 40 if LARGE else 60  # seconds for one row and column in one round
REST = 0.05  # seconds before each edit
BEGAN = time.monotonic()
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
WORD = os.environ.get("WORD") or "total"  # the name of each file's last function, of five letters
assert len(WORD) == 5
CLAUSE = os.environ.get("CLAUSE") == "1"  # whether that function promises something, which needs a permission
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


def exchange(path, text):
    """Puts a new file in the place of an old one, in one step, so that nobody reads half of it. Gives the time after that."""
    beside = WORK / "beside"
    beside.write_text(text)
    os.replace(beside, path)
    return time.perf_counter()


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
        if CLAUSE and not self.blood:
            text = text.replace("pub fn total() -> u64 {", "#[allow(unproved_code)]\npub fn total() -> u64 ensures { 0 < 1 } {")
        text = text.replace("total()", f"{WORD}()")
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

    def add(self, place):
        """Adds a comment line at the top of a place's file. What the program prints stays the same."""
        self.fresh += 1
        path, line = self.offsets[place][0], f"// One more line, {self.fresh}.\n"
        for it, (its, offset) in self.offsets.items():
            if its == path:
                self.offsets[it] = (its, offset + len(line))
        return exchange(path, line + path.read_text())

    def stop(self, stops):
        """Has the program stop in a function of the first file, or not any more: main gives it a number that is too large."""
        path = self.name("app", "main")
        call = self.line(f"    sum += {self.path('app', 0, 0)}leaf0({2**64 - 1});\n")
        first = self.line("    sum += p0::total();\n")
        exchange(path, path.read_text().replace(call, "").replace(first, call + first if stops else first))
        text = self.name("p0", "m0000").read_text()
        return text[: text.index("leaf0(")].count("\n") + 2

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


def holding(pid):
    """The MiB that a process holds now, and the most that it held."""
    try:
        text = Path(f"/proc/{pid}/status").read_text()
        return [int(re.search(rf"{it}:\s+(\d+)", text)[1]) / 1024 for it in ("VmRSS", "VmHWM")]
    except (OSError, TypeError):
        return [0, 0]


def memory_limit():
    """How much memory each side may use here, in words. The workflow sets it, for both the same."""
    try:
        own = Path("/proc/self/cgroup").read_text().strip().rpartition(":")[2]
        return f"{int((Path('/sys/fs/cgroup') / own.lstrip('/') / 'memory.max').read_text()) / 2**30:.0f} GiB"
    except (OSError, ValueError):
        return "all of the machine's memory"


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
    if check and ended.status == -signal.SIGKILL:
        raise Problem(f"{Path(words[0]).name} {' '.join(map(str, words[1:4]))}: ended from outside, as at the limit on memory. Each side may use {memory_limit()}")
    if check and ended.status:
        raise Problem(f"{Path(words[0]).name} {' '.join(map(str, words[1:4]))}: status {ended.status}\n{shown(ended.said + ended.errors)}")
    return ended


def has_to_print(executable, number):
    ended = run([executable])
    if ended.said.split() != [str(number)]:
        raise Problem(f"{executable} printed {shown(ended.said)} and not {number}")
    return time.perf_counter()


OWN = {"BLOOD_DEV_BACKEND": "x64", "BLOOD_DEV_STRICT": "1"}  # with STRICT it fails where it would otherwise take LLVM without a word
DAEMON = {"BLOOD_DAEMON": "1", "BLOOD_DAEMON_MAX_MB": str(14 * 1024)}  # as much as our session may have. It's 1 GiB if nothing is said


class Blood:
    name = "Blood"
    more = {}

    def __init__(self, copy):
        self.copy, self.executable = copy, WORK / "blood-app"

    def command(self, *words, check=True, more=None):
        return run([BLOOD, *words], self.copy.folder, check=check, more={**self.more, **(more or {})})

    def check(self, *what, check=True):
        return self.command("check", *what, check=check)

    def checks(self, *what):
        ended = self.check(*what)
        return time.perf_counter(), ended

    def executable_of(self, how):
        return self.executable.with_name(f"{self.executable.name}-own") if how == "its own backend" else self.executable

    def build(self, how="build"):
        return self.command("build", "--dev", "app.main", "-o", self.executable_of(how), more=OWN if how == "its own backend" else None)

    def status(self):
        """Only its daemon has one."""

    def had(self, before, commands):
        """Only its daemon has to prove that it did the work."""

    def runs(self, how="build"):
        """Builds the program and has it print the right number. Gives the time at which it had, and what the build took."""
        if how == "run":
            ended = self.command("run", "app.main")
            if ended.said.split()[-1:] != [str(self.copy.number)]:
                raise Problem(f"blood run printed {shown(ended.said + ended.errors)} and not {self.copy.number}")
            return time.perf_counter(), ended
        ended = self.build(how)
        return has_to_print(self.executable_of(how), self.copy.number), ended

    @staticmethod
    def helpers():
        """Its processes that outlive a command: up to four, for half a minute, if its own backend is switched on."""
        found = {}
        for it in Path("/proc").glob("[0-9]*"):
            try:
                if it.stat().st_uid == os.getuid() and int(it.name) != os.getpid():
                    found[int(it.name)] = (it / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")[:120]
            except OSError:
                pass
        return {pid: words for pid, words in found.items() if "blood" in words}

    def aside(self):
        """The processor seconds of those processes so far. No command's own time has them."""
        ticks = 0
        for pid in self.helpers():
            try:
                fields = Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()
                ticks += sum(map(int, fields[11:15]))
            except OSError:
                pass
        return ticks / os.sysconf("SC_CLK_TCK")

    def forget(self):
        """Empties its store of this program and its cache of machine code, and keeps what belongs to the installation."""
        for pid in self.helpers():
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        self.forget_all()
        self.executable.unlink(missing_ok=True)

    @staticmethod
    def forget_all():
        for it in ("v1/ws", "objs"):
            shutil.rmtree(Path(ENVIRONMENT["HOME"]) / ".cache/blood" / it, ignore_errors=True)


class Resident(Blood):
    """Blood with the process that BLOOD_DAEMON=1 leaves running. The first command starts it. It belongs to one set of variables,
    so its own backend has one of its own."""

    def __init__(self, copy, how="build"):
        super().__init__(copy)
        self.more = {**DAEMON, **(OWN if how == "its own backend" else {})}
        self.executable = WORK / "blood-app-daemon"
        self.pid = None

    def status(self):
        now = json.loads(self.command("daemon", "status", "--json").said)
        self.pid = now["pid"]
        return now

    def had(self, before, commands):
        """Compares its numbers with those from before. It has to be the same process, unless there was none before."""
        now = self.status()
        if before and now["pid"] != before["pid"]:
            raise Problem(f"its daemon ended by itself, and another one began: {before} and then {now}")
        grown = {it: now[it] - (before[it] if before else 0) for it in ("requests", "session_hits", "session_misses", "cache_hits", "cache_misses")}
        # A command that it gives back counts as a request, but looks for nothing that it kept.
        if grown["requests"] != commands or sum(grown.values()) - commands < commands:
            faults.append(f"{commands} commands were for Blood's daemon, and it had {grown}")
            raise Problem(faults[-1])
        return grown

    def end(self):
        """Ends it, so that it takes nothing from the next block."""
        run([BLOOD, "daemon", "stop"], self.copy.folder, check=False, more=self.more)
        for _ in range(1000):
            if not self.pid or not Path(f"/proc/{self.pid}").exists():
                return
            time.sleep(0.01)
        os.kill(self.pid, signal.SIGKILL)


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
        self.began = time.perf_counter()
        self.process = subprocess.Popen([str(it) for it in side.command(option)], env=ENVIRONMENT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors, bufsize=0)
        try:
            self.first = self.answer("ok") - self.began
        except Problem:
            self.end()
            raise

    def answer(self, wanted):
        if not select.select([self.process.stdout], [], [], min(LIMIT, 300))[0]:
            raise Problem(f"no answer in {min(LIMIT, 300)} s")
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
        if select.select([self.process.stdout], [], [], REST)[0]:
            raise Problem("the session built again without an edit")

    def used(self):
        fields = Path(f"/proc/{self.process.pid}/stat").read_text().rpartition(")")[2].split()
        return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK"), holding(self.process.pid)[1]

    def end(self):
        self.process.kill()
        self.process.wait()
        self.errors.close()


# ----------------------------------------------------------------------------------------------------------- the race

samples = collections.defaultdict(list)  # (row, column) -> milliseconds
used = collections.defaultdict(list)  # (row, column) -> processor milliseconds and MiB
held = collections.defaultdict(list)  # what stays between two commands -> MiB at the end of its block, and the most
reasons = {}
faults = []  # each makes the script's status 1
named = set()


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
ADDED, FIRST = "a comment line added at the top of a file", "the same, as the session's first edit of that file"
MISTAKE, SCRATCH = "a mistake in one line, until it's reported", "from nothing"
ALONE = "the finished program once more, without a build"
WAYS_OWN = "Blood, its own backend, runs"
WAYS = {"build": "Blood, runs", "run": "Blood, `blood run`", "its own backend": WAYS_OWN}
RESIDENT = {"build": "Blood, its daemon", "its own backend": "Blood, its daemon and own backend"}
if LINES > 2000:
    del WAYS["run"]  # it took as long as the build in both rehearsals


def places(program, turns):
    return [program.places[it % PLACES]["k"] for it in range(turns)]


def within(chosen):
    """Gives each place, or as many as fit into the time that a series has in a round. The first always does."""
    began = time.monotonic()
    for it in chosen:
        time.sleep(REST)
        yield it
        if time.monotonic() - began > SERIES:
            return


def once_more(column, executable, number):
    """What the program itself takes, which is in each time until it has run."""
    for _ in range(PLACES):
        time.sleep(REST)
        began = time.perf_counter()
        note(ALONE, column, has_to_print(executable, number) - began)


def names_its_line(side, copy, build, executable):
    """Not timed, and once for each way to build. The lines above it moved this function, and nothing else touched it."""
    if side in named:
        return
    named.add(side)
    try:
        line = copy.stop(True)
        build()
        ended = run([executable], check=False)
        said = ended.said + ended.errors
        right = ended.status != 0 and re.search(rf"\bm0000\.\w+:{line}\b", said)
        print(f"{side}: a function that was only moved stops, and {'names its line' if right else '!! DOES NOT NAME ITS LINE'}, {line}: {shown(said, 200)!r}", flush=True)
    finally:
        copy.stop(False)
    build()


def series(blood, row, column, chosen, change, function):
    """Blood's samples of one row and column. With its daemon they count only if that says that it had each command."""
    function()  # so that the first sample has only its own edit to take in
    before, aside, taken = blood.status(), blood.aside(), []
    for place in within(chosen):
        began = change(place)
        done, ended = function()
        taken.append((done - began, ended))
    more = max(0, blood.aside() - aside) / len(taken)
    blood.had(before, len(taken))
    for seconds, ended in taken:
        note(row, column, seconds, ended.processor + more, ended.mib)


def mistakes(blood, column, chosen):
    copy, taken, before = blood.copy, [], blood.status()
    for place in within(chosen):
        path, line = copy.where(place)
        right = copy.current(place)
        began = copy.put(place, "false")
        ended = blood.check(check=False)
        taken.append((time.perf_counter() - began, ended))
        copy.put(place, right)
        said = ended.said + ended.errors
        if ended.status == 0 or path.name not in said or not re.search(rf"\b{line}\b", said):
            raise Problem(f"the mistake in {path.name}:{line} wasn't reported: status {ended.status}\n{shown(said)}")
        blood.check()
    blood.had(before, 2 * len(taken))
    for seconds, ended in taken:
        note(MISTAKE, column, seconds, ended.processor, ended.mib)


def rows_of(copy, turns):
    five = places(copy.program, turns)
    return (BODY, five, copy.edit), (ADDED, five, copy.add), (CONSTANT, ["rate"] * turns, copy.edit)


def blood_block(blood, turns, alone=False):
    copy, five = blood.copy, places(blood.copy.program, turns)
    for row, chosen, change in rows_of(copy, turns)[: 2 if alone else 3]:
        series(blood, row, "Blood, checked", chosen, change, blood.checks)
        if row == BODY and not alone:  # Blood's documents advise to check only the file. The page has the faster of the two
            asked = {}

            def edit(place):
                asked["file"] = copy.offsets[place][0].relative_to(copy.folder)
                return copy.edit(place)

            edit(chosen[0])
            series(blood, row, "Blood, that file checked", chosen, edit, lambda: blood.checks(asked["file"]))
        for how, column in list(WAYS.items())[: 1 if alone else None]:
            try:
                series(blood, row, column, chosen, change, lambda how=how: blood.runs(how))
                if row == BODY and how != "run":
                    once_more(column, blood.executable_of(how), copy.number)
                if row == ADDED and how != "run":
                    names_its_line(column, copy, lambda how=how: blood.build(how), blood.executable_of(how))
            except Problem as problem:
                if how == "build":
                    raise
                del WAYS[how]
                reasons[column] = str(problem)
                print(f"!! {column}: {problem}", flush=True)
    if alone:
        return
    for _ in within(range(turns)):
        ended = blood.check()
        note(NOTHING, "Blood, checked", ended.seconds, ended.processor, ended.mib)
        time.sleep(REST)
        began = time.perf_counter()
        done, ended = blood.runs()
        note(NOTHING, "Blood, runs", done - began, ended.processor, ended.mib)
    mistakes(blood, "Blood, checked", five)
    if blood.helpers():
        print("its processes that are left:", blood.helpers(), flush=True)
        each = [holding(pid) for pid in blood.helpers()]
        held["Blood, its own backend's processes"].append([sum(it) for it in zip(*each)])


def resident_block(blood, turns):
    """The same edits with its daemon, which lasts as long as our session does, for one round. The checks come first, so that a
    build that needs too much memory leaves them their numbers."""
    copy = blood.copy
    for how, name in list(RESIDENT.items()):
        side = Resident(copy, how)
        try:
            if how == "build":
                for row, chosen, change in rows_of(copy, turns):
                    series(side, row, f"{name}, checked", chosen, change, side.checks)
                mistakes(side, f"{name}, checked", places(copy.program, turns))
                print(f"{name}, after its checks: {side.status()}, holds {holding(side.pid)[0]:,.0f} MiB", flush=True)
            for row, chosen, change in rows_of(copy, turns):
                series(side, row, f"{name}, runs", chosen, change, lambda: side.runs(how))
                if row == BODY:
                    once_more(f"{name}, runs", side.executable_of(how), copy.number)
                if row == ADDED:
                    names_its_line(name, copy, lambda: side.build(how), side.executable_of(how))
            held[name].append(holding(side.pid))
            print(f"{name}, at the end: {side.status()}, holds {held[name][-1][0]:,.0f} MiB, at most {held[name][-1][1]:,.0f}", flush=True)
        except Problem as problem:
            reasons[f"{name}, builds" if samples.get((MISTAKE, f"{name}, checked")) else name] = str(problem)
            print(f"!! {name}: {problem}", flush=True)
            if how != "build":
                del RESIDENT[how]
            elif LARGE and DAEMON["BLOOD_DAEMON_MAX_MB"] == str(14 * 1024):
                # At half of its ceiling it begins to give memory back, and at all of it the kernel has ended it already.
                DAEMON["BLOOD_DAEMON_MAX_MB"] = str(7 * 1024)
                print("from now on its daemon may hold 7 GiB, so that it gives memory back in time", flush=True)
        finally:
            side.end()


def session_block(rattled, option, turns):
    copy = rattled.copy
    column = "Rattled, watching" if option == "--watch" else "Rattled, told by a line"
    rattled.executable.unlink(missing_ok=True)
    session = Session(rattled, option)

    def build():
        session.tell()
        session.answer("ok")

    try:
        note(SCRATCH, f"{column}, checked", session.first)
        note(SCRATCH, f"{column}, runs", has_to_print(rattled.executable, copy.number) - session.began)
        five, edited = places(copy.program, turns), set()
        for row, chosen, change in ((BODY, five, copy.edit), (ADDED, five, copy.add), (CONSTANT, ["rate"] * turns, copy.edit), (NOTHING, [None] * turns, lambda _: time.perf_counter())):
            if row == NOTHING and session.watches:
                continue
            before, _ = session.used()
            for place in chosen:
                file = copy.offsets[place][0] if place is not None else None
                its = FIRST if session.watches and row == BODY and file not in edited else row
                edited.add(file)
                session.quiet()
                began = change(place)
                session.tell()
                done = session.answer("ok")
                note(its, f"{column}, checked", done - began)
                note(its, f"{column}, runs", has_to_print(rattled.executable, copy.number) - began)
            after, mib = session.used()
            used[row, f"{column}, runs"].append(((after - before) * 1000 / len(chosen), mib))
            held[column].append(holding(session.process.pid))
            if row == BODY:
                once_more(f"{column}, runs", rattled.executable, copy.number)
            if row == ADDED:
                session.quiet()
                names_its_line(column, copy, build, rattled.executable)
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
    copy, five = rattled.copy, places(rattled.copy.program, turns)
    for row, chosen, change in ((BODY, five, copy.edit), (ADDED, five, copy.add), (CONSTANT, ["rate"] * turns, copy.edit)):
        for place in within(chosen):
            began = change(place)
            ended = rattled.build()
            note(row, "Rattled, new process, checked", time.perf_counter() - began, ended.processor, ended.mib)
            note(row, "Rattled, new process, runs", has_to_print(rattled.executable, copy.number) - began)
    once_more("Rattled, new process, runs", rattled.executable, copy.number)
    for place in within(five):
        path, line = copy.where(place)
        right = copy.current(place)
        began = copy.put(place, "false")
        ended = run(rattled.command(), check=False)
        took = time.perf_counter() - began
        copy.put(place, right)
        if ended.status == 0 or f"{path.name}:{line}:" not in ended.errors:
            raise Problem(f"the mistake in {path.name}:{line} wasn't reported: status {ended.status}\n{shown(ended.errors)}")
        note(MISTAKE, "Rattled, new process, checked", took, ended.processor, ended.mib)


def first_of_daemon(blood, column, function):
    """From nothing, and its daemon has to start too, as our session has in the row beside it."""
    blood.forget()
    side = Resident(blood.copy)
    try:
        began = time.perf_counter()
        done, ended = function(side)
        side.had(None, 1)
        note(SCRATCH, column, done - began, ended.processor + side.aside(), holding(side.pid)[1])
    finally:
        side.end()


def from_nothing(blood, rattled, turn):
    if turn == 0 or not LARGE:
        attempt("Blood's first check with its daemon", first_of_daemon, blood, f"{RESIDENT['build']}, checked", Resident.checks)
        attempt("Blood's first build with its daemon", first_of_daemon, blood, f"{RESIDENT['build']}, runs", Resident.runs)
    if WAYS_OWN not in reasons:
        blood.forget()
        began = time.perf_counter()
        own = attempt(WAYS_OWN, blood.runs, "its own backend")
        if own:
            note(SCRATCH, WAYS_OWN, own[0] - began, own[1].processor + blood.aside(), own[1].mib)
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

${more}fn midpoint(low: u8, high: u8) -> u8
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

${more}fn midpoint(low: u8, high: u8) -> u8
    requires low <= high
    ensures { r => r.to_u64() == (low.to_u64() + high.to_u64()) / 2 }
{
    $body
}
"""
RIGHT = "low + (high - low) / 2"
WRONG = "low / 2 + high / 2"  # false for 3 and 5, and not for 100 and 200
SAME = ["(high - low) / 2 + low", "high - (high - low) / 2 - (high - low) % 2", "low + (high - low - (high - low) % 2) / 2"]
CONTRACT, ABOVE = "one line of a function with a contract", "a comment line added above a function with a contract"


def contract(turns):
    print("\n== one function with a contract: Blood checks it for the values that come up, and Rattled proves it for all")
    ours, theirs = WORK / "ours/guide", WORK / "theirs/guide"
    (ours / "src").mkdir(parents=True, exist_ok=True)
    theirs.mkdir(parents=True, exist_ok=True)
    (theirs / "package.blood").write_text('Package {\n    name: "guide"\n    entry: "guide.main"\n}\n')
    whole, only = RATTLED / "rattle-run", RATTLED.parent / "newer/rattle-run"
    executable = WORK / "guide-app"

    def put(body, lines=0):
        more = "".join(f"// One more line, {it}.\n" for it in range(lines))
        (theirs / "main.blood").write_text(Template(THEIR_GUIDE).substitute(body=body, more=more))
        (ours / "src/main.rt").write_text(Template(OUR_GUIDE).substitute(body=body, more=more))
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
    def proved():
        ended = run([whole, ours])
        return right(ended, ended)

    def timed(row, column, before, after, function, settles=False):
        if settles:  # so that Blood's store has the text as it was before this edit
            put(*before)
            blood_built()
        time.sleep(REST)
        began = put(*after)
        ended = function()
        note(row, column, time.perf_counter() - began, ended.processor, ended.mib)

    # Either the body changes, or one more line stands above the function.
    edits = [(CONTRACT, (RIGHT,), (body,)) for body in bodies] + [(ABOVE, (RIGHT, it), (RIGHT, it + 1)) for it in range(turns)]
    for row, before, after in edits:
        for column, function, settles in (
            ("Blood, checked", lambda: run([BLOOD, "check"], theirs), True),
            ("Blood, runs", lambda: right(blood_built(), run([executable])), True),
            ("Rattled, that function proved", lambda: run([only, "--only", "midpoint", ours]), False),
            ("Rattled, all proved, runs", proved, False),
        ):
            attempt(f"{column}: {row}", timed, row, column, before, after, function, settles)
    put(WRONG)
    for what, function in (("Blood", lambda: (blood_built(), run([executable], check=False))[1]), ("Rattled", lambda: run([only, "--only", "midpoint", ours], check=False))):
        ended = attempt(f"{what}, a wrong body", function)
        if ended:
            print(f"{what}, `{WRONG}` under the same contract: status {ended.status}\n{shown(ended.said + ended.errors, 900)}")


# ------------------------------------------------------------------------------------------------ what Blood says of itself


def claim(turns):
    """One line of a compiler function in Blood's whole repository. The first place is the one that its own benchmark edits
    (`self-edit-build` in bench/blood-test/run.sh), and the second a small function that others call. Each has series of its
    own, one after the other: a file's check also takes in what changed elsewhere since the last one."""
    folder, executable = WORK / "own", WORK / "blood-new"
    shutil.copytree(CLAIM, folder, symlinks=True)
    texts = [it for it in folder.rglob("*.blood") if it.is_file() and not it.is_symlink()]
    lines = sum(it.read_bytes().count(b"\n") for it in texts)
    print(f"{lines:,} lines in {len(texts):,} files of Blood's own", flush=True)
    print("Only Blood has a real program in this race so far. Rattled's own compiler would be the counterpart, and it isn't in it yet.", flush=True)
    offsets, fresh = [], [10000]
    for name, anchor in (("compiler/drive/cli.blood", "pub fn main() -> u8 {\n"), ("compiler/drive_core/link_policy.blood", "priv fn opt_level_lld_digit(level: OptLevel) -> str {\n")):
        text = (folder / name).read_text()
        at = text.index(anchor) + len(anchor)
        (folder / name).write_text(f"{text[:at]}    let _ = 10000u64\n{text[at:]}")
        offsets.append((name, len(f"{text[:at]}    let _ = ".encode())))

    def edit(place, adds=False):
        name, offset = offsets[place]
        fresh[0] += 1
        if adds:
            line = f"// One more line, {fresh[0]}.\n"
            offsets[place] = (name, offset + len(line))
            return exchange(folder / name, line + (folder / name).read_text())
        file = os.open(folder / name, os.O_WRONLY)
        os.pwrite(file, str(fresh[0]).encode(), offset)
        os.close(file)
        return time.perf_counter()

    blood, resident = (side(SimpleNamespace(folder=folder)) for side in (Blood, Resident))

    def compiler():
        ended = blood.command("build", "--dev", "blood.drive.main", "-o", executable)
        if "blood 0." not in run([executable, "--version"]).said:
            raise Problem("the compiler that it built doesn't say its version")
        return time.perf_counter(), ended

    def places_in_turn(side, column, count, command):
        first = time.perf_counter()
        done, ended = command(offsets[0][0])
        note("the same, for the first time", column, done - first, ended.processor, ended.mib)
        print(f"{column}, for the first time: {done - first:.1f} s", flush=True)
        for place, (name, _) in enumerate(offsets):
            for what, adds in (("one line of a function in", False), ("a comment line added at the top of", True)):
                row = f"{what} {Path(name).name}, in Blood's own repository"
                series(side, row, column, range(count), lambda _: edit(place, adds), lambda: command(name))

    def parts():
        first = blood.command("load", "--stage-only", ".")
        note("the same, for the first time", "Blood, load --stage-only", first.seconds, first.processor, first.mib)
        yield
        places_in_turn(blood, "Blood, that file checked", turns, blood.checks)
        yield
        try:
            places_in_turn(resident, "Blood, its daemon, that file checked", turns, resident.checks)
            held["Blood, its daemon"].append(holding(resident.pid))
            print(f"its daemon, at the end: {resident.status()}", flush=True)
        except Problem as problem:
            reasons["Blood's own repository with its daemon"] = str(problem)
            print(f"!! Blood's own repository with its daemon: {problem}", flush=True)
        finally:
            resident.end()
        yield
        places_in_turn(blood, "Blood, checked", turns, lambda _: blood.checks())
        yield
        places_in_turn(blood, "Blood, its new compiler runs", 3, lambda _: compiler())

    def all_parts():
        for _ in parts():
            print(f"{passed()}", flush=True)
            if time.monotonic() - BEGAN > 1800:
                raise Problem("half an hour is over, so the rest of this part was left out")

    attempt("Blood's own repository", all_parts)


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


def about(blood):
    """What helps to read Blood's numbers: its advice on the program, where its time goes after one edit, and its store."""
    lint = run([BLOOD, "lint"], blood.copy.folder, check=False)
    print(f"blood lint: status {lint.status}\n{shown(lint.said + lint.errors, 2500)}")
    print("its processes that are left:", blood.helpers())
    place = blood.copy.program.places[0]["k"]
    for what, change in (("a number", blood.copy.edit), ("a line added at the top", blood.copy.add)):
        for words in (["check"], ["build", "--dev", "app.main", "-o", blood.executable]):
            change(place)
            profile = run([BLOOD, "--self-profile", *words], blood.copy.folder, check=False)
            print(f"blood --self-profile {words[0]}, {what}:\n{shown(profile.said + profile.errors, 3000)}")
    for it in sorted((Path(ENVIRONMENT["HOME"]) / ".cache/blood").glob("*/*")):
        if it.parent.name != "objs":
            size = sum(file.stat().st_size for file in it.rglob("*") if file.is_file() and not file.is_symlink())
            print(f"  its cache: {it.parent.name}/{it.name} {size / 2**20:.1f} MiB")


def middle(values):
    return f"{statistics.median(values):,.1f} ({min(values):,.1f} to {max(values):,.1f}, {len(values)})"


def found(row, column):
    """Only our watching session knows what the first edit of a file is. The others have one number for both rows."""
    return samples.get((row, column)) or (samples.get((BODY, column)) if row == FIRST else None)


def sentence(what, ours, theirs):
    if found(*ours) and found(*theirs):
        a, b = statistics.median(found(*ours)), statistics.median(found(*theirs))
        winner, factor = ("Rattled", b / a) if a < b else ("Blood", a / b)
        words = f"{winner} was {factor:.1f} times as fast." if factor > 1.1 else "Neither was clearly faster."
        print(f"- {what}: Rattled {a:,.1f} ms, Blood {b:,.1f} ms. {words}")


def table(title, rows, columns):
    """Medians in milliseconds. A dash is a row that a side didn't run."""
    rows = [row for row in rows if any((row, column) in samples for _, column in columns)]
    if rows:
        print(f"| {title} | " + " | ".join(name for name, _ in columns) + " |\n" + "|---" * (len(columns) + 1) + "|")
        for row in rows:
            cells = (found(row, column) for _, column in columns)
            print(f"| {row[0].upper()}{row[1:]} | " + " | ".join(f"{statistics.median(it):,.1f}" if it else "–" for it in cells) + " |")
        print()


def page():
    """For the page. A row that we lose reads like one that we win."""
    ours, alone = "Rattled, watching", "Rattled, new process"
    theirs, both = "Blood, its daemon", "Blood, its daemon and own backend"
    print(f"\n== for the page, at {LINES:,} lines\n\n**Without proofs.** Blood's daemon and Rattled's `--watch` keep a process running from edit to edit. Without its daemon Blood starts "
          "a new process for each command, and finds its store on the disk. A new process of Rattled's starts from nothing each time.\n")
    table("ms until the program has run with the right answer", [BODY, FIRST, ADDED, CONSTANT, SCRATCH, ALONE],
          [("Blood", "Blood, runs"), ("Blood, its own backend¹", WAYS_OWN), ("Blood, daemon²", f"{theirs}, runs"), ("Blood, daemon and own backend", f"{both}, runs"),
           ("Rattled, `--watch`", f"{ours}, runs"), ("Rattled, new process", f"{alone}, runs")])
    table("ms until it's checked. Rattled also writes the executable in that time, and Blood doesn't", [BODY, FIRST, ADDED, CONSTANT, MISTAKE, SCRATCH],
          [("Blood", "Blood, checked"), ("Blood, daemon²", f"{theirs}, checked"), ("Rattled, `--watch`", f"{ours}, checked"), ("Rattled, new process", f"{alone}, checked")])
    print("¹ `BLOOD_DEV_BACKEND=x64` switches it on. Blood's documents don't mention it.\n"
          "² `BLOOD_DAEMON=1` switches it on.\n"
          "The first edit of a file is a case of its own only for our running process, so the other columns repeat their number.\n")
    for what, values in held.items():
        print(f"- {what} holds {max(it[0] for it in values):,.0f} MiB between two commands, and at most {max(it[1] for it in values):,.0f}.")
    needed = max((it[1] for (_, column), values in used.items() if column == "Blood, runs" for it in values), default=0)
    print(f"- Blood's builds without its daemon need up to {needed:,.0f} MiB, and give it back after each.")
    for row in (BODY, ADDED, CONSTANT):
        sentence(f"{row}, until the program has run", (row, f"{ours}, runs"), (row, "Blood, runs"))
        sentence(f"{row}, with Blood's own backend", (row, f"{ours}, runs"), (row, WAYS_OWN))
        sentence(f"{row}, without a running process", (row, f"{alone}, runs"), (row, "Blood, runs"))
        sentence(f"{row}, with Blood's daemon", (row, f"{ours}, runs"), (row, f"{theirs}, runs"))
        sentence(f"{row}, with Blood's daemon and own backend", (row, f"{ours}, runs"), (row, f"{both}, runs"))
        sentence(f"{row}, checked with Blood's daemon", (row, f"{ours}, checked"), (row, f"{theirs}, checked"))
    sentence("one line of a function's body, as the session's first edit of that file", (FIRST, f"{ours}, runs"), (FIRST, "Blood, runs"))
    sentence(MISTAKE, (MISTAKE, f"{ours}, checked"), (MISTAKE, "Blood, checked"))
    sentence(f"{SCRATCH}, until the program has run", (SCRATCH, f"{alone}, runs"), (SCRATCH, "Blood, runs"))
    if any(row in (CONTRACT, ABOVE) for row, _ in samples):
        print("\n**One function with a contract.** Blood checks the contract while the program runs. Rattled proves it for all values before. These are two promises, and not one race.\n")
        table("ms", [CONTRACT, ABOVE], [("Blood, checked", "Blood, checked"), ("Blood, has run", "Blood, runs"), ("Rattled, that function proved", "Rattled, that function proved"), ("Rattled, all proved and run", "Rattled, all proved, runs")])


def raw():
    """All samples so far on one line, so that a stopped job leaves them."""
    print("\nRAW " + json.dumps({"lines": LINES, "samples": [[*key, [round(it, 3) for it in values]] for key, values in samples.items()],
                                "used": [[*key, [[round(it, 1) for it in one] for one in values]] for key, values in used.items()],
                                "held": {what: [[round(it, 1) for it in one] for one in values] for what, values in held.items()}}), flush=True)


def passed():
    return f"[{(time.monotonic() - BEGAN) / 60:.1f} min]"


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
    for it in faults:
        print(f"\n!! A FAULT, so this isn't a result: {it}")
    raw()


def main():
    for it in (WORK, SAID):
        shutil.rmtree(it, ignore_errors=True)
        it.mkdir(parents=True)
    Blood.forget_all()  # of the size before, since Blood tidies up once its cache is over 10 GiB
    if CLAIM:
        claim(ROUNDS * EDITS)
        report()
        sys.exit(1 if faults else 0)
    with multiprocessing.get_context("fork").Pool(1) as pool:
        copies = pool.apply(written, (LINES,))
    program = copies[0].program
    for copy in copies:
        print(f"{copy.folder.name}: {copy.lines:,} lines without blanks and comments, {program.sizes['files']} files, {len(program.packages())} packages of up to about {PER_PACKAGE:,} lines and a main one, "
              f"{program.sizes['functions']:,} functions, {len(program.readers)} read the constant, SHA-256 {copy.hash}")
        first = copy.name("p0", "m0000").read_text().splitlines()
        print("\n".join(f"  | {it}" for it in [*first[:64], "..."]))
    print(f"both have to print {copies[0].number}, and each may use {memory_limit()}")
    blood, rattled = Blood(copies[0]), Rattled(copies[1])
    print(shown(run([BLOOD, "--version"]).said), "|", shown(run([RATTLED / "build/rattle", "--version"]).said))
    nothing = [run(["/bin/true"]).seconds * 1000 for _ in range(200)]
    print(f"starting a program that does nothing: {statistics.median(nothing):.2f} ms, which is in each time of a new process", flush=True)

    ours = attempt("Rattled, its first build", lambda: (rattled.build(), has_to_print(rattled.executable, rattled.copy.number)))
    ready = attempt("Blood, the first check", blood.check)
    if ready:
        print(f"Blood's first check of this program: {ready.seconds:.2f} s, {ready.mib:,.0f} MiB, {shown(ready.said + ready.errors, 400)!r}")
        ready = attempt("Blood, its first build", blood.runs)
    elif LINES <= 2000:
        why(blood)
    print(f"{passed()} the first builds: Rattled {'works' if ours else 'fails'}, Blood {'works' if ready else 'fails'}", flush=True)
    if ready and ours:
        about(blood)
        began = time.monotonic()
        for turn in range(REBUILDS):
            if turn == 0 or time.monotonic() - began < 10 * SERIES:
                attempt(SCRATCH, from_nothing, blood, rattled, turn)
    blocks = []
    if ready:
        blocks += [("Blood", blood_block, blood), ("Blood with its daemon", resident_block, blood)]
    if ours:
        blocks += [("Rattled, watching", lambda it, turns: session_block(it, "--watch", turns), rattled),
                   ("Rattled, told by a line", lambda it, turns: session_block(it, "--incremental", turns), rattled),
                   ("Rattled, new process", process_block, rattled)]
    both = ready and ours
    for turn in range(ROUNDS if both else 1):
        for number in range(len(blocks)):
            name, block, side = blocks[(turn + number) % len(blocks)]
            print(f"{passed()} round {turn + 1}: {name}", flush=True)
            if both:
                attempt(f"{name}, round {turn + 1}", block, side, EDITS)
            else:
                attempt(f"{name}, alone", block, side, PLACES, *([True] if side is blood else []))
        raw()
    if ONCE:
        attempt("the contract", contract, ROUNDS * EDITS)
        attempt("the checks", checks, blood, rattled)
    page()
    if ready and (BODY, f"{RESIDENT['build']}, checked") not in samples:
        faults.append("Blood's daemon has no sample")
    report()
    print(f"{passed()} {LINES:,} lines are done")
    sys.exit(3 if not both else 1 if faults else 0)


if __name__ == "__main__":
    main()
