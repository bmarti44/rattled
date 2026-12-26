#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""generate-allowances.py macos: writes targets/os/macos/std/specs/Allows.antt from specs/Allows.antt.

A function of `std` may make on macOS what stands for the calls that it may make on Linux.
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


def main():
    [system] = sys.argv[1:]
    assert system == "macos"
    shapes = (RATTLE / "logic/macos/signatures/src/Shapes.antt").read_text()
    known = set(re.findall(r'^\s*\(?"(\w+)"', shapes, re.MULTILINE)) | {"start_process"}

    def entry(found):
        path, names = found[1], re.findall(r'"(\w+)"', found[2])
        calls = OWN.get(path) or {call for name in names for call in INSTEAD.get(name, [name])}
        if path in OWN and not OWN[path]:
            return ""
        assert known.issuperset(calls), (path, set(calls) - known)
        listed = ", ".join(f'"{call}"' for call in sorted(calls))
        return f'  ("{path}", calls_named [ {listed} ]),\n'

    text = (STD / "specs/Allows.antt").read_text()
    entries = text.count("calls_named [")
    text, count = re.subn(r'  \("([^"]+)", calls_named \[([^\]]*)\]\),\n', entry, text)
    assert count == entries
    text = re.sub(r'  \("os::linux::.*\n', "", text)
    text = text.replace(
        "\n\n",
        "\n-- `library/std/generate-allowances.py macos` wrote this file from `library/std/specs/Allows.antt`.\n\n",
        1,
    )
    (RATTLE / "targets/os/macos/std/specs/Allows.antt").write_text(text)


main()
