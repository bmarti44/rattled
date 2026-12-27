#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Shows that `compare.py` finds a wrong rule: it plants some in copies of the model, one by one. planted.py ANTT"""

import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

import compare

# What is wrong, the file, the text and what stands there instead, and the kinds of cases that should notice.
PLANTED = [
    ("the carry of a subtraction from an equal number", "Execute", "c = leb (2 ^ 64) (total a b carry);",
     "c = ltb (2 ^ 64) (total a b carry);", "sum"),
    ("a signed load that isn't extended", "RicherRuns", "loaded load_signed log word = extended (8 * 2 ^ log) 64 word",
     "loaded load_signed log word = word", "move"),
    ("a shift by 64 to 127", "Execute", "(shifted op (reg s n) (reg s m % 64))", "(shifted op (reg s n) (reg s m % 128))", "shift"),
    ("SP read as zero", "State", "base s number = cond (eqb number 31) (s.sp % 2 ^ 64)", "base s number = cond (eqb number 31) 0",
     "memory"),
    ("a register that gets zero in place of SP", "Execute", "with_reg d (s.sp % 2 ^ 64) s", "with_reg d 0 s", "fromsp"),
    ("an acquiring load that gives one too much", "Execute", "(load (byte_count size) (access_address unscaled n imm9 s) bytes)",
     "(load (byte_count size) (access_address unscaled n imm9 s) bytes + 1)", "acquire"),
    ("SP lowered by one too many", "Execute", "(total (s.sp % 2 ^ 64) (invert imm12) 1)",
     "(total (s.sp % 2 ^ 64) (invert imm12) 0)", "movesp"),
    ("the upper half of a vector register kept", "Execute", "(binary_result op f (lane f (s.q n)) (lane f (s.q m)))",
     "(binary_result op f (lane f (s.q n)) (lane f (s.q m)) + vector s d / 2 ^ 64 * 2 ^ 64)", "f2"),
    ("a word that no processor reads", "Richer", "fits_width amount = ltb amount (cond wide 64 32)", "fits_width amount = true",
     "changed"),
]  # fmt: skip


def differ(antt, model, kinds):
    command = [sys.executable, "-B", compare.HERE / "compare.py", antt, "--model", model, "--kinds", kinds, "--seed", "planted"]
    with tempfile.TemporaryDirectory() as folder:
        done = subprocess.run([*command, "--keep", f"{folder}/differ.json"], capture_output=True, text=True)
    if done.returncode not in (0, 1):
        sys.exit(done.stdout + done.stderr)
    lines = done.stdout.splitlines()
    return done.returncode, "\n".join([line for line in lines if "DIFFERS" in line][:3] + lines[-1:])


def main():
    missed = 0
    for what, file, right, wrong, kinds in PLANTED:
        with tempfile.TemporaryDirectory() as folder:
            model = pathlib.Path(folder, "model")
            shutil.copytree(compare.HERE.parent / "src", model / "src")
            project = json.loads((compare.HERE.parent / "antt-project.json").read_text())
            (model / "antt-project.json").write_text(json.dumps({**project, "mounts": compare.mounts(None)}))
            before, said = differ(sys.argv[1], model, kinds)
            if before:
                sys.exit(f"The model differs before anything is planted:\n{said}")
            source = model / "src" / f"{file}.antt"
            text = source.read_text()
            if text.count(right) != 1:
                sys.exit(f"{file}.antt doesn't have this once: {right}")
            source.write_text(text.replace(right, wrong))
            found, said = differ(sys.argv[1], model, kinds)
        print(f"{'found' if found else 'MISSED'}: {what}\n{said}", flush=True)
        missed += not found
    sys.exit(bool(missed))


if __name__ == "__main__":
    main()
