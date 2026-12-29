#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""TRIAL. The real `rattle theorem --incremental` against fresh steps, where an edit is more than another body, where the library
changes, and where the session is killed.

    wide.py OLD NEW     as for loop.py
"""

import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

SOURCE = (Path(__file__).resolve().parent / "loop.py").read_text()
scope = {"__name__": "loop", "__file__": __file__}
exec(compile(SOURCE.replace("\n\nmain()\n", "\n"), "loop.py", "exec"), scope)
WORK, NEW, BODY = (scope[it] for it in ("WORK", "NEW", "BODY"))
Session, fresh, compare, new_folder = (scope[it] for it in ("Session", "fresh", "compare", "new_folder"))
inner = scope["scope"]
SAME = scope["SAME"]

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
CONTRACT = "        ensures { x < result }\n    {\n        // first\n"
NEEDS = "    fn low(x: usize) -> usize\n        requires { x < 100 }\n"


def good(what, is_good):
    print(f"   {'as it should be' if is_good else 'WRONG'}: {what}", flush=True)
    SAME[0] &= is_good


def fifty(text):
    """Edits of the small program, each of the text as it was: some hold, some don't."""
    assert text.count(BODY) == text.count(CONTRACT) == text.count(NEEDS) == 1
    body = lambda it: text.replace(BODY, f"        {it}\n")
    ensures = lambda it: text.replace(CONTRACT, CONTRACT.replace("x < result", it))
    requires = lambda it: text.replace(NEEDS, NEEDS.replace("x < 100", it))
    more = lambda it: text + f"\nmod more {{\n{it}\n}}\n"
    bodies = ["x + 2", "x + 77", "1 + x", "x", "x - 1", "x * 2", "2 * x + 1", "(x + 1) + 0", "{ let y = x; y + 1 }", "if x == 5 { 6 } else { x + 1 }",
              "if x == 5 { 5 } else { x + 1 }", "100", "99", "x | 128", "low(x)", "high(x)", "x +", "true", "y + 1", "x as u8 as usize + 1", "x + 1 // other"]
    contracts = ["result ≡ x + 1", "result ≡ x + 2", "x ≤ result", "result ≤ 100", "result < 100", "x < result; result ≤ 100", "⊤", "⊥", "x < y", "x <"]
    needs = ["x < 101", "x < 99", "⊤", "⊥", "x < 100; x < 50", "x ≡ 3"]
    added = ["pub fn a() -> usize { 1 }", "pub fn a() -> usize { b() }", "pub struct S { pub a: usize }\n    pub fn s(it: &S) -> usize { it.a }",
             "pub fn a(it: &[u8]) -> u8 { it[0] }", "pub fn a(it: Option<u8>) -> u8 { it.unwrap_or(3) }", "pub fn a(it: &str) -> usize { it.len() }",
             "pub fn a(it: Vec<u8>) -> usize\n        ensures { result ≡ 0 }\n    { it.len() }", "pub enum E { A, B(u8) }", "pub trait T { fn f(&self) -> u8; }",
             "pub fn a<T: Clone>(it: &T) -> T { it.clone() }"]
    lines = [text + "\n// One more line at the end.\n", text.replace("#![dialect(Rust)]\n", "#![dialect(Rust)]\n// One more line.\n"), text.replace("// first", "// other")]
    all_ = [*map(body, bodies), *map(ensures, contracts), *map(requires, needs), *map(more, added), *lines]
    assert len(all_) == 50 and len(set(all_)) == 50, (len(all_), len(set(all_)))
    return all_


def series(what, source, words, texts):
    print(f"== {what}", flush=True)
    source.write_text(texts[0])
    session = Session(words, 4)
    compare("0", session.first[1], fresh(words, 4)[1])
    passed, ours, theirs = [session.first[1][0]], [], []
    for nth, text in enumerate(texts[1:], 1):
        source.write_text(text)
        taken, result, _ = session.ask()
        seconds, answer = fresh(words, 4)
        compare(f"{nth}", result, answer)
        passed.append(result[0])
        ours.append(taken)
        theirs.append(seconds)
    print(f"   {len(texts)} texts, of which {sum(passed)} pass; each s, session and fresh: " + ", ".join(f"{a:.2f}/{b:.2f}" for a, b in zip(ours, theirs)), flush=True)
    session.end()
    return passed


def ends(session, why):
    """Whether the session gives no answer to the next line, for this reason."""
    session.process.stdin.write("\n")
    session.process.stdin.flush()
    word = session.process.stdout.readline().strip()
    session.process.wait(60)
    said = session.said.read_text(errors="replace")
    return not word and session.process.returncode != 0 and why in said, f"{word!r}, status {session.process.returncode}: {said.strip().splitlines()[-1][:400]}"


def without_key(session):
    session.process.stdin.write("\n")
    session.process.stdin.flush()
    word = session.process.stdout.readline().strip()
    session.end()
    return word


def option(words, name):
    return [words[at + 1] for at, it in enumerate(words) if it == name]


def lower_crate(words):
    """A lower crate's contracts say less than before."""
    print("== a lower crate's contract gets weaker", flush=True)
    folder = new_folder("crates")
    below, above = folder / "below.rt", folder / "above.rt"
    text = "#![dialect(Rust)]\npub fn limit() -> usize\n    ensures { result < 2 }\n{\n    1\n}\n"
    above.write_text("#![dialect(Rust)]\nfn uses() -> usize\n    ensures { result < 2 }\n{\n    below::limit()\n}\n\nfn main() {\n    uses();\n}\n")
    said = lambda *it: subprocess.run([str(NEW / "build/rattle"), *map(str, it)], check=True)

    def makes(text):
        below.write_text(text)
        libraries = [it for name in ("--library-crates", "--interface", "--codegen-interface") for path in option(words, name) for it in (name, path)]
        said("interface", "--crate-name", "below", "--output", folder / "below.rti", "--codegen-output", folder / "below.rtc", *libraries, below)
        contracts = ["contracts", *words[1:-1], below]
        contracts[contracts.index("--crate-name") + 1] = "below"
        contracts[contracts.index("--output") + 1] = folder / "below.contracts"
        said(*contracts)

    makes(text)
    more = ["--interface", folder / "below.rti", "--codegen-interface", folder / "below.rtc", "--contracts", folder / "below.contracts"]
    ours = [*words[:-1], *map(str, more), str(above)]
    ours[ours.index("--crate-name") + 1] = "above"

    def ask(end):
        session = Session(ours, 4)
        good("the program holds over the first contract, in the session and in a fresh step", session.first[1][0] and fresh(ours, 4)[1][0])
        session.at_rest()
        makes(text.replace("result < 2", "result < 3"))
        good("and a fresh step refuses it over the weaker one", not fresh(ours, 4)[1][0])
        found = end(session)
        makes(text)
        return found

    is_right, said_ = ask(lambda it: ends(it, "below.r"))
    good(f"the session gives no answer: {said_}", is_right)
    os.environ["TRIAL_NO_KEY"] = "1"
    word = ask(without_key)
    del os.environ["TRIAL_NO_KEY"]
    good(f"without the key it says {word!r}, which is wrong, so nothing else guards this", word == "ok")


def logic_folder(words):
    print("== a file of the logic changes", flush=True)
    folder = new_folder("logic")
    ours = list(words)
    for at, it in enumerate(words):
        if it == "--logic":
            name, path = words[at + 1].split("=", 1)
            subprocess.run(["cp", "-aL", "--", path, str(folder / name)], check=True)
            ours[at + 1] = f"{name}={folder / name}"
    file = max(folder.rglob("Lib.antt"), key=lambda it: it.stat().st_size)
    text = file.read_text()
    for has_key in (True, False):
        session = Session(ours, 4)
        good("the program holds", session.first[1][0])
        session.at_rest()
        file.write_text(text + "\n-- Another text.\n")
        good("a fresh step refuses the other logic", not fresh(ours, 4)[1][0])
        if has_key:
            is_right, said = ends(session, "has changed since this process read the library")
            good(f"the session gives no answer: {said}", is_right)
        else:
            word = without_key(session)
            good(f"without the key it says {word!r}, which is wrong, so nothing else guards this", word == "ok")
        file.write_text(text)
        os.environ["TRIAL_NO_KEY"] = "1"
    del os.environ["TRIAL_NO_KEY"]


def killed(source, words):
    print("== the session is killed during a step", flush=True)
    text = source.read_text()
    for wait in (0.05, 0.2, 0.4):
        source.write_text(text)
        session = Session(words, 4)
        session.at_rest()
        source.write_text(text.replace(BODY, "        x + 7\n"))
        session.process.stdin.write("\n")
        session.process.stdin.flush()
        time.sleep(wait)
        session.process.send_signal(signal.SIGKILL)
        session.process.wait()
        there = session.output.exists()
        source.write_text(text.replace(BODY, "        x + 8\n"))
        done = subprocess.run([*session.process.args[:-1]], capture_output=True, check=False)
        theorem = session.output.read_bytes()
        time.sleep(3)
        right = done.returncode == 0 and session.output.read_bytes() == theorem == fresh(words, 4)[1][2]
        good(f"after {wait} s: no result was there: {not there}; three seconds after a fresh step its theorem is still there", right and not there)
    left = lambda: [it.name for it in session.folder.iterdir() if ".session-" in it.name]
    before = left()
    again = subprocess.run([*session.process.args], input="", capture_output=True, text=True, check=False)
    good(f"it left {len(before)} folder, and the next session removes it: {left()}", before and not left() and again.returncode == 0)
    source.write_text(text)


def looked_at(source, words):
    """Each file of the library that the session or its copies open is one that it looks at."""
    print("== what it opens", flush=True)
    log = WORK / "opened"
    folder = new_folder("opens")
    theirs, _ = scope["words_in"](folder, words, 4)
    trace = ["strace", "-f", "-qq", "-e", "trace=openat,open", "-e", "status=successful", "-s", "4096", "-o", log]
    done = subprocess.run([*map(str, trace), *theirs, "--incremental"], input="\n\n", capture_output=True, text=True, check=False)
    good(f"it answers {done.stdout.split()}", done.stdout.split() == ["ok"] * 3)
    opened = {os.path.realpath(it) for it in re.findall(r'open(?:at)?\([^"]*"([^"]+)", O_RDONLY', log.read_text())}
    names = ("--interface", "--codegen-interface", "--contracts", "--logic-hashes", "--checked-logic")
    known = [os.path.realpath(it) for name in names for it in option(words, name)] + [os.path.realpath(it.split("=", 1)[1]) for it in option(words, "--logic")]
    known.append(os.path.realpath(NEW / "build/rattle"))
    others = ("/proc/", "/sys/", "/dev/", "/etc/", "/usr/", "/lib", str(folder.resolve()), "/tmp/antt-trial/build")
    missing = sorted(it for it in opened if not it.startswith(others) and it not in ("/proc", str(source.resolve())) and not any(it == k or it.startswith(k + "/") for k in known))
    good(f"of {len(opened)} files and folders, {len(missing)} are not looked at: {missing[:12]}", not missing)


def main():
    inner["shutil"].rmtree(WORK, ignore_errors=True)
    (WORK / "programs").mkdir(parents=True)
    texts = inner["texts"]()
    source = WORK / "programs/small.rt"
    small = texts["small"]
    source.write_text(small)
    words = inner["commands"](source)
    if inner["OLD"] != NEW:
        inner["adopt"](words)
    lower_crate(words)
    logic_folder(words)
    killed(source, words)
    looked_at(source, words)
    good("some of them pass, and some don't", 12 < sum(series("the 50 edits", source, words, [small, *fifty(small), small])) < 45)
    good("each passes", all(series("an import, and without it again", source, words, [small, small + IMPORTS, small, small + IMPORTS, small])))
    good("each passes", all(series("an empty program first", source, words, [EMPTY, texts["large"], EMPTY, texts["medium"], small])))
    good("each passes", all(series("a large program first", source, words, [texts["large"], EMPTY, small, texts["medium"]])))
    print("ALL IS AS IT SHOULD BE" if SAME[0] else "SOMETHING IS WRONG")
    sys.exit(not SAME[0])


main()
