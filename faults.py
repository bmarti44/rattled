# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""A trial, to be thrown away: plants a fault in the step with several threads, and counts how often each form of the test finds it."""
import re, struct, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from collections import Counter

HOME = Path(__file__).resolve().parent
RATTLE = HOME / "rattle"
sys.path.insert(0, str(RATTLE / "targets/aarch64-linux/tests"))
FOLDER = RATTLE / "compiler/backend/build/objects/tests/unreached"
WANTED = (FOLDER / "stdout").read_text()


def change(file, old, new):
    text = (RATTLE / file).read_text()
    assert text.count(old) == 1, (file, old)
    (RATTLE / file).write_text(text.replace(old, new))


def claims(pauses):
    """Asks whether another thread has claimed the item, gives the lock back, waits a moment, and claims it then."""
    file = "compiler/backend/build/objects/src/claims.rt"
    text = (RATTLE / file).read_text()
    begin = text.index("        if !self.optional.contains(&id)")
    end = text.index("        let library = self.library;\n        Some(Own")
    text = text[:begin] + """        if !self.optional.contains(&id) || self.referred.of(id).lock().contains(&id) {
            return None;
        }
        for _ in 0..%d {
            std::hint::spin_loop();
        }
        self.referred.of(id).lock().insert(id);
""" % pauses + text[end:]
    (RATTLE / file).write_text(text)


def weaker(word, what):
    """The instruction without its order: for `release` only a compare-and-swap, or for `all` each one."""
    if word & 0x3FA07C00 == 0x08A07C00:  # cas
        return word & ~(1 << 15) if what == "release" else word & ~(1 << 15 | 1 << 22)
    if what == "release":
        return word
    if word & 0x3F200C00 == 0x38200000:  # swp, ldadd and so on
        return word & ~(3 << 22)
    if word & 0x3FE00C00 in (0x19000000, 0x19400000):  # stlur, ldapur
        return word & 0xC01FF3FF | (0x38400000 if word >> 22 & 1 else 0x38000000)
    if word & 0x3FFFFC00 == 0x089FFC00:  # stlr
        return word & 0xC00003FF | 0x39000000
    if word & 0x3FFFFC00 == 0x08DFFC00:  # ldar
        return word & 0xC00003FF | 0x39400000
    return word


def patch(program, what):
    """Changes only what is an instruction, by barriers.py. Those beside a system call keep their barriers."""
    import barriers

    data, seen = bytearray(program.read_bytes()), Counter()
    table, count, names = struct.unpack_from("<Q", data, 40)[0], *struct.unpack_from("<HH", data, 60)
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, table + 64 * n) for n in range(count)]
    for name, address, words in list(barriers.functions(bytes(data))):
        distances, texts = barriers.no_code(words)
        section = next(it for it in sections if it[2] & 4 and it[3] <= address < it[3] + it[5])
        place = address - section[3] + section[4]
        for at, word in enumerate(words if what != "none" else ()):
            if at in distances or at in texts:
                continue
            new = weaker(word, what)
            is_cas = at + 1 < len(words) and words[at + 1] & 0x3FA07C00 == 0x08A07C00
            if word == barriers.AFTER_ALL and is_cas:
                new = 0xD503201F
            if new != word:
                struct.pack_into("<I", data, place + 4 * at, new)
                seen[hex(word & 0x3FE0FC00)] += 1
    print("changed", sum(seen.values()), "instructions", seen, flush=True)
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
            ran = subprocess.run([program, folder], cwd=FOLDER, env=variables, capture_output=True, text=True, timeout=600 if rounds > 10 else 120)
        except subprocess.TimeoutExpired as late:
            return False, (late.stderr or b"").count(b"a round"), 600 if rounds > 10 else 120, "it hangs"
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
    if fault.isdigit():
        claims(int(fault))
    label = "//compiler/backend/build/objects/tests/unreached:object_unreached"
    subprocess.run(["bazelisk", "build", "--noshow_progress", "--norun_validations", label], cwd=RATTLE, check=True)
    program = RATTLE / "bazel-bin/compiler/backend/build/objects/tests/unreached/object_unreached"
    if not fault.isdigit():
        program = patch(program, fault)
    if fault == "none":
        show("the copy without a fault", program, 8, 10)
        continue
    show(f"{fault}, as before", program, 200, 0)
    show(f"{fault}, in rounds", program, 12, 200)
    show(f"{fault}, both, five times", program, 100, 10)
