"""Throwaway: macOS's proofs with ordered loads as they are, and then with one barrier wrong at a time."""
import re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGETS = ROOT / "rattle/targets"
OPTIONS = ["--define=target=aarch64-macos", "--define=loads=ordered"]
ENCODE = "cpu/arm64/assembler/src/encode.rt"
ENCODING = "cpu/arm64/assembler/specs/Encoding.antt"
KERNEL = "aarch64-macos/runtime/src/kernel.rt"
CALLS = "aarch64-macos/runtime/specs/Kernel.antt"
ASSEMBLER = "//compiler/backend/x86/assembler:assembler_test"
RUNTIME = "//compiler/backend/runtime:runtime_test"
THEORY = "//targets/cpu/arm64/theory:arm64_theory_test"
HOSTED = "//targets/aarch64-macos/hosted:macos_hosted_test"

LOAD = (ENCODE, "n, offset));\n        word(out, AFTER_LOADS);\n", "n, offset));\n{}")
SWAP = (ENCODE, "        barrier(out, ORDERS_LOADS, AFTER_ALL);\n            word(out, atomic_word", "{}            word(out, atomic_word")
OWN = (KERNEL, "        ordered.push(AFTER_LOADS);\n", "{}")
CALL = (KERNEL, "&[load, AFTER_ALL, CALL, AFTER_ALL]", "{}")
C_CALL = (CALLS, "[ load, after_all, 0xD63F_0200, after_all ]", "{}")
NOP = "0xD503_201F"

def put(edit, text): return (edit[0], edit[1], edit[2].replace("{}", text))

# In the code alone: the word is missing. In code and contract: a weaker word of the same size, so that no length changes.
PLANTS = [
    ("code: no barrier behind a load", [put(LOAD, "")], [ASSEMBLER], []),
    ("code: no barrier before casal", [put(SWAP, "")], [ASSEMBLER], []),
    ("code: no barrier behind the runtime's own load", [put(OWN, "")], [RUNTIME], []),
    ("code: no barrier ahead of the blr", [put(CALL, "&[load, CALL, AFTER_ALL]")], [RUNTIME], []),
    ("code: no barrier behind the blr", [put(CALL, "&[load, AFTER_ALL, CALL]")], [RUNTIME], []),
    ("both: a word that does nothing behind the runtime's own load",
     [put(OWN, f"        ordered.push({NOP});\n"), (CALLS, "[ word, after_loads ]", f"[ word, {NOP} ]")], [HOSTED], [RUNTIME]),
    ("both: DMB ISHLD ahead of the blr", [put(CALL, "&[load, AFTER_LOADS, CALL, AFTER_ALL]"),
     put(C_CALL, "[ load, after_loads, 0xD63F_0200, after_all ]")], [HOSTED], [RUNTIME]),
    ("both: DMB ISHLD behind the blr", [put(CALL, "&[load, AFTER_ALL, CALL, AFTER_LOADS]"),
     put(C_CALL, "[ load, after_all, 0xD63F_0200, after_loads ]")], [HOSTED], [RUNTIME]),
    ("both: a word that does nothing behind a load", [put(LOAD, f"        word(out, {NOP});\n"),
     (ENCODING, "width t n offset, after_loads ]\n\nabbrev pub is_even :", f"width t n offset, {NOP} ]\n\nabbrev pub is_even :")],
     [THEORY], [ASSEMBLER]),
    ("both: DMB ISHLD before casal", [put(SWAP, "        barrier(out, ORDERS_LOADS, AFTER_LOADS);\n"),
     (ENCODING, "last_bit w * 2 ^ 10) ∷ barrier ORDERS_LOADS after_all", "last_bit w * 2 ^ 10) ∷ barrier ORDERS_LOADS after_loads")],
     [THEORY], [ASSEMBLER]),
]

def text(path): return (TARGETS / path).read_text()

def changed(edits):
    old = {path: text(path) for path, _, _ in edits}
    for path, a, b in edits:
        now = text(path)
        assert now.count(a) == 1, (path, a, now.count(a))
        (TARGETS / path).write_text(now.replace(a, b))
    return old

def restore(old):
    for path, it in old.items(): (TARGETS / path).write_text(it)

def test(targets, more=()):
    start = time.time()
    ran = subprocess.run(["bazelisk", "test", "--noshow_progress", *more, *OPTIONS, *targets], cwd=ROOT / "rattle",
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return ran.returncode, ran.stdout, (time.time() - start) / 60

def main():
    if "--try" in sys.argv:
        for name, edits, *_ in PLANTS:
            old = changed(edits)
            print("==", name, flush=True)
            subprocess.run(["git", "diff", "-U0", "--", "rattle/targets"], cwd=ROOT)
            restore(old)
        return 0
    code, out, minutes = test(["//targets/aarch64-macos:ordered_proofs"])
    print(out[-3000:], f"\n== the suite as it is: exit {code}, {minutes:.1f} minutes", flush=True)
    if code: return 1
    lines, bad = [f"the suite as it is: green in {minutes:.1f} minutes"], 0
    for name, edits, refuse, take in PLANTS:
        old = changed(edits)
        for targets, wants in ((take, True), (refuse, False)):
            if not targets: continue
            code, out, minutes = test(targets)
            right = (code == 0) is wants
            bad += not right
            lines.append(f"{'as expected' if right else 'NOT AS EXPECTED'}: {name}: {targets[0]} "
                         f"{'passed' if code == 0 else 'failed'} ({minutes:.1f} minutes)")
            print("==", lines[-1], "\n", out[-3500:], flush=True)
        restore(old)
    print("== All\n" + "\n".join(lines))
    return 1 if bad else 0

sys.exit(main())
