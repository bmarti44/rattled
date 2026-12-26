#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""variadic.py [--check]: writes variadic.txt, the functions of libSystem that Apple's headers declare with `...`.

On macOS for arm64, what stands for `...` goes on the stack, and all else in registers. So a call of one of these that
is made as other calls are passes nothing that the function finds. Each line has a function's name and how many
arguments come before its `...`. A name with a `$` is another version of the same function in libSystem.

It needs a Mac with Apple's tools, and reads each header by itself with clang. Some are for C++ or lack a file, so the
script also searches the text of all. A function that no header declares isn't in the list.

With --check it writes nothing, and fails if this SDK has a function that the file lacks or has with another count.
"""

import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

LIST = Path(__file__).with_name("variadic.txt")
TARGET = "arm64-apple-macos15.0"
CLANG = ["xcrun", "clang", "-target", TARGET, "-x", "c", "-std=gnu17", "-fblocks", "-w", "-ferror-limit=0"]
CLANG += ["-D_XOPEN_SOURCE=700", "-D_DARWIN_C_SOURCE"]  # without the first, ucontext.h declares nothing
# These need more than C.
SKIPPED = ("c++/", "swift/", "module.modulemap")
# A header that is only for others to include may lack a type without these.
FIRST = ["stdarg.h", "stddef.h", "stdint.h", "stdio.h", "sys/types.h", "sys/cdefs.h"]
DECLARED = re.compile(r"^\S*FunctionDecl 0x\S+ .*? (\w+) (?:'[^']*':)?'([^':]*)'(?!:)")
LABEL = re.compile(r'AsmLabelAttr 0x\S+ .*"([^"]+)"')
NOT_CODE = re.compile(r"/\*.*?\*/|//[^\n]*|^[ \t]*#(?:\\\n|[^\n])*", re.DOTALL | re.MULTILINE)
WRITTEN = re.compile(r"\b(\w+)\s*\(([^;{}()]*(?:\([^;{}()]*\)[^;{}()]*)*),\s*\.\.\.\s*\)")


def sdk():
    return Path(subprocess.run(["xcrun", "--show-sdk-path"], check=True, capture_output=True, text=True).stdout.strip())


def exported(root):
    """The names that libSystem and the libraries that it passes on have for arm64, without C's underscore."""
    text = (root / "usr/lib/libSystem.B.tbd").read_text()
    found = set()
    for part in re.split(r"\n\s*- targets:", text):
        targets, _, rest = part.partition("]")
        if "arm64-macos" in targets or "arm64e-macos" in targets:
            for listed in re.findall(r"symbols:\s*\[(.*?)\]", rest, re.DOTALL):
                found |= {name.strip(" '\"\n") for name in listed.split(",")}
    return {name[1:] for name in found if name.startswith("_")}


def fixed(kind):
    """How many arguments a function's type has before its `...`, or None if it has none."""
    kind = re.sub(r"( __attribute__\(\([^ ]*\)\))+$", "", kind)
    if "(" not in kind:
        return None  # it is declared by the name of its type
    depth, parts = 0, [""]
    inner = kind[kind.index("(") + 1 : kind.rindex(")")]
    for letter in inner:
        depth += (letter in "([{") - (letter in ")]}")
        if letter == "," and depth == 0:
            parts.append("")
        else:
            parts[-1] += letter
    return len(parts) - 1 if parts[-1].strip() == "..." else None


def declared(root, header):
    """The functions with `...` that a header and those below it declare, by the name that the linker sees, up to a `$`."""
    includes = [word for name in FIRST for word in ("-include", name)]
    command = [*CLANG, "-isysroot", str(root), "-fsyntax-only", "-Xclang", "-ast-dump", "-fno-color-diagnostics", *includes]
    answer = subprocess.run([*command, str(header)], capture_output=True, text=True, errors="replace")
    found, last = {}, None
    for line in answer.stdout.splitlines():
        plain = line.lstrip("|`- ")
        if match := DECLARED.match(plain):
            count = fixed(match[2])
            last = None if count is None else match[1]
            if last:
                found[last] = (match[1], count)
        elif (match := LABEL.search(plain)) and last:
            found[last] = (match[1].lstrip("\x01").removeprefix("_").partition("$")[0], found[last][1])
        elif re.match(r"\w+Decl ", plain) and not plain.startswith("ParmVarDecl"):
            last = None
    return set(found.values()), answer.returncode


def written(header):
    """The names that a header's text declares with `...`, for a header that clang can't read whole."""
    return {name for name, _ in WRITTEN.findall(NOT_CODE.sub(" ", header.read_text(errors="replace")))}


def main():
    root = sdk()
    names = exported(root)
    folder = root / "usr/include"
    headers = [it for it in sorted(folder.rglob("*.h")) if not str(it.relative_to(folder)).startswith(SKIPPED)]
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda it: declared(root, it), headers))
    counts = {}
    for found, _ in answers:
        for name, count in found:
            counts.setdefault(name, set()).add(count)
    versions = {name: counts[plain] for name in names if (plain := name.partition("$")[0]) in counts}
    unsure = {name: sorted(it) for name, it in versions.items() if len(it) > 1}
    assert not unsure, unsure
    lines = [f"{name} {min(versions[name])}\n" for name in sorted(versions)]
    unread = sum(status != 0 for _, status in answers)
    print(f"{len(headers)} headers, {unread} of them not whole; {len(names)} names in libSystem; {len(lines)} with `...`")
    unknown = {name for it in headers for name in written(it)} & names - set(versions)
    assert not unknown, f"clang didn't see that these take `...`: {sorted(unknown)}"
    if sys.argv[1:] == ["--check"]:
        missing = sorted(set(lines) - set(LIST.read_text().splitlines(keepends=True)))
        print("".join(missing), end="")
        sys.exit(1 if missing else 0)
    LIST.write_text("".join(lines))


main()
