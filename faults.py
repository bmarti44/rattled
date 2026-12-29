# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""A trial, to be thrown away: plants a fault in the step with several threads, and counts how often each form of the test finds it."""
import re, struct, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HOME = Path(__file__).resolve().parent
RATTLE = HOME / "rattle"
sys.path.insert(0, str(RATTLE / "targets/aarch64-linux/tests"))
FOLDER = RATTLE / "compiler/backend/build/objects/tests/unreached"
WANTED = (FOLDER / "stdout").read_text()


def change(file, old, new):
    text = (RATTLE / file).read_text()
    assert text.count(old) == 1, (file, old)
    (RATTLE / file).write_text(text.replace(old, new))


def claims():
    """Asks whether another thread has claimed the item, gives the lock back, and claims it then."""
    change(
        "compiler/backend/build/objects/src/claims.rt",
        "if !self.optional.contains(&id) || !self.referred.of(id).lock().insert(id) {\n            return None;\n        }\n",
        "if !self.optional.contains(&id) || self.referred.of(id).lock().contains(&id) {\n            return None;\n        }\n"
        "        self.referred.of(id).lock().insert(id);\n",
    )


def weaker(word, what):
    """The instruction without its order: `release` only on compare-and-swap, or `all`."""
    if word & 0x3FA07C00 == 0x08A07C00:  # cas
        return word & ~(1 << 15) if what == "release" else word & ~(1 << 15 | 1 << 22)
    if what == "release":
        return word
    if word & 0x3F200C00 == 0x38200000:  # swp, ldadd and so on
        return word & ~(3 << 22)
    if word & 0x3FFFFC00 == 0x089FFC00:  # stlr
        return word & 0xC00003FF | 0x39000000
    if word & 0x3FFFFC00 == 0x08DFFC00:  # ldar
        return word & 0xC00003FF | 0x39400000
    return 0xD503201F if word == 0xD5033BBF else word  # dmb ish


def patch(program, what):
    data = bytearray(program.read_bytes())
    start, size, count = struct.unpack_from("<Q", data, 32)[0], *struct.unpack_from("<HH", data, 54)
    changed = 0
    for at in range(start, start + size * count, size):
        kind, flags, offset, _, _, length = struct.unpack_from("<IIQQQQ", data, at)
        if kind == 1 and flags & 1:
            for place in range(offset, offset + length - 3, 4):
                word = struct.unpack_from("<I", data, place)[0]
                if (new := weaker(word, what)) != word:
                    struct.pack_into("<I", data, place, new)
                    changed += 1
    print(f"changed {changed} instructions", flush=True)
    out = Path(tempfile.mkdtemp()) / "program"
    out.write_bytes(data)
    out.chmod(0o755)
    return out


def once(program, rounds):
    """Whether it is as wanted, the rounds that it did, its time, and how it ended."""
    variables = {"PATH": "/usr/bin:/bin"} | ({"ROUNDS": str(rounds)} if rounds else {})
    began = time.time()
    with tempfile.TemporaryDirectory() as folder:
        try:
            ran = subprocess.run([program, folder], cwd=FOLDER, env=variables, capture_output=True, text=True, timeout=900)
        except subprocess.TimeoutExpired as late:
            return False, (late.stderr or b"").count(b"a round"), 900, "it hangs"
    good = ran.returncode == 0 and ran.stdout == WANTED
    why = "" if good else f"{ran.returncode} " + " | ".join([it for it in ran.stderr.splitlines() if it != "a round"][-2:])[:200]
    if not good and ran.returncode == 0:
        why = "another output"
    return good, ran.stderr.count("a round"), time.time() - began, why


def show(name, program, processes, rounds):
    began = time.time()
    with ThreadPoolExecutor(4) as four:
        ran = list(four.map(lambda _: once(program, rounds), range(processes)))
    bad = [it for it in ran if not it[0]]
    print(f"== {name}: {processes} processes, {rounds or 'no'} rounds: {len(bad)} found it, {time.time() - began:.0f} s", flush=True)
    if rounds:
        done = sum(it[1] for it in ran)
        print(f"   {done} rounds were right, {len(bad)} wrong. The first wrong one came after {sorted(it[1] for it in bad)}")
    for why in sorted({it[3] for it in bad})[:6]:
        print("   ", sum(it[3] == why for it in bad), "times:", why)
    sys.stdout.flush()


import run

run.without_verdicts()
change("compiler/backend/build/objects/tests/unreached/src/main.rt", 'assert!(again == first, "{again}");\n', 'assert!(again == first, "{again}");\n            eprintln!("a round");\n')
for fault in sys.argv[1:]:
    if fault == "claims":
        claims()
    label = "//compiler/backend/build/objects/tests/unreached:object_unreached"
    subprocess.run(["bazelisk", "build", "--noshow_progress", "--norun_validations", label], cwd=RATTLE, check=True)
    program = RATTLE / "bazel-bin/compiler/backend/build/objects/tests/unreached/object_unreached"
    if fault in ("release", "all"):
        program = patch(program, fault)
    show(f"{fault}, as before", program, 200, 0)
    show(f"{fault}, in rounds", program, 12, 200)
    show(f"{fault}, both", program, 20, 10)
