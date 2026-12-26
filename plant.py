"""plant.py NAME ROOT: plants one mistake in ARM64's calling convention, to see whether the tests notice."""
import sys
from pathlib import Path

CONVENTION = "rattle/targets/aarch64-linux/adapters/src/convention.rt"
BORDER = "rattle/targets/aarch64-linux/runtime/src/border.rt"
MISTAKES = {
    "none": (CONVENTION, "", ""),
    # C.1: a struct of four floats is taken for one of words
    "c1-four-floats": (CONVENTION, "const MAX_FLOATS: u64 = 4;", "const MAX_FLOATS: u64 = 3;"),
    # C.3: after a value that found too few float registers, a later one gets one
    "c3-floats-go-on": (CONVENTION, "        slots.floats = REGISTERS as u8;\n", ""),
    # C.10: 16-byte alignment doesn't round the register's number up
    "c10-no-even-register": (CONVENTION, "first = first.saturating_add(first % 2);", "first = first.saturating_add(0);"),
    # C.13: the same as C.3 for words
    "c13-words-go-on": (CONVENTION, "        slots.words = REGISTERS as u8;\n", ""),
    # C.14: 16-byte alignment doesn't align the stack
    "c14-no-stack-alignment": (CONVENTION, "        slots.stack = aligned(slots.stack);\n", "        slots.stack = slots.stack;\n"),
    # Results: the address for a large one isn't in X8
    "result-address": (BORDER, "pub const RESULT_ADDRESS: u64 = 64;", "pub const RESULT_ADDRESS: u64 = 56;"),
    # 6.1.1: X27 and X28 have changed when a callback returns
    "callee-saved": (BORDER, "    0xA94D_73FB, // ldp x27, x28, [sp, #208]\n", "    0xAA1F_03FB, // mov x27, xzr\n"),
    # 6.4.5.1: SP isn't a multiple of 16 where C is called
    "stack-pointer": (BORDER, "    0x927C_EC9F, // and sp, x4, #-16\n", "    0x9100_009F, // mov sp, x4\n"),
}

if __name__ == "__main__":
    file, old, new = MISTAKES[sys.argv[1]]
    path = Path(sys.argv[2]) / file
    text = path.read_text(encoding="utf-8")
    if old:
        assert text.count(old) == 1, (sys.argv[1], text.count(old))
        path.write_text(text.replace(old, new), encoding="utf-8")
    print(sys.argv[1], "planted")
