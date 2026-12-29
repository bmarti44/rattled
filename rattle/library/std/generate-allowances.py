#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""generate-allowances.py macos [--check RATTLE]: writes three files of targets/os/macos/std from those of the same name here.

With `--check` it writes nothing, and names those of that folder `rattle` that it would write differently.

`specs/Allows.antt`: a function of `std` may make on macOS what stands for the calls that it may make on Linux.
`proofs/Invariants.antt`: the list of invariants, with those of macOS's loops for those of Linux's part.
`proofs/System/Io/Filling.antt`: the proof of a read into a vector's room, with the step that makes the room smaller.
"""

import pathlib
import re
import sys

assert sys.argv[1] == "macos" and sys.argv[2:3] in ([], ["--check"])
CHECKS = len(sys.argv) > 2
RATTLE = pathlib.Path(sys.argv[3]) if CHECKS else pathlib.Path(__file__).resolve().parents[2]
STD = RATTLE / "library/std"

NEW_DESCRIPTOR = ["close", "fcntl_setfd"]

# What `os::macos::named` and macOS's own files call, for each of Linux's calls that macOS doesn't have so.
INSTEAD = {
    "accept4": ["accept", "ioctl_fionbio", *NEW_DESCRIPTOR],
    "chmod": ["fchmodat"],
    "chown": ["fchownat"],
    "connect": ["connect", "getsockopt_error", "poll"],
    "copy_file_range": [],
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
    "ppoll": ["poll"],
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
    "fs::control::copy_in_kernel": None,
    "fs::working::current_exe": ["getpid", "proc_pidpath"],
    "os::unix::process::impl-ChildExt-for-Child::kill_process_group": None,
    "os::unix::process::impl-ChildExt-for-Child::send_process_group_signal": None,
    "os::unix::process::impl-ChildExt-for-Child::send_signal": None,
    "process::child::impl-Child::kill": ["kill_sigkill", "waitpid"],
    "process::child::impl-Child::of": None,
    "process::child::impl-Child::send": None,
    "process::child::impl-Child::send_kill": None,
    "process::child::impl-Child::send_term": None,
    "process::child::impl-Child::signal_child": None,
    "process::child::impl-Child::signal_group": None,
    "process::child::impl-Child::wait_reading": None,
    "process::child::impl-Child::wait_timeout": ["close"],
    "process::child::has_something": None,
    "process::child::read_or_close": None,
    "process::child::read_waiting": None,
    "process::child::size_in": None,
    "process::child::time_left": None,
    "process::starting::start_child": None,
    "process::starting::try_path": ["start_process"],
    "process::starting::search": [
        "close",
        "fcntl_getpath",
        "fstatat",
        "openat",
        "start_process",
    ],
}

# A program with a relative path needs the working directory there, if a relative folder is set.
STARTS = [
    "process::starting::start",
    *(f"process::command::impl-Command::{it}" for it in ("output", "spawn", "status")),
]

# Functions that only macOS has. `named_calls` finds the others of `os::macos::named`.
MORE = {
    "fs::file::listing::impl-File::call_listing": ["getattrlistbulk"],
    "os::macos::named::close_both_on_exec": NEW_DESCRIPTOR,
    "os::macos::named::close_on_exec": ["fcntl_setfd"],
    "os::macos::named::outcome": ["getsockopt_error", "poll"],
    "process::starting::placed": ["close", "fcntl_getpath", "openat"],
}


# The invariants of loops that only Linux's files have, and those of macOS's in their place.
LOOPS = {"fs-directory-first_entry": "fs-file-listing-size_of_entries"}


# How the proof of a read into a vector's room differs there: how often each text is in it, and what stands there instead.
CAPPED = [
    (1, "Chosen use named\n", "Chosen use INT_MAX, asked, named\n"),
    (1, "Nat use suc, zero,", "Nat use min, suc, zero,"),
    (1, "from std.Bool use false, true\n", "from std.Bool use cond, false, true\n"),
    (
        1,
        "  as_count : (answer : ℤ)\n",  # noqa: RUF001
        """\
  -- What the smaller of the two is, as `asked` says it.
  least : (room : ℕ) → cond (ltb_ℤ (pos INT_MAX) (pos room)) (pos INT_MAX) (pos room) ≡ pos (min room INT_MAX)
  least room = grind

  as_asked : (room : ℕ)
      → let word = unsigned_word S.declarations.target in
        some (Value.int word (cond (ltb_ℤ (pos INT_MAX) (pos room)) (pos INT_MAX) (pos room)))
        ≡ some (a_usize (asked room))
  as_asked room = ap (λ it. some (Value.int (unsigned_word S.declarations.target) it)) (least room)

  as_count : (answer : ℤ)
""",  # noqa: RUF001
    ),
    (
        2,
        """\
          let size : ℕ = capacity - len
          let is_within : 0 < size × len + size ≤ capacity = grind only has_room
""",  # noqa: RUF001
        """\
          let room : ℕ = capacity - len
          let is_room : 0 < room × len + room ≤ capacity = grind only has_room
          let size : ℕ = asked room
          let is_within : 0 < size × len + size ≤ capacity = omega only is_room
""",  # noqa: RUF001
    ),
    (
        2,
        "          xs ← obtain",
        "          computing refl (as_asked room)\n          xs ← obtain",
    ),
    (1, "(size, it_reads file log", "(room, it_reads file log"),
    (2, "io = ((size, reads),", "io = ((room, reads),"),
]


def write(path, text):
    """Gives what is wrong, if it only checks."""
    said = f"-- `library/std/generate-allowances.py macos` wrote this file from `library/std/{path}`."
    file, text = (
        RATTLE / "targets/os/macos/std" / path,
        text.replace("\n\n", f"\n{said}\n\n", 1),
    )
    if not CHECKS:
        file.write_text(text)
    elif file.read_text() != text:
        return f"{file.relative_to(RATTLE.parent)}: run rattle/library/std/generate-allowances.py macos, which writes it"


def named_calls():
    """What each function of `os::macos::named` may call that has the name of one of Linux's calls."""
    text = (RATTLE / "targets/os/macos/std/src/os/macos/named.rt").read_text()
    names = re.findall(r"^pub\(crate\) fn (\w+)", text, re.MULTILINE)
    calls = {f"os::macos::named::{name}": INSTEAD.get(name, [name]) for name in names}
    return {path: named for path, named in calls.items() if named}


def main():
    shapes = (RATTLE / "logic/macos/signatures/src/Shapes.antt").read_text()
    known = set(re.findall(r'^\s*\(?"(\w+)"', shapes, re.MULTILINE)) | {"start_process"}

    def line(path, calls):
        assert known.issuperset(calls), (path, set(calls) - known)
        listed = ", ".join(f'"{call}"' for call in sorted(calls))
        return f'  ("{path}", calls_named [ {listed} ]),\n'

    def entry(found):
        path, names = found[1], re.findall(r'"(\w+)"', found[2])
        calls = OWN.get(path) or {call for name in names for call in INSTEAD.get(name, [name])}
        if path in STARTS:
            calls.add("fcntl_getpath")
        if path in OWN and not OWN[path]:
            return ""
        return line(path, calls)

    text = (STD / "specs/Allows.antt").read_text()
    entries = text.count("calls_named [")
    text, count = re.subn(r'  \("([^"]+)", calls_named \[([^\]]*)\]\),\n', entry, text)
    assert count == entries
    # Both systems give the loader's suffix as a string literal.
    text = text.replace('"os::linux::numbers::DLL_SUFFIX"', '"os::macos::numbers::DLL_SUFFIX"')
    # macOS's `thread::parallelism` has only the function with a line of its own.
    text = re.sub(r'  \("(?:os::linux::|thread::parallelism").*\n', "", text)
    more = '  ("os::macos::named", no_more),\n'
    more += "".join(line(*it) for it in sorted((named_calls() | MORE).items()))
    text = text.replace("allowances = [\n", "allowances = [\n" + more, 1)
    wrong = [write("specs/Allows.antt", text)]

    text = (STD / "proofs/Invariants.antt").read_text()
    for name, own in LOOPS.items():
        assert text.count(f" {name},") == 1, name
        text = text.replace(f" {name},", f" {own},")
    wrong.append(write("proofs/Invariants.antt", text))

    path = "proofs/System/Io/Filling.antt"
    text = (STD / path).read_text()
    for count, old, new in CAPPED:
        assert text.count(old) == count, old
        text = text.replace(old, new)
    wrong.append(write(path, text))
    return "\n".join(filter(None, wrong)) or None


sys.exit(main())
