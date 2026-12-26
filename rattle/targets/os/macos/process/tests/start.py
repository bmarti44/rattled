#!/usr/bin/python3
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: written again in functions, with the same checks. It takes the names of the runtime's own
# functions from the model.
"""start.py FILE: starts an executable that the compiler or its writer wrote, under lldb, and compares the process at its
entry with `Starts` in `../src/Loading.antt`.

It reads the file by the same rules as `executable_of` there, written again here. AnTT can't evaluate that over a file of
200 KB, so only a reader can compare the two. What this checks is macOS: the slide, each segment's place and rights, that
nothing is mapped below the image, that each slot holds the address of the function that its name binds, the arguments, the
environment, the stack and SP. It runs with addresses chosen at random, as programs do.
"""

import os
import re
import resource
import subprocess
import sys
from pathlib import Path

# This module works only with Apple's own Python, which is the one named above.
sys.path.insert(0, subprocess.run(["lldb", "-P"], capture_output=True, text=True, check=True).stdout.strip())
import lldb

PAGE = 16384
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
        assert self.u(0, 4) == 0xFEEDFACF and self.u(4, 4) == 0x0100000C, "the header"
        assert self.u(12, 4) == 2 and self.u(24, 4) == 0x200085, "the header"
        self.segments, entries, fixups, libraries = [], [], [], []
        size_of_commands, at = self.u(20, 4), 32
        for _ in range(self.u(16, 4)):
            kind, size = self.u(at, 4), self.u(at + 4, 4)
            assert size >= 8 and size % 8 == 0, "a command's size"
            if kind == 0x19:
                self.segments.append(self.segment(at, size))
            elif kind == 0x80000034:
                assert size == 16
                fixups.append((self.u(at + 8, 4), self.u(at + 12, 4)))
            elif kind == 0x80000028:
                assert size == 24
                entries.append(self.u(at + 8, 8))
            elif kind == 0xC:  # The path ends with its zero inside the command.
                libraries.append(self.name(at + self.u(at + 8, 4), size - self.u(at + 8, 4)))
            else:
                assert kind in (2, 0xB, 0xE, 0x32, 0x1B, 0x1D), f"command {kind:#x}"
            at += size
        assert at == 32 + size_of_commands <= len(self.data), "the commands' size"
        assert len(entries) == 1 and len(fixups) == 1 and libraries == [b"/usr/lib/libSystem.B.dylib"], "one of each"
        self.entry = entries[0]
        zero, *self.mapped = self.segments
        assert zero["address"] == zero["stored"] == zero["rights"] == 0 < zero["size"], "__PAGEZERO"
        self.end = zero["size"]
        for it in self.mapped:
            assert it["address"] % PAGE == it["size"] % PAGE == it["offset"] % PAGE == 0, "whole pages"
            assert self.end <= it["address"] and it["stored"] <= it["size"] > 0, "one after the other"
            assert it["offset"] + it["stored"] <= len(self.data), "inside the file"
            assert it["rights"] < 8 and it["rights"] & 6 != 6, "never both written and run"
            self.end = it["address"] + it["size"]
        first = self.mapped[0]
        self.base = first["address"]
        assert first["offset"] == 0 and first["rights"] & 5 == 5 and at <= first["stored"], "the headers' segment"
        self.binds = list(self.read_binds(*fixups[0]))

    def u(self, at, size):
        return int.from_bytes(self.data[at : at + size], "little")

    def name(self, at, room):
        end = self.data.find(b"\0", at, at + room)
        assert end >= 0, "a name without its end"
        return self.data[at:end]

    def segment(self, at, size):
        assert size == 72 and self.u(at + 64, 4) == 0 and self.u(at + 56, 4) == self.u(at + 60, 4), "a segment"
        fields = {"address": 24, "size": 32, "offset": 40, "stored": 48}
        return {
            "name": self.data[at + 8 : at + 24].rstrip(b"\0").decode(),
            **{field: self.u(at + place, 8) for field, place in fields.items()},
            "rights": self.u(at + 60, 4),
            "flags": self.u(at + 68, 4),
        }

    def file_offset(self, offset):
        for it in self.segments:
            if it["address"] - self.base <= offset < it["address"] - self.base + it["stored"]:
                return it["offset"] + offset - (it["address"] - self.base)
        raise AssertionError("a slot outside the file")

    def read_binds(self, f, size):
        """Each slot's distance from the base, and the name that it is bound to."""
        starts, imports, names, count = (self.u(f + at, 4) for at in (4, 8, 12, 16))
        assert self.u(f, 4) == 0 and self.u(f + 20, 4) == 1 and self.u(f + 24, 4) == 0, "the fixups' header"
        assert self.u(f + starts, 4) == len(self.segments), "the fixups' segments"
        assert f + size <= len(self.data) and starts + 4 <= size and imports + 4 * count <= size and names <= size
        for k in range(len(self.segments)):
            info = self.u(f + starts + 4 + 4 * k, 4)
            if info == 0:
                continue
            s = f + starts + info
            assert self.u(s + 4, 2) == PAGE and self.u(s + 6, 2) == 6, "the pointers' format"
            for page in range(self.u(s + 20, 2)):
                start = self.u(s + 22 + 2 * page, 2)
                offset, step = self.u(s + 8, 8) + page * PAGE + start, start != 0xFFFF
                while step:
                    pointer = self.u(self.file_offset(offset), 8)
                    index = pointer % 2**24
                    assert pointer >> 63 and (pointer >> 24) % 2**27 == 0 and index < count, "a bind"
                    word = self.u(f + imports + 4 * index, 4)
                    assert word % 512 == 1, "of libSystem"
                    yield offset, self.name(f + names + word // 512, 4096).decode()
                    step = pointer >> 51 & 0xFFF
                    offset += 4 * step


class Started:
    """The process, stopped at its entry."""

    def __init__(self, path, executable, arguments, environment):
        debugger = lldb.SBDebugger.Create()
        debugger.SetAsync(False)
        debugger.HandleCommand("settings set target.disable-aslr false")
        self.target = debugger.CreateTarget(str(path))
        self.target.BreakpointCreateBySBAddress(self.target.ResolveFileAddress(executable.base + executable.entry))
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

    def rights(self, address):
        found = self.region(address)
        return found.IsMapped() and (found.IsReadable(), found.IsWritable(), found.IsExecutable())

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
    return own | set(re.findall(r'"(\w+)"', rows))


def check_image(file, it, slide):
    check(slide % PAGE == 0, f"PC is the entry, at a slide of {slide:#x} in whole pages")
    check(slide != 0, "the slide isn't 0, so addresses are chosen at random")
    for s in file.mapped:
        start = s["address"] + slide
        want = (bool(s["rights"] & 1), bool(s["rights"] & 2) and not s["flags"] & 0x10, bool(s["rights"] & 4))
        check(it.rights(start) == want, f"{s['name']} has the rights {want}, and has {it.rights(start)}")
        size = min(s["stored"], 4096)
        if not any(s["address"] - file.base <= slot < s["address"] - file.base + size for slot, _ in file.binds):
            same = size == 0 or it.read(start, size) == file.data[s["offset"] : s["offset"] + size]
            check(same, f"{s['name']} holds the file's bytes")
    check(not any(it.rights(slide + PAGE) or ()), "nothing of the process's is mapped below the image")


def check_binds(file, it, slide, path):
    known = names_of_the_model()
    for slot, name in file.binds:
        check(name[0] == "_" and name[1:] in known, f"{name} names a function of the model's")
        function = it.word(file.base + slide + slot)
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


def check_stack(file, it, slide):
    sp, start, end = it.register("sp"), file.base + slide, file.end + slide
    stack = it.region(sp)
    top, bottom = stack.GetRegionEnd(), stack.GetRegionBase()
    check(sp % 16 == 0, "SP is a multiple of 16")
    check(stack.IsReadable() and stack.IsWritable(), f"the stack, {bottom:#x} to {top:#x}, may be read and written")
    check(top % PAGE == bottom % PAGE == 0 and bottom < sp < top <= 2**47, "it is whole pages below 2^47, and SP is in it")
    check(bottom + 65536 <= sp, f"it has 65536 bytes below SP (`stack_deep`): {sp - bottom}")
    check(not it.region(bottom - 1).IsReadable(), "nothing readable is just below it")
    check(end <= bottom or top <= start, "it is apart from the image")
    soft, hard = resource.getrlimit(resource.RLIMIT_STACK)
    check(top - bottom == soft, f"its size is the soft RLIMIT_STACK, {soft}")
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


def main():
    path = Path(sys.argv[1]).resolve()
    file = Executable(path)
    file.name = path.name
    arguments = [str(path), "one", "two words", ""]
    environment = ["A=1", "LONGER=" + "x" * 300]
    it = Started(path, file, arguments, environment)
    slide = it.register("pc") - (file.base + file.entry)
    check_image(file, it, slide)
    check_binds(file, it, slide, path)
    check_strings(it, arguments, environment)
    check_stack(file, it, slide)
    it.process.Kill()
    print(f"{len(failures)} failed")
    sys.stdout.flush()
    os._exit(1 if failures else 0)  # lldb's own threads can hang an ordinary exit


if __name__ == "__main__":
    main()
