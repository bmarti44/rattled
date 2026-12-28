#!/usr/bin/python3
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: written again in functions. It looks at each region and each byte of the image, and takes
# the names of the runtime's own functions from the model. It runs only on GitHub's Macs.
"""start.py FILE: starts an executable that the compiler or its writer wrote, under lldb, and compares the process at its
entry with `Starts` in `../src/Loading.antt`. It does so with several lists of arguments and environments.

It reads the file by the same rules as `executable_of` there, written again here. AnTT can't evaluate that over a file of
200 KB, so only a reader can compare the two. What this checks is macOS: the slide, each segment's place and rights, that
nothing is mapped below the image, that each slot holds the address of the function that its name binds, the arguments, the
environment, the stack and SP. It runs with addresses chosen at random, as programs do.

Without lldb, it also finds the longest arguments and environment with which macOS starts the program, and has `above.c`
say where such lists lie.
"""

import ctypes
import errno
import os
import re
import resource
import subprocess
import sys
import tempfile
from pathlib import Path

if os.environ.get("GITHUB_ACTIONS") != "true":
    sys.exit("error: this tests macOS itself with code from a port, so it runs only on GitHub's Macs, by the workflow macos.yml")

# This module works only with Apple's own Python, which is the one named above.
sys.path.insert(0, subprocess.run(["lldb", "-P"], capture_output=True, text=True, check=True).stdout.strip())
import lldb

PAGE = 16384
BASE = 2**32
IMAGE_LIMIT = 0x1_7000_0000
MOST_STRINGS = 2**20
# The segments after `__PAGEZERO`: name, rights, flags.
KINDS = [
    ("__TEXT", 5, 0),
    ("__RATTLE_CONST", 1, 0),
    ("__RATTLE_TEXT", 5, 0),
    ("__RATTLE_DATA", 3, 0),
    ("__DATA_CONST", 3, 0x10),
    ("__LINKEDIT", 1, 0),
]
# The arguments after the program's path, and the environment.
LISTS = [
    ([], []),
    (["one", "two words", ""], ["A=1", "LONGER=" + "x" * 300]),
    ([""], ["EMPTY="]),
    (["ü" * 7] * 40, []),
    (["x" * 1000] * 3, [f"V{i}=" + "y" * i for i in range(40)]),
]
HERE = Path(__file__).resolve().parent
failures = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failures.append(what)


class Executable:
    """The file, as `executable_of` reads it."""

    def __init__(self, path):
        self.data = path.read_bytes()
        assert self.words(0, 4) == [0xFEEDFACF, 0x0100000C, 0, 2] and self.u(24, 4) == 0x200085, "the header"
        segments, entries, fixups, libraries, loaders = [], [], [], [], []
        at = 32
        for _ in range(self.u(16, 4)):
            kind, size = self.words(at, 2)
            assert size >= 8 and size % 8 == 0, "a command's size"
            if kind == 0x19:
                segments.append(self.segment(at, size))
            elif kind == 0x80000034:
                assert size == 16
                fixups.append(self.words(at + 8, 2))
            elif kind == 0x80000028:
                assert size == 24 and self.u(at + 16, 8) == 0, "an entry that asks for no stack of its own"
                entries.append(self.u(at + 8, 8))
            elif kind == 0xC:
                assert self.words(at, 6) == [0xC, 56, 24, 2, 88539136, 65536], "libSystem's command"
                libraries.append(self.name(at + 24, size - 24))
            elif kind == 0xE:  # The path ends with its zero inside the command.
                loaders.append(self.name(at + self.u(at + 8, 4), size - self.u(at + 8, 4)))
            elif kind == 0x32:
                assert self.words(at, 6) == [0x32, 24, 1, 983040, 983040, 0], "for macOS 15.0"
            else:
                assert kind in (2, 0xB, 0x1B, 0x1D), f"command {kind:#x}"
            at += size
        assert at == 32 + self.u(20, 4) <= PAGE, "the commands' size"
        assert len(entries) == 1 and len(fixups) == 1 and libraries == [b"/usr/lib/libSystem.B.dylib"], "one of each"
        assert loaders == [b"/usr/lib/dyld"], "one loader"
        self.entry = entries[0]
        nothing, *self.mapped = segments
        assert nothing == self.kind("__PAGEZERO", 0, 0) | {"address": 0, "size": BASE, "offset": 0, "stored": 0}
        assert len(self.mapped) == len(KINDS), "seven segments"
        address, offset = BASE, 0
        for it, kind in zip(self.mapped, KINDS):
            assert it == it | self.kind(*kind) | {"address": address, "offset": offset}, "each where the last one ends"
            assert offset % PAGE == it["size"] % PAGE == 0 and it["stored"] <= it["size"] > 0, "whole pages"
            address, offset = address + it["size"], offset + it["stored"]
        assert address <= IMAGE_LIMIT and offset == len(self.data), "the end"
        self.end = address
        text, table, link = self.mapped[0], self.mapped[4], self.mapped[5]
        assert all(size == PAGE for it in (text, table) for size in (it["size"], it["stored"])), "one page each"
        self.binds = list(self.read_binds(table, link, *fixups[0]))

    @staticmethod
    def kind(name, rights, flags):
        return {"name": name, "rights": rights, "flags": flags}

    def u(self, at, size):
        return int.from_bytes(self.data[at : at + size], "little")

    def words(self, at, count):
        return [self.u(at + 4 * i, 4) for i in range(count)]

    def name(self, at, room):
        end = self.data.find(b"\0", at, at + room)
        assert end >= 0, "a name without its end"
        return self.data[at:end]

    def segment(self, at, size):
        assert size == 72 and self.u(at + 64, 4) == 0 and self.u(at + 56, 4) == self.u(at + 60, 4), "a segment"
        fields = {"address": 24, "size": 32, "offset": 40, "stored": 48}
        name = self.data[at + 8 : at + 24].rstrip(b"\0").decode()
        return self.kind(name, self.u(at + 60, 4), self.u(at + 68, 4)) | {it: self.u(at + place, 8) for it, place in fields.items()}

    def read_binds(self, table, link, at, size):
        """Each slot's distance from the base, and the name that it is bound to."""
        count = self.u(at + 16, 4)
        names, place = 88 + 4 * count, table["address"] - BASE
        assert link["offset"] <= at and at + size <= link["offset"] + link["stored"] and names <= size, "the fixups' place"
        assert 0 < 8 * count <= PAGE, "the slots, in the table"
        assert self.words(at, 7) == [0, 32, 88, names, count, 1, 0], "the fixups' header"
        assert self.words(at + 32, 14) == [7, 0, 0, 0, 0, 0, 32, 0, 24, PAGE + 6 * 2**16, place, 0, 0, 1], "the starts"
        for k in range(count):
            step = 2 if k + 1 < count else 0
            assert self.u(table["offset"] + 8 * k, 8) == 2**63 + step * 2**51 + k, "a bind"
            library, name = self.u(at + 88 + 4 * k, 4) % 512, names + self.u(at + 88 + 4 * k, 4) // 512
            assert library == 1, "of libSystem"
            yield place + 8 * k, self.name(at + name, min(4096, size - name)).decode()


class Started:
    """The process, stopped at its entry."""

    def __init__(self, path, executable, arguments, environment):
        debugger = lldb.SBDebugger.Create()
        debugger.SetAsync(False)
        debugger.HandleCommand("settings set target.disable-aslr false")
        self.target = debugger.CreateTarget(str(path))
        self.target.BreakpointCreateBySBAddress(self.target.ResolveFileAddress(BASE + executable.entry))
        info = lldb.SBLaunchInfo(arguments[1:])
        info.SetEnvironmentEntries(environment, False)
        info.SetLaunchFlags(info.GetLaunchFlags() & ~lldb.eLaunchFlagDisableASLR)
        error = lldb.SBError()
        self.process = self.target.Launch(info, error)
        assert error.Success(), error
        assert self.process.GetState() == lldb.eStateStopped, "it stops at the entry"
        self.frame = self.process.GetSelectedThread().GetFrameAtIndex(0)

    def register(self, name):
        return self.frame.FindRegister(name).GetValueAsUnsigned()

    def read(self, address, size):
        error = lldb.SBError()
        found = self.process.ReadMemory(address, size, error)
        assert error.Success(), f"{address:#x} can't be read: {error}"
        return found

    def word(self, address):
        return int.from_bytes(self.read(address, 8), "little")

    def region(self, address):
        found = lldb.SBMemoryRegionInfo()
        self.process.GetMemoryRegionInfo(address, found)
        return found

    def rights(self, start, end):
        """The rights of each region from `start` to `end`."""
        found = set()
        while start < end:
            it = self.region(start)
            found.add(it.IsMapped() and (it.IsReadable(), it.IsWritable(), it.IsExecutable()))
            assert start < it.GetRegionEnd(), "regions go on"
            start = it.GetRegionEnd()
        return found

    def strings(self, at):
        while pointer := self.word(at):
            text = bytearray()
            while (byte := self.read(pointer + len(text), 1)) != b"\0":
                text += byte
            yield text.decode()
            at += 8

    def symbol(self, address):
        return self.target.ResolveLoadAddress(address)

    def module(self, address):
        return self.symbol(address).GetModule().GetFileSpec().GetFilename() or ""

    def call(self, function, result="unsigned long", takes="void", *arguments):
        given = ", ".join(f"({takes}){it}" for it in arguments)
        value = self.frame.EvaluateExpression(f"(unsigned long)(({result}(*)({takes})){function})({given})")
        assert value.GetError().Success(), f"{function} can't be called at the entry: {value.GetError()}"
        return value.GetValueAsUnsigned()


def names_of_the_model():
    rows = (HERE / "../../../../../logic/macos/calls/src/Calls.antt").read_text()
    own = set(re.findall(r'"([^"]+)", Own\.', (HERE / "../src/Loading.antt").read_text()))
    assert len(own) >= 20 and "write$NOCANCEL" in own, "the model's list of the runtime's own functions"
    # The table also has rows that share a function, whose names libSystem doesn't have.
    return own, set(re.findall(r'"(\w+)"', rows))


def check_names():
    """`BindsAll` can hold only if no two names of the model's have one address."""
    system, at = ctypes.CDLL("/usr/lib/libSystem.B.dylib"), {}
    own, rows = names_of_the_model()
    for name in sorted(own | rows):
        if name in own or hasattr(system, name):
            at.setdefault(ctypes.cast(getattr(system, name), ctypes.c_void_p).value, []).append(name)
    shared = [names for names in at.values() if len(names) > 1]
    check(not shared and len(at) > 80, f"each of the model's {len(at)} functions has an address of its own {shared or ''}")


def check_image(file, it, slide):
    check(slide % PAGE == 0, f"PC is the entry, at a slide of {slide:#x} in whole pages")
    check(slide != 0, "the slide isn't 0, so addresses are chosen at random")
    for s in file.mapped:
        start = s["address"] + slide
        want = (bool(s["rights"] & 1), bool(s["rights"] & 2) and not s["flags"] & 0x10, bool(s["rights"] & 4))
        found = it.rights(start, start + s["size"])
        check(found == {want}, f"all of {s['name']} has the rights {want}, and has {found}")
        want = bytearray(file.data[s["offset"] : s["offset"] + s["stored"]]) + bytes(s["size"] - s["stored"])
        found = bytearray(it.read(start, s["size"]))
        slots = [slot + BASE - s["address"] for slot, _ in file.binds]
        for slot in slots:  # `check_binds` looks at these.
            if 0 <= slot < s["size"]:
                want[slot : slot + 8] = found[slot : slot + 8]
        check(found == want, f"{s['name']} holds the file's {s['stored']} bytes, then {s['size'] - s['stored']} zeros")
    below = it.rights(0, BASE + slide)
    check(not any(any(rights or ()) for rights in below), "nothing below the image may be read, written or run")


def check_binds(file, it, slide, path):
    own, rows = names_of_the_model()
    for slot, name in file.binds:
        check(name[0] == "_" and name[1:] in own | rows, f"{name} names a function of the model's")
        function = it.word(BASE + slide + slot)
        check(it.module(function) != path.name, f"{name}'s slot holds an address outside the image, in {it.module(function)}")
        # A function may have other names at its address, such as `__sendto` for `sendto`.
        found = [each.GetSymbol().GetStartAddress().GetLoadAddress(it.target) for each in it.target.FindSymbols(name[1:])]
        called = it.symbol(function).GetSymbol().GetName()
        check(function in found, f"{name}'s slot holds the address of {name[1:]}, which lldb calls {called}")


def check_strings(it, arguments, environment):
    check(it.register("x0") % 2**32 == len(arguments), f"X0 is the number of arguments, {it.register('x0')}")
    check(list(it.strings(it.register("x1"))) == arguments, "X1 lists the arguments")
    # lldb hands over the environment in an order of its own, and adds one entry.
    listed = sorted(it.strings(it.register("x2")))
    check(listed == sorted([*environment, "OS_ACTIVITY_DT_MODE=enable"]), "X2 lists the environment, and lldb's own entry")
    sp = it.register("sp")
    for name, at in (("arguments", it.register("x1")), ("environment", it.register("x2"))):
        strings = list(it.strings(at))
        places = [(it.word(at + 8 * i), len(string.encode()) + 1) for i, string in enumerate(strings)]
        places.append((at, 8 * (len(strings) + 1)))
        low, high = min(start for start, _ in places), max(start + size for start, size in places)
        check(sp <= low and high < 2**47, f"the {name} lie from {low:#x} to {high:#x}, above SP at {sp:#x} (`IsAbove`)")


def check_stack(file, it, slide):
    sp, start, end = it.register("sp"), BASE + slide, file.end + slide
    stack = it.region(sp)
    top, bottom = stack.GetRegionEnd(), stack.GetRegionBase()
    check(sp % 16 == 0, "SP is a multiple of 16")
    check(stack.IsReadable() and stack.IsWritable(), f"the stack, {bottom:#x} to {top:#x}, may be read and written")
    check(top % PAGE == bottom % PAGE == 0 and bottom < sp < top < 2**47, "it is whole pages below 2^47, and SP is in it")
    check(bottom + 65536 <= sp, f"it has 65536 bytes below SP (`stack_deep`): {sp - bottom}")
    check(not it.region(bottom - 1).IsReadable(), "nothing readable is just below it")
    check(end <= bottom or top <= start, "it is apart from the image")
    soft, hard = resource.getrlimit(resource.RLIMIT_STACK)
    check(top - bottom == -(-soft // PAGE) * PAGE, f"its size is the soft RLIMIT_STACK, {soft}, in whole pages")
    check(soft < 2**64 and hard < 2**64, "both limits are words")
    me = it.call("pthread_self", "void*")
    check(it.call("pthread_get_stackaddr_np", "void*", "void*", me) == top, "pthread gives its end")
    check(it.call("pthread_get_stacksize_np", "unsigned long", "void*", me) == top - bottom, "and its size")
    check(it.call("pthread_self", "void*") == me, "pthread_self gives the same again")
    errno = it.call("__error", "int*")
    check(errno % 4 == 0 and errno + 4 <= 2**47, f"errno, at {errno:#x}, is at a multiple of 4 and below 2^47")
    check(not start <= errno < end and not bottom <= errno < top, "it is in neither the image nor the stack")
    check(it.module(errno) not in ("", file.name), f"it is in a module of the system's, {it.module(errno)}")
    lr = it.register("lr")
    check(not start <= lr < end and it.module(lr) != "", f"X30 leads back to {it.module(lr)}")


def strings_size(strings):
    return sum(len(it) + 1 + 8 for it in strings)


def starts_with(path, arguments, environment):
    """Whether macOS starts the program with these. What it does then doesn't matter."""
    try:
        subprocess.run(arguments, executable=path, env=environment, capture_output=True, timeout=60)
    except OSError as error:
        assert error.errno == errno.E2BIG, error
        return False
    return True


def check_above(program, shape, arguments, environment):
    """`IsAbove`, by a program in C, since lldb would take minutes to read lists as long as these."""
    ran = subprocess.run(arguments, executable=program, env=environment, capture_output=True, text=True, timeout=60)
    check(ran.returncode == 0, f"{shape}: the lists and strings lie from {ran.stdout or ran}")


def check_most_strings(path, above):
    """`strings_fit`: macOS takes lists up to about the bound, and none above it. `IsAbove`: wherever they end, SP is below."""
    shapes = {
        "one long argument": lambda n: (["p", "x" * n], {}),
        "arguments of one byte": lambda n: (["p"] + ["x"] * (n // 10), {}),
        "empty arguments": lambda n: ([""] * (n // 9 + 1), {}),
        "one long variable": lambda n: (["p"], {"A": "x" * n}),
        "short variables": lambda n: (["p"], {f"{i:06}": "" for i in range(n // 16)}),
        "both": lambda n: (["p"] + ["x" * 91] * (n // 200), {f"{i:06}": "x" * 84 for i in range(n // 200)}),
    }
    for shape, lists in shapes.items():
        taken, refused = 0, 2 * MOST_STRINGS
        check(starts_with(path, *lists(taken)) and not starts_with(path, *lists(refused)), f"{shape}: there is a limit")
        while refused - taken > 1:
            middle = (taken + refused) // 2
            if starts_with(path, *lists(middle)):
                taken = middle
            else:
                refused = middle
        arguments, environment = lists(taken)
        most = strings_size(arguments) + strings_size(f"{name}={value}" for name, value in environment.items())
        check(MOST_STRINGS - PAGE < most <= MOST_STRINGS, f"{shape}: macOS takes at most {most} bytes, of {MOST_STRINGS}")
        check_above(above, shape, *lists(taken - PAGE))
    check_above(above, "no environment", ["p"], {})
    check_above(above, "variables for dyld", ["p"], {"DYLD_LIBRARY_PATH": "/nowhere", "DYLD_PRINT_NOTHING": "1", "A": "b"})


def main():
    path = Path(sys.argv[1]).resolve()
    check_names()
    with tempfile.TemporaryDirectory() as out:
        above = Path(out) / "above"
        subprocess.run(["clang", "-DON_GITHUBS_MACS", "-O1", "-Wall", "-o", above, HERE / "above.c"], check=True)
        check_most_strings(path, above)
    file = Executable(path)
    file.name = path.name
    for given, environment in LISTS:
        print(f"\n{len(given)} arguments after the path, {len(environment)} variables")
        arguments = [str(path), *given]
        it = Started(path, file, arguments, environment)
        slide = it.register("pc") - (BASE + file.entry)
        check_image(file, it, slide)
        check_binds(file, it, slide, path)
        check_strings(it, arguments, environment)
        check_stack(file, it, slide)
        it.process.Kill()
    print(f"\n{len(LISTS)} starts, {len(failures)} failed")
    sys.stdout.flush()
    os._exit(1 if failures else 0)  # lldb's own threads can hang an ordinary exit


if __name__ == "__main__":
    main()
