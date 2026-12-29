#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""TRIAL. The session's tests, and each of them once more with a guard taken out, which has to turn it red.

    Run trial/guards.sh on Linux. The wrapper supplies a disposable checkout and an image folder.
"""

import os
import subprocess
import sys
from pathlib import Path

IMAGE = Path(sys.argv[1])
COPIES = "antt/crates/antt-process-sys/src/copies.rs"
PARKED = "antt/crates/antt-elab/src/session/checking/parked.rs"
HELD = "rattle/compiler/antt-facade/src/check/held.rs"
ENV = {**os.environ, "RUST_BACKTRACE": "0", "CARGO_PROFILE_RELEASE_LTO": "off", "CARGO_PROFILE_RELEASE_CODEGEN_UNITS": "16", "CARGO_PROFILE_RELEASE_OPT_LEVEL": "1"}
TESTS = {
    "held": ["--test", "held"],
    "facade": ["--lib", "held"],
    "copies": ["--manifest-path", "antt/crates/antt-process-sys/Cargo.toml", "--test", "copies"],
}
KEY = "rattle/compiler/antt-facade/src/check/held/key.rs"
FOLDERS = "rattle/compiler/antt-facade/src/check/held/folders.rs"
AXIOMS = [
    (HELD, "            && project.axioms.is_empty()\n", "\n"),
    (PARKED, "*axioms != held.axioms", "false"),
]
CLEARS = (HELD, "        shape.axioms.clear();\n", "")
LOOKS = [(HELD, "        first_look?;\n", ""), (HELD, "        self.key.look()?;\n", "")]
# Each with the test that has to turn red, and for `held` with its case.
GUARDS = {
    "no copy with a further thread": ("held", [(COPIES, "if now == expected {", "if now == expected || now.len() > expected.len() {")], "a third"),
    "each other thread sleeps where it slept": ("held", [(COPIES, "if place_of(*number)?.as_ref() != Some(place) {", "if false && place_of(*number)?.as_ref() != Some(place) {")], "a first that moves"),
    "a step runs in the copy alone": ("held", [(HELD, "        let first_look = self.clear()", "        (self.host.step)();\n        let first_look = self.clear()")], "a second"),
    "a step writes in its own folder": ("held", [(HELD, "STEP_FOLDER.get().is_none_or(|it| !question.1.starts_with(it))", "false")], "a step in another folder"),
    "the process that goes on doesn't grow": ("held", [(HELD, "        *lock(&LAST) = Some(stepped.clone());\n", "        std::mem::forget(vec![1u8; 1 << 20]);\n        *lock(&LAST) = Some(stepped.clone());\n")], "many"),
    "axioms: neither side compares": ("held", AXIOMS, "a second"),
    "axioms: the parent has none": ("held", [CLEARS], "an axiom below"),
    "axioms: the parent has one, and neither side compares": ("held", [*AXIOMS, CLEARS], "an axiom below"),
    "the lower crates are the parent's": ("held", [(PARKED, "(sums(met.as_ref()) != sums(self.table.interfaces())).then_some", "false.then_some")], "another library below"),
    "the key, between two steps": ("held", LOOKS, "the library changes between two steps"),
    "the key, both looks, during a step": ("held", LOOKS, "the library changes during a step"),
    "the key, the second look": ("held", LOOKS[1:], "the library changes during a step"),
    "the key looks at the times that nobody can set": ("facade", [(KEY, "(it.ctime(), it.ctime_nsec())", "(0, 0)")]),
    "the key keeps the path that was given": ("facade", [(KEY, "std::path::absolute(path)", "Path::new(path).canonicalize()")]),
    "the key follows links again": ("facade", [(KEY, "        links.push(state_of(next, &it));\n", "        _ = state_of(next, &it);\n")]),
    "the key looks at links in a folder": ("facade", [(KEY, "                if entry.file_type()?.is_symlink() {\n", "                if false {\n")]),
    "a step that fails leaves nothing": ("held", [(HELD, "        if said.stepped.is_ok {\n", "        {\n")], "a second"),
    "the host makes room before a step": ("held", [(HELD, "        if !(self.host.make_room)() {\n", "        if false {\n")], "an old result in the way"),
    "nothing old stands in a result's place": ("held", [(HELD, "self.clear().and_then(|()| self.key.look())", "self.key.look()")], "a second"),
    "a copy ends with its process": ("held", [(COPIES, "                ends_with(own);\n", "")], "the process is killed"),
    "a copy has no part in the questions and answers": ("copies", [(COPIES, "                has_no_host();\n", "")]),
    "what a killed process left goes": ("held", [(FOLDERS, "        remove_those_of_ended_processes(&output);\n", "")], "the process is killed"),
    "a report has its hash": ("facade", [(HELD, "if Sha256::digest(rest).0 != *hash {", "if Sha256::digest(rest).0 != *hash && false {")]),
    "a copy's end tells whether it failed": ("copies", [(COPIES, "return ended != -1 && status == 0;", "return ended != -1;")]),
    "a stuck copy is ended": ("copies", [(COPIES, "} else if since.elapsed() >= at_most {", "} else if false && since.elapsed() >= at_most {")]),
    "a copy that works isn't stuck": ("copies", [(COPIES, "if now.is_none() || now != used {", "if used.is_none() {")]),
}


def test(which, case=None):
    words = ["cargo", "test", "--release", *TESTS[which]]
    if which != "copies":
        words += ["--manifest-path", str(IMAGE / "Cargo.toml")]
    try:
        done = subprocess.run(words, capture_output=True, text=True, errors="replace", check=False, env={**ENV, **({"HELD_TEST_CASE": case} if case else {})}, timeout=300 if which == "copies" else 1500)
    except subprocess.TimeoutExpired as it:
        return "hangs", str(it.stdout)[-1500:]
    said = done.stdout + done.stderr
    if "could not compile" in said:
        return "DOESN'T COMPILE", said[-5000:]
    if case and f"== {case}\n" not in said:
        return "CASE NOT STARTED", said[-5000:]
    if which == "facade" and "running 0 tests" in said:
        return "NO FACADE TESTS", said[-5000:]
    return "green" if done.returncode == 0 else "red", said


def main():
    good = True
    for which in TESTS:
        color, said = test(which)
        print(f"== {which}: {color}")
        print("\n".join(said.splitlines()[-70 if color == "green" else -150:]), flush=True)
        good &= color == "green"
    # Check the exact invocation used for a single case too. A bad selector or missing working
    # directory would otherwise count as evidence that a guard was working.
    for case in sorted({entry[2] for entry in GUARDS.values() if len(entry) == 3}):
        color, said = test("held", case)
        print(f"== baseline {case}: {color}", flush=True)
        if color != "green":
            print(said[-5000:])
            good = False
    if not good:
        sys.exit("the tests aren't green with all guards")
    for name, (which, edits, *case) in GUARDS.items():
        before = {}
        for file, old, new in edits:
            path = Path(file)
            text = path.read_text()
            before.setdefault(path, text)
            if text.count(old) != 1:
                sys.exit(f"{name}: {file} has {text.count(old)} of {old!r}")
            path.write_text(text.replace(old, new))
        try:
            color, said = test(which, *case)
        finally:
            for path, text in before.items():
                path.write_text(text)
        why = [it for it in said.splitlines() if "panicked" in it or "left:" in it or "right:" in it or "error" in it or it.startswith(("round", "== "))]
        print(f"-- without \"{name}\": {which} is {color}\n      " + "\n      ".join(why[-9:]), flush=True)
        good &= color in ("red", "hangs")
    sys.exit(0 if good else "a guard can go and nothing notices")


main()
