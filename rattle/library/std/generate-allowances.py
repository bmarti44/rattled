#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""generate-allowances.py macos: writes two files of targets/os/macos/std from those of the same name here.

`specs/Allows.antt`: a function of `std` may make on macOS what stands for the calls that it may make on Linux.
`proofs/Invariants.antt`: the list of invariants, without those of a loop that only Linux's part has.
"""

import pathlib
import re
import sys

STD = pathlib.Path(__file__).resolve().parent
RATTLE = STD.parent.parent

NEW_DESCRIPTOR = ["close", "fcntl_setfd"]

# What `os::macos::named` and macOS's own files call, for each of Linux's calls that macOS doesn't have so.
INSTEAD = {
    "accept4": ["accept", "ioctl_fionbio", *NEW_DESCRIPTOR],
    "chmod": ["fchmodat"],
    "chown": ["fchownat"],
    "connect": ["connect", "getsockopt_error", "poll"],
    "copy_file_range": ["fcopyfile_data", "fstat", "lseek"],
    "fdatasync": ["fcntl_fullfsync"],
    "fsync": ["fcntl_fullfsync"],
    "getcwd": ["close", "fcntl_getpath", "openat"],
    "getdents64": ["getattrlistbulk"],
    "getrandom": ["getentropy"],
    "ioctl_tcgets": ["ioctl_tiocgeta"],
    "lchown": ["fchownat"],
    "lstat": ["fstatat"],
    "mkdir": ["mkdirat"],
    "newfstatat": ["fstatat"],
    "pidfd_open": [],
    "pidfd_send_signal_kill": ["kill_sigkill"],
    "pipe2": ["pipe", *NEW_DESCRIPTOR],
    "pread64": ["pread"],
    "pwrite64": ["pwrite"],
    "readlink": ["readlinkat"],
    "recvfrom_no_address": ["recvfrom"],
    "renameat2": ["renameat"],
    "rmdir": ["unlinkat"],
    "sched_getaffinity": ["sysconf"],
    "socket": ["socket", *NEW_DESCRIPTOR],
    "socketpair": ["socketpair", *NEW_DESCRIPTOR],
    "statx": ["fstatat"],
    "symlink": ["symlinkat"],
    "utimensat": ["futimens"],
    "waitid": ["waitpid"],
}

# Functions that work otherwise there. Those with `None` aren't there, or call nothing.
OWN = {
    "fs::working::current_exe": ["getpid", "proc_pidpath"],
    "process::child::impl-Child::kill": ["kill_sigkill", "waitpid"],
    "process::child::impl-Child::of": None,
    "process::starting::start_child": None,
    "process::starting::try_path": ["start_process"],
    "process::starting::search": ["fstatat", "start_process"],
}

# Functions that only macOS has. `named_calls` finds the others of `os::macos::named`.
MORE = {
    "fs::file::listing::impl-File::call_listing": ["getattrlistbulk"],
    "os::macos::named::close_both_on_exec": NEW_DESCRIPTOR,
    "os::macos::named::close_on_exec": ["fcntl_setfd"],
    "os::macos::named::is_regular": ["fstat"],
    "os::macos::named::outcome": ["getsockopt_error", "poll"],
}


# The invariants of loops that macOS's files don't have.
LOOPS_OF_LINUX = ["fs-directory-first_entry"]


def write(path, text):
    said = f"-- `library/std/generate-allowances.py macos` wrote this file from `library/std/{path}`."
    (RATTLE / "targets/os/macos/std" / path).write_text(text.replace("\n\n", f"\n{said}\n\n", 1))


def named_calls():
    """What each function of `os::macos::named` may call that has the name of one of Linux's calls."""
    text = (RATTLE / "targets/os/macos/std/src/os/macos/named.rt").read_text()
    names = re.findall(r"^pub\(crate\) fn (\w+)", text, re.MULTILINE)
    return {f"os::macos::named::{name}": INSTEAD.get(name, [name]) for name in names}


def main():
    [system] = sys.argv[1:]
    assert system == "macos"
    shapes = (RATTLE / "logic/macos/signatures/src/Shapes.antt").read_text()
    known = set(re.findall(r'^\s*\(?"(\w+)"', shapes, re.MULTILINE)) | {"start_process"}

    def line(path, calls):
        assert known.issuperset(calls), (path, set(calls) - known)
        listed = ", ".join(f'"{call}"' for call in sorted(calls))
        return f'  ("{path}", calls_named [ {listed} ]),\n'

    def entry(found):
        path, names = found[1], re.findall(r'"(\w+)"', found[2])
        calls = OWN.get(path) or {call for name in names for call in INSTEAD.get(name, [name])}
        if path in OWN and not OWN[path]:
            return ""
        return line(path, calls)

    text = (STD / "specs/Allows.antt").read_text()
    entries = text.count("calls_named [")
    text, count = re.subn(r'  \("([^"]+)", calls_named \[([^\]]*)\]\),\n', entry, text)
    assert count == entries
    # macOS's `thread::parallelism` has only the function with a line of its own.
    text = re.sub(r'  \("(?:os::linux::|thread::parallelism").*\n', "", text)
    more = '  ("os::macos::named", no_more),\n'
    more += "".join(line(*it) for it in sorted((named_calls() | MORE).items()))
    text = text.replace("allowances = [\n", "allowances = [\n" + more, 1)
    write("specs/Allows.antt", text)

    text = (STD / "proofs/Invariants.antt").read_text()
    for name in LOOPS_OF_LINUX:
        assert text.count(f" {name},") == 1, name
        text = text.replace(f" {name},", "")
    write("proofs/Invariants.antt", text)


main()
