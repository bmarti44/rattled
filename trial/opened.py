#!/usr/bin/env python3
"""A trial. opened.py CALLS: which files the traced compiler calls opened, and which of these a kept call's name wouldn't cover.

The name is to cover the command line with each library and folder on it, the sources that the compiler lists, the toolchain, and the
packages of the C compiler, the linker and the C library.
"""

import collections
import json
import os
import re
import subprocess
import sys
from pathlib import Path

OPENED = re.compile(r'(?:open|openat|openat2|creat)\((.*)\) = (-?\d+)(?:<(.*?)>)?(?: (E\w+))?')
PACKAGES = ("binutils", "gcc-1", "libc6", "libgcc-")  # as system() in tools/ci/kept_antt.py asks for them
kinds, others, failed, programs, system, packages = (collections.Counter() for _ in range(6))
calls = traced = 0


def whole(lines):
    """While one thread waits in a call, strace may write another's, and cuts the line in two."""
    begun = {}
    for line in lines:
        pid = line.split(" ", 1)[0]
        if line.endswith("<unfinished ...>"):
            begun[pid] = line.removesuffix("<unfinished ...>").rstrip()
        elif found := re.search(r"<\.\.\. \w+ resumed>\s*", line):
            yield begun.pop(pid, "") + line[found.end() :]
        else:
            yield line


def sources(call, files):
    """What the compiler itself lists."""
    found = set()
    for file in files:
        for line in Path(file).read_text().splitlines():
            if line.endswith(":") and not line.startswith("#"):
                found.add(os.path.realpath(os.path.join(call["cwd"], line[:-1].replace("\\ ", " "))))
    return found


toolchain = os.path.realpath(subprocess.run(["rustc", "--print", "sysroot"], capture_output=True, text=True, check=True).stdout.strip())
for file in sorted(Path(sys.argv[1]).glob("*.json")):
    call = json.loads(file.read_text())
    argv, trace = call["argv"], file.with_suffix(".trace")
    if "--crate-name" not in argv:
        continue
    calls += 1
    if not trace.is_file():
        continue
    traced += 1
    values = {k: [argv[i + 1] for i, it in enumerate(argv[:-1]) if it == k] for k in ("--extern", "-L", "--out-dir", "--crate-name", "-C")}
    real = lambda path: os.path.realpath(os.path.join(call["cwd"], path))  # noqa: E731
    given = {real(it.partition("=")[2]) for it in values["--extern"] if "=" in it}
    folders = [real(it.rpartition("=")[2]) for it in values["-L"]]
    out = real(values["--out-dir"][0]) if values["--out-dir"] else "/nowhere"
    extra = next((it.partition("=")[2] for it in values["-C"] if it.startswith("extra-filename=")), "")
    stem = values["--crate-name"][0] + extra
    ours = [f for f in Path(out).glob("*.d") if f.name == stem + ".d"] if extra else list(Path(out).glob("*.d"))
    listed = sources(call, ours)
    for line in whole(trace.read_text(errors="replace").splitlines()):
        if "execve(" in line and line.rstrip().endswith("= 0"):
            programs[line.split('execve("')[1].split('"')[0] if 'execve("' in line else line] += 1
        if not (match := OPENED.search(line)):
            continue
        words, status, path, _ = match.groups()
        if status == "-1":
            named = re.search(r'"(.*?)"', words)
            failed[os.path.dirname(os.path.normpath(os.path.join(call["cwd"], named[1]))) if named else "?"] += 1
            continue
        path = (path or "?").removesuffix(" (deleted)")
        if "O_WRONLY" in words or "O_CREAT" in words and "O_EXCL" in words:
            kind = "written"
        elif path.startswith(toolchain + "/") or path == toolchain:
            kind = "the toolchain"
        elif path in given:
            kind = "--extern"
        elif path in listed:
            kind = "sources that the compiler lists"
        elif path == out or path.startswith(out + "/"):
            kind = "its own folder"
        elif any(path == it or path.startswith(it + "/") for it in folders):
            kind = "folders of -L"
        elif re.match(r"/tmp/(rustc|cc|collect)\w*", path):
            kind = "its own temporary files"
        elif re.match(r"/(usr|lib|lib64|etc|bin)(/|$)", path):
            kind = "the system"
            system[path] += 1
        else:
            kind = "others"
            others[re.sub(r"\b\d{2,}\b", "N", path)] += 1
        kinds[kind] += 1

print(f"{traced} of {calls} calls traced")
print("files opened, by kind:", dict(kinds.most_common()))
print("programs started:", dict(programs.most_common(20)))
for path, count in system.items():
    asked = subprocess.run(["dpkg", "-S", path], capture_output=True, text=True)
    if asked.returncode and path.startswith("/usr/lib"):  # a package can name it without /usr
        asked = subprocess.run(["dpkg", "-S", path.removeprefix("/usr")], capture_output=True, text=True)
    packages[asked.stdout.split(":")[0] if not asked.returncode else f"no package: {path}"] += count
print("packages of the system's files:")
for package, count in packages.most_common():
    print(f"  {count:7} {package}{'' if package.startswith(PACKAGES) else '    <- not in the name'}")
print(f"{len(others)} other files, which the name wouldn't cover:")
for path, count in others.most_common(60):
    print(f"  {count:7} {path}")
print("folders where a file was looked for and wasn't there:")
for path, count in failed.most_common(25):
    print(f"  {count:7} {path}")
if traced < int(os.environ.get("TRIAL_LEAST", "100")):
    sys.exit("::error::fewer than 100 calls were traced, so this says nothing")
