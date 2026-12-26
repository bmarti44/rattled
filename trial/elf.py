"""Has Apple's clang compile a generated signatures.c, and writes it so that GCC on ARM64 Linux can assemble it.

    elf.py c SIGNATURES.c OUT.c      without C's library, which has Linux's convention
    elf.py elf APPLE.s FOLDER        writes FOLDER/apple.s, and FOLDER/signatures.c that includes it
"""
import re
import sys
from pathlib import Path


def freestanding(text):
    text = re.sub(r"#include <std(io|lib)\.h>\n", "", text)
    text, count = re.subn(r'printf\("signature %d: C got something else\\n", n\), exit\(1\)', "signature_failed(n)", text)
    assert count == 1
    return text.replace("#define CHECK", "#include <stddef.h>\nextern void signature_failed(int n);\n#define CHECK")


def elf(text):
    out = []
    for line in text.split("\n"):
        line = re.sub(r"\s*;.*", "", line).rstrip()
        word = line.split()[0] if line.split() else ""
        if not word or word in (".build_version", ".subsections_via_symbols", ".loh") or word.startswith(".cfi_"):
            continue
        if word == ".section":
            name = line.split(None, 1)[1].split(",")[1]
            assert name in ("__text", "__const", "__literal4", "__literal8", "__literal16", "__cstring"), line
            out.append(".text" if name == "__text" else '.section .rodata')
            continue
        assert "@GOT" not in line, line
        line = re.sub(r"([\w.$]+)@PAGEOFF", r":lo12:\1", line).replace("@PAGE", "")
        assert "@" not in line, line
        # A local label, and then a symbol of C's.
        line = re.sub(r"(?<![\w.$])([lL](?:BB\d|CPI|_)[\w.$]*)", r".L\1", line)
        line = re.sub(r"(?<![\w.$])_(\w)", r"\1", line)
        out.append(line)
    out.append('.section .note.GNU-stack,"",%progbits')
    return "\n".join(out) + "\n"


def main(what, source, target):
    text = Path(source).read_text()
    if what == "c":
        Path(target).write_text(freestanding(text))
        return
    folder = Path(target)
    (folder / "apple.s").write_text(elf(text))
    (folder / "signatures.c").write_text(
        "#include <stdio.h>\n#include <stdlib.h>\n"
        'void signature_failed(int n) { printf("signature %d: C got something else\\n", n); exit(1); }\n'
        f'__asm__(".include \\"tests/ffi/{folder.name}/apple.s\\"");\n'
    )


main(*sys.argv[1:])
