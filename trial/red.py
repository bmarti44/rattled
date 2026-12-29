#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""TRIAL. The session's tests, and each of them once more with a guard taken out, which has to turn it red.

    red.py IMAGE     the folder with the image's Cargo.toml, beside links to antt and the facade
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
AXIOMS = [
    (HELD, "            && project.axioms.is_empty()\n", "\n"),
    (PARKED, "*axioms != held.axioms", "false"),
]
CLEARS = (HELD, "        shape.axioms.clear();\n", "")
GUARDS = {
    "no copy with a further thread": ("held", [(COPIES, "if now == expected {", "if now == expected || now.len() > expected.len() {")]),
    "each other thread sleeps where it slept": ("held", [(COPIES, "if place_of(*number)?.as_ref() != Some(place) {", "if false && place_of(*number)?.as_ref() != Some(place) {")]),
    "a step runs in the copy alone": ("held", [(HELD, '            crate::trial_mark("asked for");\n', "            (self.step)();\n")]),
    "a spare copy waits for its job": ("held", [(HELD, "    if go.read_exact(&mut [0]).is_err() {\n", "    if false && go.read_exact(&mut [0]).is_err() {\n")]),
    "the process that goes on doesn't grow": ("held", [(HELD, "        *lock(&LAST) = Some(stepped.clone());\n", "        std::mem::forget(vec![1u8; 1 << 20]);\n        *lock(&LAST) = Some(stepped.clone());\n")]),
    "axioms: neither side compares": ("held", AXIOMS),
    "axioms: the parent has none": ("held", [CLEARS]),
    "axioms: the parent has one, and neither side compares": ("held", [*AXIOMS, CLEARS], "an axiom below"),
    "the lower crates are the parent's": ("held", [(PARKED, "(sums(met.as_ref()) != sums(self.table.interfaces())).then_some", "false.then_some")]),
    "the folders' texts are the parent's": ("held", [(HELD, "            && self.project.hashed.is_as(&project.hashed)\n", "\n")]),
    "a report has its hash": ("facade", [(HELD, "if Sha256::digest(rest).0 != *hash {", "if Sha256::digest(rest).0 != *hash && false {")]),
    "a copy that failed after its report": ("copies", [(COPIES, "return ended != -1 && status == 0;", "return ended != -1;")]),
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
    return "green" if done.returncode == 0 else "red", said


def main():
    good = True
    for which in TESTS:
        color, said = test(which)
        print(f"== {which}: {color}")
        print("\n".join(said.splitlines()[-70 if color == "green" else -150:]), flush=True)
        good &= color == "green"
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
        color, said = test(which, *case)
        for path, text in before.items():
            path.write_text(text)
        why = [it for it in said.splitlines() if "panicked" in it or "left:" in it or "right:" in it or "error" in it or it.startswith(("round", "== "))]
        print(f"-- without \"{name}\": {which} is {color}\n      " + "\n      ".join(why[-9:]), flush=True)
        good &= color in ("red", "hangs")
    sys.exit(0 if good else "a guard can go and nothing notices")


main()
