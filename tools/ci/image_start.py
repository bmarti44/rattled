# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Check the linked x86-64 compiler from the ELF entry through the first CPUID.

This is an allowlist for the pinned musl startup, including both arms of branches
and the whole Rust memcpy. Review any new instruction, constructor or call edge.
The main trampoline and Rattle entry live in sections added by the Rattle linker.
"""

import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

FUNCTIONS = """
_start _start_c __dls2 __libc_start_main __init_libc __init_tls __copy_tls memcpy __init_tp
__set_thread_area __init_ssp libc_start_main_stage2 __libc_start_init _init __do_init
""".split()  # noqa: SIM905
BASELINE = set(
    """
addl addq andl andq callq cltq cmovaq cmoveq cmpb cmpl cmpq hlt ja jae jb jbe je jmp jmpq jne jns js
leaq movaps movb movl movq movslq movups movw movzbl movzwl negq nop nopl nopw popq pushq pxor
retq shrq subq syscall testb testl testq xorl xorq
""".split()  # noqa: SIM905
)


# Reviewed musl path. _start_c jumps to __dls2, which loads main into rdi.
# __libc_start_main preserves it in r13 through libc setup and jumps to stage2.
# stage2 saves it in rbx across the constructor loop and calls it through rbx.
REVIEWED = {
    "_start_c": "52f6f5e32580215ef7ee495541ee90fac6c565ac0e6d7a29785b7fc31bc1d578",
    "__dls2": "f8f01fc285fa81c056d391649cc748ec81dc24d91aa994b6cd7cf9a45b80daa4",
    "__libc_start_main": "13ba55c6048f6fa8705525d4b66ae151173812aecf388dbdecb82567ae5787b7",
    "__libc_start_init": "c79a368e91a7b98787cbe7d478c6139bf0b7f32aec703ce22a09fb2219426590",
    "libc_start_main_stage2": "38bff24dbc86faccc6ffa6af59bfd4df81b8d932790a06d78d900eb0babfeb6e",
}


def fingerprint(rows, start, end, targets):
    """Keep registers, constants, offsets and branch destinations. Resolve RIP references separately below."""
    sequence = []
    for at, op, *args in rows:
        operands = "".join(args).split("#")[0].split("<")[0]
        if op.startswith(("call", "j")) and not operands.startswith("*"):
            dest = int(operands, 16)
            operands = str(dest - start) if start <= dest < end else targets[dest]
        operands = re.sub(r"-?0x[0-9a-f]+\(%rip\)", "(%rip)", operands)
        sequence.append(f"{int(at[:-1], 16) - start} {op} {operands}")
    return hashlib.sha256("\n".join(sequence).encode()).hexdigest()


def require(ok, what):
    if not ok:
        raise ValueError(what)


def check(file):
    dump = shutil.which("llvm-objdump") or "llvm-objdump-18"
    elf = subprocess.check_output(["readelf", "-WhlsrS", file], text=True)
    symbols = {}
    relocs = {}
    sections = {}
    names = {*FUNCTIONS, "main", "exit", "__unmapself"}
    for line in elf.splitlines():
        row = line.split()
        require(row[:1] != ["INTERP"], "unexpected PT_INTERP")
        require(row[2:3] != ["R_X86_64_IRELATIVE"], "unexpected IRELATIVE resolver")
        if len(row) == 8 and row[-1] in names:
            symbols.setdefault(row[-1], (int(row[1], 16), int(row[2])))
        if len(row) == 4 and row[2] == "R_X86_64_RELATIVE":
            relocs[int(row[0], 16)] = int(row[3], 16)
        if match := re.match(r"\s*\[\s*\d+\]\s+(\.\S+)\s+\S+\s+(\w+)\s+(\w+)\s+(\w+)", line):
            sections[match[1]] = tuple(int(v, 16) for v in match.groups()[1:])

    def address(name):
        return symbols[name][0]

    def read(at, n):
        for start, offset, size in sections.values():
            if start <= at and at + n <= start + size:
                with file.open("rb") as f:
                    f.seek(offset + at - start)
                    return f.read(n)
        raise ValueError(f"unmapped {at:x}")

    require(address("_start") == int(re.search(r"Entry point address:\s+(\S+)", elf)[1], 16), "entry")
    init, _, size = sections[".init_array"]
    require(size == 8 and relocs[init] == address("__do_init") and ".preinit_array" not in sections, "constructors")
    main = address("main")
    require(read(main, 16) == bytes.fromhex("488d5ef8 488d0505000000 480300 ffe0"), "main trampoline")
    entry = main + 16 + int.from_bytes(read(main + 16, 8), "little", signed=True)
    # Set the stack bound, save rbx and rdx, select leaf 0 and check the processor.
    require(read(entry, 25) == bytes.fromhex("49c7c700000080 4c8bc3 4c8bca b800000000 b900000000 0fa2"), "CPUID")
    print(f"main {main:x} -> {entry:x} through CPUID, TLS {sections['.tdata'][2]} bytes")

    # No ELF sizes on the assembly routines. The call to exit after main returns is out of scope.
    ends = {
        "_start": address("_start_c"),
        "_init": address("_init") + sections[".init"][2],
        "__set_thread_area": address("__unmapself"),
    }
    indirect = {
        "_start_c": ("jmpq", "*%rax"),
        "__libc_start_main": ("jmpq", "*%rax"),
        "__libc_start_init": ("callq", "*(%rbx)"),
        "libc_start_main_stage2": ("callq", "*%rbx"),
    }
    targets = {address(name): name for name in [*FUNCTIONS, "exit"]}
    for name in FUNCTIONS:
        start, size = symbols[name]
        end = ends.get(name, start + size)
        lines = subprocess.check_output(
            [dump, "-dz", "--no-show-raw-insn", "--print-imm-hex", f"--start-address={start}", f"--stop-address={end}", file],
            text=True,
        )
        rows = [line.split() for line in lines.splitlines() if re.match(r"\s*[0-9a-f]+:", line)]
        require(rows and int(rows[0][0][:-1], 16) == start, name)
        if name in REVIEWED:
            actual = fingerprint(rows, start, end, targets)
            require(actual == REVIEWED[name], f"{name} sequence changed ({actual})")
        print(f"{name} {start:x}..{end:x}", " ".join(sorted({row[1] for row in rows})))
        for row in rows:
            op = row[1]
            require(op in BASELINE or (op == "rep" and row[2] in ("movsb", "stosq")), f"{name} {' '.join(row)}")
            if op.startswith(("call", "j")):
                if row[2].startswith("*"):
                    require(indirect.pop(name, None) == (op, row[2]), row)
                else:
                    target = int(row[2], 16)
                    if name == "libc_start_main_stage2" and target == address("exit"):
                        continue
                    if name == "__do_init" and target == 0:  # absent weak __register_frame_info
                        continue
                    require(start <= target < end or target in map(address, FUNCTIONS), row)
        # Resolve the four indirect transfers above (including the two through the GOT).
        refs = [int(x, 16) for x in re.findall(r"# (0x[0-9a-f]+)", lines)]
        if name == "_start_c":
            require(refs == [address("__dls2")], name)
        elif name == "__libc_start_main":
            require(refs == [address("libc_start_main_stage2")], name)
        elif name == "__dls2":
            require([relocs[x] for x in refs] == [sections[".fini"][0], address("_init"), main], name)
        elif name == "__libc_start_init":
            require([relocs[x] for x in refs] == [init, init + 8], name)
        elif name == "__do_init":
            require(refs[1] not in relocs and read(refs[1], 8) == bytes(8), name)
    require(not indirect, indirect)


if __name__ == "__main__":
    try:
        check(Path(sys.argv[1]))
    except (ValueError, LookupError, TypeError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(
            f"Startup audit failed ({error}). Read the changed startup disassembly and repeat the old CPU test.\n"
            "In tools/ci run RATTLED_TEST_COMPILER=/path/to/rattle python3 -m unittest -v test_image_start.Conroe"
        )
