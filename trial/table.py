#!/usr/bin/env python3
"""TRIAL. How long the theorem step takes after each kind of edit, today and with a process that keeps the proofs.

    table.py BASE OUT SIZE FORM    BASE has a folder for each commit, with its rattle/ in it
"""

import collections
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

BASE, OUT = (Path(it).resolve() for it in sys.argv[1:3])
SIZE = sys.argv[3]
# "plain" is the same program without the dialect, as tools/ci/speed.py writes it: a confined crate.
FORM = sys.argv[4]
SPEED = Path(__file__).resolve().parent.parent / "tools/ci/speed"
WORK = Path("/tmp/table")
ROUNDS = 25
RATE = 4999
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

    pub fn word() -> &'static str {
        "spring"
    }
}
"""
CALL = """    let count = std::env::args().count();
    if count < 100 && added::high(count) == 77 && added::word().len() == 9 {
        return;
    }
"""
LINE = "#![dialect(Rust)]\n"
# Each edit goes back and forth.
EDITS = {
    "nothing changed": ("", ""),
    "one body": ("        x + 1\n", "        x + 2\n"),
    "one line at the top": (LINE, LINE + "// One more line.\n"),
    "one string": ('"spring"', '"winter"'),
}

# The function that is proved by hand, and that proof.
STATED = """
mod shown {
    pub fn same(x: usize) -> usize
        ensures { result ≡ x }
    {
        x
    }
}
"""
PROOF = """from RattleGenerated.Prelude use ThisTarget
mod proofs ⦃this_target : ThisTarget⦄ where

use Rattle.NAME.crate.needs as needs
from std.Path use refl

pub shown-same {𝓁} : needs.shown-same-needs {𝓁}
shown-same = record { returns = λ _. refl }
"""
# Each is in the main file or in the proofs, and is mended again.
MISTAKES = {
    "a mistake in a body": ("src/main.rt", "        x + 1\n", "        x\n"),
    "a mistake in a contract": ("src/main.rt", "ensures { x < result }\n    {\n        // first", "ensures { x + 1 < result }\n    {\n        // first"),
    "a mistake in a proof by hand": ("proofs/Lib.antt", "λ _. refl", "λ known. known"),
}


def said(*words, **more):
    fails = more.pop("fails", False)
    done = subprocess.run([str(it) for it in words], capture_output=True, text=True, errors="replace", check=False, **more)
    if fails and done.returncode == 1:
        return done.stderr
    if done.returncode or fails:
        sys.exit(f"{' '.join(map(str, words))[:400]}\nstatus {done.returncode}\n{done.stdout[-3000:]}\n{done.stderr[-5000:]}")
    return done.stdout


def fresh(name):
    folder = WORK / name
    subprocess.run(["sudo", "rm", "-rf", str(folder)], check=True)
    folder.mkdir(parents=True)
    return folder


def program():
    if FORM == "moved-plain":
        # Confined, so no panic says where it is, and both compilers make the same proofs.
        text = "// A program with no places.\n"
        for module in range(25):
            text += f"mod part_{module} {{\n" + "".join(f"""    pub fn step_{number}(x: usize, y: usize) -> usize
        ensures {{ result ≤ x }}
    {{
        let half = x / 2;
        let less = if half < y {{ half }} else {{ half / 3 }};
        let last = if less < {number + 10} {{ less }} else {{ less - {number + 10} }};
        if last > y {{
            last / 2
        }} else {{
            last
        }}
    }}
""" for number in range(40)) + "}\n"
        return text + "fn main() {\n    added::high(1);\n}\n" + ADDED
    names = sorted(it.stem for it in SPEED.glob("*.rs"))
    if SIZE == "empty":
        return "#![dialect(Rust)]\nfn main() {}\n"
    if SIZE == "small":
        text = (SPEED / "bodies.rs").read_text()
        head, body = text.split("pub fn main() {\n")
        text = head + "pub fn main() {\n" + CALL + body
    else:
        copies = 1 if SIZE == "medium" else 10
        modules = [f"{name}_{copy}" for copy in range(copies) for name in names]
        text = "".join(f"mod {it} {{\n{(SPEED / it.rpartition('_')[0]).with_suffix('.rs').read_text()}}}\n" for it in modules)
        calls = "".join(f"    if chosen == {number} {{\n        {it}::main();\n    }}\n" for number, it in enumerate(modules, 1))
        text += "fn main() {\n    let chosen = std::env::args().count();\n" + CALL + calls + "}\n"
    # The attribute of a crate comes behind its `//!` lines.
    head = re.match(r"((?://.*\n|\n)*)", text)[1] if SIZE == "small" else ""
    if FORM in ("plain", "moved-plain"):
        text = re.sub(r"^( *).*// plain: (.*)$", r"\1\2", text, flags=re.MULTILINE)
        text = text.replace("fn main() {\n    let chosen", "#[unconfined]\nfn main() {\n    let chosen")
        return text + ADDED
    return head + "#![dialect(Rust)]\n" + text[len(head):] + ADDED


def placed(words, folder, threads):
    old = str(Path(words[words.index("--output") + 1]).parent) + "/"
    words = [f"{folder}/{it[len(old):]}" if it.startswith(old) else it for it in words]
    words[words.index("--threads") + 1] = str(threads)
    return words


def measured(real, words, fails=False):
    numbers = WORK / "numbers"
    said("/usr/bin/time", "--quiet", "-f", "%e %U %S %M", "-o", numbers, real, *words, fails=fails)
    seconds, user, system, kib = map(float, numbers.read_text().split())
    return seconds, user + system, kib / 1024


def apart(real, words, source, text):
    """Takes a check of a process that goes on apart, by the marks of the thread that leads it."""
    log = WORK / "phases"
    with log.open("w") as said_to:
        process = subprocess.Popen(
            [str(real), words[0], "--incremental", *words[1:]],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=said_to, text=True, bufsize=1,
            env={**os.environ, "TRIAL_PHASES": "1"},
        )
        place = 0

        def answer():
            nonlocal place
            while (line := process.stdout.readline().rstrip("\n")) not in ("ok", "failed", ""):
                pass
            if line != "ok":
                sys.exit(f"the marked session said `{line}`: {log.read_text()[-3000:]}")
            whole = log.read_text()
            new, place = whole[place:], len(whole)
            return [it.split("\t") for it in new.splitlines() if it.startswith("phase\t")]

        answer()
        rounds = {"small": 20, "medium": 10, "large": 6}[SIZE]
        for row, (old, new) in EDITS.items():
            changed = text.replace(old, new, 1) if old else text
            sums, modules, totals = collections.Counter(), collections.Counter(), []
            order, sides = [], collections.Counter()
            for turn in range(rounds):
                source.write_text(changed if turn % 2 == 0 else text)
                since = time.monotonic()
                process.stdin.write("\n")
                process.stdin.flush()
                marks = answer()
                totals.append(time.monotonic() - since)
                inside = float(marks[-1][1]) - float(marks[0][1])
                sums["outside the marks"] += totals[-1] - inside
                # The border is where the facade calls antt, and where antt gives back its reports.
                times_of = {what: float(at) for _, at, what in marks}
                called, back = times_of["facade: project made ready"], times_of["antt: end of the check, after its last module"]
                sides["Rattle, up to the call of antt"] += called - float(marks[0][1])
                sides["antt"] += back - called
                sides["Rattle, after antt has answered"] += float(marks[-1][1]) - back
                sides["outside the marks"] += totals[-1] - inside
                for (_, before, _), (_, at, what) in zip(marks, marks[1:]):
                    took = float(at) - float(before)
                    if what.startswith("module "):
                        _, module, origin = what.split(" ", 2)
                        library = re.sub(r"\d+", "#", module.partition(".")[0])
                        modules[f"{library} {origin}"] += 1
                        what = f"antt, {library} {origin}"
                    if what not in order:
                        order.append(what)
                    sums[what] += took
            print(f"APART {SIZE}, {row}: whole {1000 * statistics.mean(totals):.1f} ms, the mean of {rounds} "
                  f"({1000 * min(totals):.1f} to {1000 * max(totals):.1f})", flush=True)
            for side, took in sides.items():
                print(f"SIDES {SIZE}, {row}: {1000 * took / rounds:9.2f} ms  {side}", flush=True)
            for what in [*order, "outside the marks"]:
                count = modules.get(what.removeprefix("antt, "))
                many = f", {count / rounds:.0f} modules" if count else ""
                print(f"APART {SIZE}, {row}: {1000 * sums[what] / rounds:9.2f} ms  {what}{many}", flush=True)
        process.stdin.close()
        process.wait()
    shutil.copy(log, OUT / f"{SIZE}.phases")


def contract(real, words, source, text):
    """What an edit of a contract costs in a process that goes on, and in a new one over the same kind of folder."""
    old = "fn low(x: usize) -> usize\n        requires { x < 100 }"
    changed = text.replace(old, old.replace("100", "101"), 1)
    if changed == text:
        sys.exit("no edit: a contract")
    for mode in ("a session", "a new process"):
        source.write_text(text)
        own = placed(words, fresh(f"contract-{mode.replace(' ', '-')}"), 4)
        log = WORK / "phases"
        env = {**os.environ, "TRIAL_PHASES": "1"}
        begin = lambda: subprocess.Popen(
            [str(real), own[0], *(["--incremental"] if mode == "a session" else []), *own[1:]],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log.open("a"), text=True, bufsize=1, env=env)
        log.write_text("")
        process, place = begin(), 0
        for turn, (row, now) in enumerate([("first", text), ("nothing", text), ("nothing", text), ("a contract", changed),
                                           ("back", text), ("nothing", text), ("a contract", changed), ("nothing", changed)]):
            source.write_text(now)
            since, told = time.monotonic(), {}
            if mode == "a session":
                if turn:
                    process.stdin.write("\n")
                    process.stdin.flush()
                while (line := process.stdout.readline().rstrip("\n")) not in ("ok", "failed", ""):
                    title, _, names = line.partition(":")
                    told[title] = len(names.split())
                if line != "ok":
                    sys.exit(f"the marked session said `{line}`: {log.read_text()[-3000:]}")
            else:
                if turn:
                    process = begin()
                if process.wait():
                    sys.exit(f"{log.read_text()[-3000:]}")
            took = time.monotonic() - since
            whole = log.read_text()
            new, place = whole[place:], len(whole)
            marks = [it.split("\t") for it in new.splitlines() if it.startswith("phase\t")]
            print(f"CONTRACT {SIZE}, {mode}, {turn} {row}: {took:.2f} s, {told}", flush=True)
            sums, counts, order = collections.Counter(), collections.Counter(), []
            for (_, before, _), (_, at, what) in zip(marks, marks[1:]):
                if what.startswith("module "):
                    _, module, origin = what.split(" ", 2)
                    what = f"antt, {re.sub(r'[0-9]+', '#', module.partition('.')[0])} {origin}"
                    counts[what] += 1
                if what not in order:
                    order.append(what)
                sums[what] += float(at) - float(before)
            for what in order:
                if sums[what] >= 10:
                    print(f"CONTRACT {SIZE}, {mode}, {turn} {row}: {sums[what]:9.1f} ms  {what} {counts[what] or ''}", flush=True)
        shutil.copy(log, OUT / f"{SIZE}-{mode.replace(' ', '-')}.phases")
        process.stdin.close()
        process.wait()


def moved(real, steps, source, text):
    """Seconds of a new process after an edit, over the files that it kept: with each place in its proof, and with open ones."""
    here = "        x + 1\n"
    rows = {**EDITS, "one line in the last function": (here, "        // One more line.\n" + here)}
    if FORM == "moved-plain":
        first = text[:text.index("\n") + 1]
        rows["one line at the top"] = (first, "// One more line.\n" + first)
    names = {"today's form": "0-today", "open places": "1-then"}
    for threads in (4,) if FORM == "moved-plain" else (4, 1):
        source.write_text(text)
        own = {way: placed(steps[name], fresh(f"moved-{threads}-{name}"), threads) for way, name in names.items()}
        times = collections.defaultdict(list)

        def step(row):
            # Each goes first in every other turn.
            order = list(own) if len(times[row, "open places"]) % 2 else list(own)[::-1]
            for way in order:
                times[row, way].append(measured(real[names[way]], own[way]))

        for _ in range({"small": 11, "medium": 7, "large": 5}[SIZE] if threads == 4 else 3):
            for way in own:
                own[way] = placed(own[way], fresh(f"moved-{threads}-{names[way]}"), threads)
            step("from nothing")
        # AnTT's records of single declarations come with the second proof in a folder.
        for _ in range(3):
            step("the first ones after that")
        for row, (before, after) in rows.items():
            changed = text.replace(before, after, 1) if before else text
            if before and changed == text:
                sys.exit(f"no edit: {row}")
            for turn in range({"small": 20, "medium": 12, "large": 10}[SIZE] if threads == 4 else 4):
                source.write_text(changed if turn % 2 == 0 else text)
                step(row)
            source.write_text(text)
        for row in ("from nothing", *rows):
            seconds = {way: [it[0] for it in times[row, way]] for way in own}
            work = {way: statistics.median(it[1] for it in times[row, way]) for way in own}
            pairs = [100 * (new / old - 1) for old, new in zip(*seconds.values())]
            print(f"MOVED {SIZE}, {threads} threads, {row}: " + "; ".join(
                f"{way} {statistics.median(it):.2f} s ({min(it):.2f} to {max(it):.2f}, {len(it)}), {work[way]:.2f} s of processor" for way, it in seconds.items())
                + f"; in pairs {statistics.median(pairs):+.1f} % ({min(pairs):+.1f} to {max(pairs):+.1f})", flush=True)


def ways(real, steps, source, text):
    """Seconds after each edit: sessions of two compilers, and a new process of the second one, in turns on one machine."""
    old = "fn low(x: usize) -> usize\n        requires { x < 100 }"
    rows = {**EDITS, "a contract": (old, old.replace("100", "101"))}
    for threads in (4, 1):
        source.write_text(text)
        own = {way: placed(steps[name], fresh(f"way-{threads}-{number}"), threads)
               for number, (way, name) in enumerate({"session before": "1-then", "session now": "3-threads", "new process": "3-threads"}.items())}
        compiler = {"session before": real["1-then"], "session now": real["3-threads"], "new process": real["3-threads"]}
        times, sessions = collections.defaultdict(list), {}

        def step(way):
            since = time.monotonic()
            if way == "new process":
                measured(compiler[way], own[way])
                return time.monotonic() - since
            if way in sessions:
                sessions[way].stdin.write("\n")
                sessions[way].stdin.flush()
            else:
                sessions[way] = subprocess.Popen([str(compiler[way]), own[way][0], "--incremental", *own[way][1:]],
                                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
            while (line := sessions[way].stdout.readline().rstrip("\n")) not in ("ok", "failed", ""):
                pass
            if line != "ok":
                sys.exit(f"{way} said `{line}`")
            return time.monotonic() - since

        for way in own:
            times["first check", way].append(step(way))
        for way in own:
            step(way), step(way)
        for turn in range({"small": 5, "medium": 3, "large": 1 if threads == 1 else 2}[SIZE]):
            for row, (before, after) in rows.items():
                changed = text.replace(before, after, 1) if before else text
                if before and changed == text:
                    sys.exit(f"no edit: {row}")
                for now in (changed, text):
                    source.write_text(now)
                    for way in own:
                        times[row, way].append(step(way))
        memory = {way: int(re.search(r"VmHWM:\s+(\d+)", Path(f"/proc/{it.pid}/status").read_text())[1]) // 1024 for way, it in sessions.items()}
        for row in ("first check", *rows):
            print(f"WAYS {SIZE}, {threads} threads, {row}: " + "; ".join(
                f"{way} {statistics.median(times[row, way]):.2f} s ({min(times[row, way]):.2f} to {max(times[row, way]):.2f}, {len(times[row, way])})"
                for way in own), flush=True)
        print(f"WAYS {SIZE}, {threads} threads, most memory in MiB: {memory}", flush=True)
        # The sessions' theorem is the one that a new process makes.
        made = {way: Path(it[it.index("--output") + 1]).read_bytes() for way, it in own.items()}
        print(f"WAYS {SIZE}, {threads} threads, the same theorem now: {made['session now'] == made['new process']}", flush=True)
        for it in sessions.values():
            it.stdin.close()
            it.wait()


def slow(real, words, source, text):
    """Where a session's later checks spend more time than its first one, for the same proofs."""
    old = "fn low(x: usize) -> usize\n        requires { x < 100 }"
    changed = text.replace(old, old.replace("100", "101"), 1)
    shown = {}
    for threads in (4, 1):
        source.write_text(text)
        own = placed(words, fresh(f"slow-{threads}"), threads)
        log = WORK / "phases"
        process = subprocess.Popen([str(real), own[0], "--incremental", *own[1:]], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=log.open("w"), text=True, bufsize=1, env={**os.environ, "TRIAL_PHASES": "1"})

        def counted():
            stat = Path(f"/proc/{process.pid}/stat").read_text().rpartition(")")[2].split()
            status = Path(f"/proc/{process.pid}/status").read_text()
            # Minor faults, then user and system time in hundredths of a second.
            return [int(stat[it]) for it in (7, 11, 12)] + [int(re.search(r"VmRSS:\s+(\d+)", status)[1]) // 1024]

        place, before = 0, [0, 0, 0, 0]
        for turn, (row, now) in enumerate([("first", text), ("a contract", changed), ("nothing", changed), ("back", text), ("a contract", changed)]):
            data = WORK / "perf.data"
            source.write_text(now)
            perf = subprocess.Popen(["perf", "record", "-q", "-F", "997", "-o", str(data), "-p", str(process.pid)])
            time.sleep(0.3) if turn else None
            since = time.monotonic()
            if turn:
                process.stdin.write("\n")
                process.stdin.flush()
            while (line := process.stdout.readline().rstrip("\n")) not in ("ok", "failed", ""):
                pass
            took = time.monotonic() - since
            perf.send_signal(2)
            perf.wait()
            if line != "ok":
                sys.exit(f"the session said `{line}`: {log.read_text()[-3000:]}")
            after = counted()
            faults, user, system = (b - a for a, b in zip(before[:3], after))
            before = after
            whole = log.read_text()
            new, place = whole[place:], len(whole)
            marks = [it.split("\t") for it in new.splitlines() if it.startswith("phase\t")]
            made = sum(float(b[1]) - float(a[1]) for a, b in zip(marks, marks[1:]) if b[2] == "proofs: generate")
            print(f"SLOW {SIZE}, {threads} threads, {turn} {row}: {took:.2f} s, of it {made:.2f} generate; {faults} faults, user {user / 100:.2f}, "
                  f"system {system / 100:.2f}, {after[3]} MiB", flush=True)
            listed = said("perf", "report", "-i", data, "--no-children", "--sort", "symbol", "--stdio", "-n", "-q")
            for it in re.finditer(r"^\s*[\d.]+%\s+(\d+)\s+\[(.)\]\s+(.*?)\s*$", listed, re.MULTILINE):
                shown.setdefault((threads, it[2] + " " + it[3]), {})[turn] = int(it[1])
        process.stdin.close()
        process.wait()
    for threads in (4, 1):
        rows = [(name, by) for (count, name), by in shown.items() if count == threads]
        for title, order in (("by the second", lambda it: -it[1].get(1, 0)), ("by the difference", lambda it: it[1].get(0, 0) - it[1].get(1, 0))):
            print(f"SLOW {SIZE}, {threads} threads, samples at 997 Hz {title}: first, a contract, nothing, back, a contract")
            for name, by in sorted(rows, key=order)[:45]:
                print("SLOW  " + "".join(f"{by.get(turn, 0):8}" for turn in range(5)) + f"  {name[:150]}", flush=True)


def step_of(name, program, folder):
    """The words of the theorem step that `rattle-run` gives for this program."""
    said(WORK / name / "rattle-run", "--output", folder / "made", program, env={**os.environ, "ARGUMENTS": str(folder)})
    return (folder / "theorem").read_text().split("\0")[:-1]


def mistakes(variants, real, text):
    """How long it takes until the errors are there, and then until the mended program is proved."""
    today, then = variants
    program = fresh("mistaken") / f"{SIZE}_wrong"
    whole = {"src/main.rt": text.replace("    let count = std::env::args().count();\n", "    let count = std::env::args().count();\n"
                                         "    if count > 1000 && shown::same(count) == 0 {\n        return;\n    }\n", 1) + STATED,
             "proofs/Lib.antt": PROOF.replace("NAME", program.name)}
    for file, it in whole.items():
        (program / file).parent.mkdir(parents=True, exist_ok=True)
        (program / file).write_text(it)
    words = {name: placed(step_of(name, program, fresh(f"wrong-arguments-{name}")), fresh(f"wrong-{name}"), 4) for name in variants}
    for _ in range(3):
        measured(real[today], words[today])
    log = WORK / "mistakes"
    with log.open("w") as errors:
        process = subprocess.Popen([str(real[then]), words[then][0], "--incremental", *words[then][1:]],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors, text=True, bufsize=1)

        def answer(wanted):
            told = {}
            while (line := process.stdout.readline().rstrip("\n")) not in ("ok", "failed", ""):
                title, _, names = line.partition(":")
                told[title] = names.split()
            if line != wanted:
                sys.exit(f"the session said `{line}`, not `{wanted}`: {log.read_text()[-3000:]}")
            return tuple(len(told.get(it, [])) for it in ("made", "moved", "fixed", "again"))

        answer("ok")
        for row, (file, old, new) in MISTAKES.items():
            wrong = whole[file].replace(old, new, 1)
            if wrong == whole[file]:
                sys.exit(f"no edit: {row}")
            times, made = collections.defaultdict(list), collections.defaultdict(list)
            for turn in range({"small": 10, "medium": 5, "large": 3}[SIZE]):
                for what, now, outcome in (("until the error", wrong, "failed"), ("mended", whole[file], "ok")):
                    (program / file).write_text(now)
                    times[what, today].append(measured(real[today], words[today], fails=outcome == "failed")[0])
                    since = time.monotonic()
                    process.stdin.write("\n")
                    process.stdin.flush()
                    made[what].append(answer(outcome))
                    times[what, then].append(time.monotonic() - since)
                    if turn == 0 and outcome == "failed":
                        clean = placed(words[then], fresh("clean"), 4)
                        alone = said(real[then], *clean, fails=True)
                        print(f"{SIZE}, {row}, the error of a new process:\n{alone[:600]}")
                        print(f"{SIZE}, {row}: the session says the same: {log.read_text().endswith(alone)}", flush=True)
            for what in ("until the error", "mended"):
                parts = []
                for name in variants:
                    own = sorted(times[what, name])
                    parts.append(f"{name} {statistics.median(own):.2f} s ({own[0]:.2f} to {own[-1]:.2f}, {len(own)} samples)")
                counts = collections.Counter(made[what]).most_common()
                print(f"TABLE {SIZE}, {row}, {what}: {'; '.join(parts)}; (made, moved, fixed, again) {counts}", flush=True)
        process.stdin.close()
        process.wait()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    source = fresh("programs") / f"{SIZE}.rt"
    source.write_text(program())
    # A build without proofs takes no contract.
    unproved = source.with_name(f"{SIZE}_unproved.rt")
    whole = program() if FORM == "moved-plain" else ADDED
    without = re.sub(r"^ +(requires|ensures) .*\n", "", whole, flags=re.MULTILINE)
    unproved.write_text(program().replace(whole, without))
    variants, steps = sorted(it.name for it in BASE.iterdir()), {}
    for name in variants:
        rattle, copy = BASE / name / "rattle", WORK / name
        (copy / "build").mkdir(parents=True)
        shutil.copy(rattle / "rattle-run", copy / "rattle-run")
        (copy / "build/release").symlink_to(rattle / "build/release")
        wrapper = copy / "build/rattle"
        wrapper.write_text(f"""#!/bin/bash
printf '%s\\0' "$@" > "$ARGUMENTS/$1"
exec {rattle}/build/rattle "$@"
""")
        wrapper.chmod(0o755)
        folder = fresh(f"arguments-{name}")
        said(copy / "rattle-run", "--output", folder / "made", source, env={**os.environ, "ARGUMENTS": str(folder)})
        said(copy / "rattle-run", "--unproved", "--output", folder / "made", unproved, env={**os.environ, "ARGUMENTS": str(folder)})
        steps[name] = {it: (folder / it).read_text().split("\0")[:-1] for it in ("theorem", "build")}
    if FORM in ("moved", "moved-plain"):
        moved({name: BASE / name / "rattle/build/rattle" for name in variants}, {name: it["theorem"] for name, it in steps.items()}, source, source.read_text())
        return
    if FORM == "ways":
        ways({name: BASE / name / "rattle/build/rattle" for name in variants}, {name: it["theorem"] for name, it in steps.items()}, source, source.read_text())
        return
    today, then, marked = variants
    if FORM == "slow":
        slow(BASE / marked / "rattle/build/rattle", steps[marked]["theorem"], source, source.read_text())
        return
    if FORM == "contract":
        contract(BASE / marked / "rattle/build/rattle", steps[marked]["theorem"], source, source.read_text())
        return
    variants = [today, then]
    words = {name: placed(steps[name]["theorem"], fresh(f"folder-{name}"), 4) for name in variants}
    real = {name: BASE / name / "rattle/build/rattle" for name in variants}
    times = collections.defaultdict(list)
    for _ in range({"small": 9, "medium": 5, "large": 3}[SIZE]):
        for name in variants:
            clean = placed(steps[name]["theorem"], fresh("clean"), 4)
            times["from nothing", name].append(measured(real[name], clean)[0])
    # The control: no commit between the two touches this command.
    for _ in range(15):
        for name in variants:
            plain = steps[name]["build"][:]
            plain[plain.index("--output") + 1] = str(fresh("plain") / "made")
            times["control, a build without proofs", name].append(measured(real[name], plain)[0])
    # Today, AnTT's records of single declarations come with the second proof in a folder.
    for _ in range(3):
        measured(real[today], words[today])
    spoken = [words[then][0], "--incremental", *words[then][1:]]

    def started():
        return subprocess.Popen([str(real[then]), *spoken], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)

    def answer():
        told = {}
        while (line := process.stdout.readline().rstrip("\n")) not in ("ok", "failed", ""):
            title, _, names = line.partition(":")
            told[title] = names.split()
        if line != "ok":
            sys.exit(f"the session said `{line}`")
        return told

    # The first check of a new process, with nothing in its folder.
    for turn in range(3):
        if turn:
            process.stdin.close()
            process.wait()
        fresh(f"folder-{then}")
        since = time.monotonic()
        process = started()
        answer()
        times["first check", then].append(time.monotonic() - since)
    times["first check", today] = times["from nothing", today]
    text, wrong = source.read_text(), []
    for row, (old, new) in EDITS.items():
        changed = text.replace(old, new, 1) if old else text
        if old and changed == text:
            sys.exit(f"no edit: {row}")
        made = []
        for turn in range({"small": 20, "medium": 10, "large": 6}[SIZE]):
            source.write_text(changed if turn % 2 == 0 else text)
            times[row, today].append(measured(real[today], words[today])[0])
            since = time.monotonic()
            process.stdin.write("\n")
            process.stdin.flush()
            told = answer()
            times[row, then].append(time.monotonic() - since)
            made.append(tuple(len(told.get(it, [])) for it in ("made", "moved", "fixed", "again")))
            if turn == 0:
                clean = placed(steps[then]["theorem"], fresh("clean"), 4)
                measured(real[then], clean)
                own, other = (Path(it[it.index("--output") + 1]).read_bytes() for it in (words[then], clean))
                if own != other:
                    wrong.append(row)
        print(f"{SIZE}, {row}: (made, moved, fixed, again) {collections.Counter(made).most_common()}", flush=True)
    process.stdin.close()
    process.wait()
    source.write_text(text)
    for row in ("control, a build without proofs", "from nothing", "first check", *EDITS):
        parts = []
        for name in variants:
            own = sorted(times[row, name])
            parts.append(f"{name} {statistics.median(own):.2f} s ({own[0]:.2f} to {own[-1]:.2f}, {len(own)} samples)")
        print(f"TABLE {SIZE}, {row}: {'; '.join(parts)}", flush=True)
    (OUT / f"{SIZE}.json").write_text(json.dumps({" / ".join(key): it for key, it in times.items()}))
    failed = []
    for part in (
        lambda: mistakes(variants, real, text),
        lambda: apart(BASE / marked / "rattle/build/rattle", placed(steps[marked]["theorem"], fresh("folder-marked"), 4), source, text),
    ):
        try:
            part()
        except (SystemExit, Exception) as error:  # The other part's numbers count all the same.
            print(f"FAILED {SIZE}: {error!r}", flush=True)
            failed.append(error)
    if failed:
        sys.exit("a part failed")
    if wrong:
        sys.exit(f"{SIZE}: other theorems than a new process's after {wrong}")


if __name__ == "__main__":
    main()
