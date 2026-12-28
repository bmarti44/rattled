"""plant.py KIND: takes one kind of barrier out of a compiler with ordered loads. The code keeps its length.
loads: `LDAPUR` is `LDUR`, which orders nothing.   calls: no barrier around `svc`.   swaps: none before `casal`."""
import sys
from pathlib import Path

ENCODE, KERNEL = Path("targets/cpu/arm64/assembler/src/encode.rt"), Path("targets/aarch64-linux/runtime/src/kernel.rt")

def replace(file, old, new, times):
    text = file.read_text()
    assert text.count(old) == times, (file, old, text.count(old))
    file.write_text(text.replace(old, new))

kind = sys.argv[1]
if kind == "loads":
    replace(ENCODE, "offset_word(0x1940_0000,", "offset_word(0x3840_0000,", 4)
elif kind == "calls":
    replace(KERNEL, "const AFTER_ALL: u32 = 0xD503_3BBF;", "const AFTER_ALL: u32 = 0xD503_201F;", 1)
elif kind == "swaps":
    replace(ENCODE, "            barrier(out, ORDERS_LOADS, AFTER_ALL);\n            word(out, atomic_word(0x08E0_FC00",
            "            barrier(out, ORDERS_LOADS, 0xD503_201F);\n            word(out, atomic_word(0x08E0_FC00", 1)
else:
    sys.exit("no such kind")
