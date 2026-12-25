# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""A command for gdb that lists who called whom in a Rattle program, proved or not, as it was built.

    gdb -batch -x callers.py -ex run -ex callers ./app              a program that stops
    gdb -batch -x callers.py -ex 'thread apply all callers' -p PID  one that hangs
    gdb -batch -x callers.py -ex callers ./app core                 what one left as it died

An executable names its functions, but doesn't say where they keep their return addresses, so gdb's own `bt` guesses.
This follows a function's instructions along every jump, which tells how far each has moved the stack. It lists a caller
only if the code there calls the function below, or one that jumped to it. Else it stops, and says why.

Linux may let `-p` attach only to gdb's own children. `sudo sysctl kernel.yama.ptrace_scope=0` changes that until the next
start, for every program of yours. Without it, start the program in gdb and interrupt it.
"""

import re
from collections import deque
from typing import NamedTuple

import gdb

SHOWN = 40  # lines at each end of a long list
REACH = 1 << 16  # bytes above `rsp` within which a function that found the stack full has its return address
ROOTS = ("_start", "_spawn")  # what starts the program, and a thread


class Unclear(Exception):
    """Why the list has to stop."""


class Frame(NamedTuple):
    """What an instruction finds. `down` bytes above `rsp` is the return address, or if `kind` is "aligned", the address
    of that. In a "chain" it is just above what `rbp` points to, and "moved" means that nothing tells."""

    kind: str
    down: int
    kept: object = None  # how far below that place the caller's `rbp` is stored, if it is
    has_rbp: bool = True  # whether that is still in `rbp`


def slot(argument):
    """The distance from `rsp` of a place in memory, if it has one."""
    found = re.fullmatch(r"(-?\w*)\(%rsp\)", argument)
    return int(found[1] or "0", 0) if found else None


def after(frame, op, args):
    """The frame after an instruction in AT&T's syntax."""
    kind, down, kept, has_rbp = frame
    if kind == "chain":
        return Frame("return", 0) if (op, args) == ("mov", ["(%rbp)", "%rbp"]) else frame
    if op == "push":
        return Frame(kind, down + 8, down + 8 if args == ["%rbp"] and has_rbp else kept, has_rbp)
    if op == "pop":
        return Frame(kind, down - 8, None if args == ["%rbp"] else kept, has_rbp or args == ["%rbp"])
    if len(args) < 2 or op in ("cmp", "test"):
        return frame
    source, to, offset = args[0], args[-1], slot(args[0])
    if to == "%rsp":
        if op in ("sub", "add") and source.startswith("$"):
            return frame._replace(down=down + int(source[1:], 0) * (1 if op == "sub" else -1))
        if op == "lea" and offset is not None:
            return frame._replace(down=down - offset)
        if op == "and" and frame == ("return", 0, None, True):
            return Frame("aligning", 0)
        if op == "mov" and kind == "aligned" and offset == down:
            return Frame("return", 0, None, has_rbp)
        return Frame("moved", 0)
    if op == "mov" and source == "%rax" and slot(to) == 0 and kind == "aligning":
        return Frame("aligned", 0)
    if op == "mov" and source == "%rbp" and has_rbp and slot(to) is not None:
        return frame._replace(kept=down - slot(to) if kept is None else kept)
    if to in ("%rbp", "%ebp", "%bp", "%bpl"):
        if op == "lea" and offset == -8 and frame == ("return", 0, 8, True):
            return Frame("chain", 0)
        if op == "mov" and offset is not None and kept == down - offset:
            return Frame(kind, down)
        return frame._replace(has_rbp=False)
    return frame


def joined(one, other):
    """What holds on both ways to an instruction."""
    if one[:2] != other[:2]:
        return Frame("moved", 0)
    return Frame(*one[:2], one.kept if one.kept == other.kept else None, one.has_rbp and other.has_rbp)


class Function:
    """What the code from `start` to `end` does to the stack. `machine` reads instructions and memory."""

    def __init__(self, machine, name, start, end):
        self.machine, self.name, self.start, self.end = machine, name.partition("#")[0], start, end
        self.tables = set()
        while not self.follow():
            pass

    def follow(self):
        """Goes every way through the code. False if that found another table, which may end one that it has read."""
        known = len(self.tables)
        self.frames = {self.start: Frame("return", 0)}
        self.before = {}
        self.calls = {}  # by return address, the frame at the call and what it calls, or None through a pointer
        self.jumps = {}  # the frames in which it jumps to each other function, or to None through a pointer
        found, returns = deque([self.start]), deque()
        while found or returns:
            # Some calls never return, so what follows one counts only if nothing else leads there.
            at = found.popleft() if found else returns.popleft()
            op, args, size = self.machine.instruction(at)
            frame, following = self.frames[at], at + size
            to = int(args[0], 16) if op.startswith(("j", "call")) and args[0].startswith("0x") else None
            self.before.setdefault(following, at)
            then = [following]
            part = None  # where this function goes on as if it were called there
            if op == "call":
                self.calls[following] = frame, to
                then, part = [], to
                if following < self.end and following not in self.frames:
                    self.frames[following] = frame
                    returns.append(following)
            elif op == "jmp":
                then = [to] if to else self.table(at)
                if to and not self.start <= to < self.end:
                    part, _ = self.named(at)  # an adapter hands its second part to `_enter`, which calls it
            elif to:
                then.append(to)
            elif op in ("ret", "ud2", "hlt"):
                then = []
            if op.startswith("j") and (not then or (to and not self.start <= to < self.end)):
                self.jumps.setdefault(to, set()).add(frame)
            if part and self.start <= part < self.end and part not in self.frames:
                self.frames[part] = Frame("return", 0)
                found.append(part)
            for place in then:
                if self.start <= place < self.end:
                    old, new = self.frames.get(place), after(frame, op, args)
                    new = joined(old, new) if old else new
                    if new != old:
                        self.frames[place] = new
                        found.append(place)
        return known == len(self.tables)

    def named(self, at):
        """The place in this function that one of the last three instructions before `at` names, and what they are."""
        ops, base = [], None
        while base is None and len(ops) < 3 and at in self.before:
            following, at = at, self.before[at]
            op, args, _ = self.machine.instruction(at)
            ops.append(op)
            if op == "lea" and args[0].endswith("(%rip)"):
                base = following + int(args[0][:-6], 0)
        return (base if base and self.start <= base < self.end else None), ops

    def table(self, at):
        """Where a jump through a table goes, or nothing if it leaves the function."""
        base, ops = self.named(at)
        if base is None:
            return []
        self.tables.add(base)
        places, place = [], base
        end = min((table for table in self.tables if table > base), default=self.end)
        if "movslq" not in ops:  # the table has jumps
            while place < end and self.machine.instruction(place)[0] == "jmp":
                places.append(place)
                place += self.machine.instruction(place)[2]
            return places
        for place in range(base, end - 3, 4):
            to = base + int.from_bytes(self.machine.memory(place, 4), "little", signed=True)
            if not self.start <= to < self.end:
                break
            places.append(to)
        return places

    def tails(self):
        """The functions that may run in place of this one once it has been called, since each ends in a jump."""
        found = [self]
        for function in found:
            for to, frames in function.jumps.items():
                after_jump = to and any(frame[:2] == ("return", 0) for frame in frames) and self.machine.function(to)
                if after_jump and after_jump not in found:
                    found.append(after_jump)
        return found


class Machine:
    """What gdb knows of the program that it holds."""

    def __init__(self):
        self.instructions, self.functions, self.by_start = {}, {}, {}
        # Every Rattle program has this routine. Foreign code is in another section, or in another file.
        self.section = self.symbol(int(gdb.parse_and_eval("(long)&_overflow")))[2]

    def memory(self, at, size):
        try:
            return bytes(gdb.selected_inferior().read_memory(at, size))
        except gdb.MemoryError:
            raise Unclear(f"there is no memory at {at:#x}") from None

    def word(self, at):
        return int.from_bytes(self.memory(at, 8), "little")

    def instruction(self, at):
        """Its name without the suffix for 64 bits, its arguments and its size."""
        if at not in self.instructions:
            [found] = gdb.selected_inferior().architecture().disassemble(at)
            op, _, rest = found["asm"].partition("#")[0].strip().partition(" ")
            rest = re.sub(r" <.*", "", rest).strip()
            self.instructions[at] = op, re.split(r",(?![^(]*\))", rest) if rest else [], found["length"]
        return self.instructions[at]

    def symbol(self, at):
        """The name of what is at an address, its start and its section."""
        text = gdb.execute(f"info symbol {at:#x}", to_string=True)
        found = re.match(r"(.*?)(?: \+ (\d+))? in section (.*)", text)
        return (found[1], at - int(found[2] or 0), found[3]) if found else (None, None, None)

    def function(self, at):
        """The Rattle function at an address, if one is there."""
        if at not in self.functions:
            name, start, section = self.symbol(at)
            if section != self.section:
                self.functions[at] = None
            else:
                if start not in self.by_start:
                    inside, outside = start, start + 1
                    while self.symbol(outside)[1] == start:
                        inside, outside = outside, outside + 2 * (outside - start)
                    while outside - inside > 1:
                        middle = (inside + outside) // 2
                        inside, outside = (middle, outside) if self.symbol(middle)[1] == start else (inside, middle)
                    self.by_start[start] = Function(self, name, start, outside)
                self.functions[at] = self.by_start[start]
        return self.functions[at]

    def call(self, following):
        """The function whose call returns to this address, the frame there, and what it calls."""
        function = self.function(following - 1)
        return (function, *function.calls[following]) if function and following in function.calls else None


def place(frame, rsp, rbp):
    """Where the return address is."""
    if frame is None or frame.kind in ("moved", "aligning") or (frame.kind == "chain" and rbp is None):
        raise Unclear("its code doesn't tell where its return address is")
    return rbp + 8 if frame.kind == "chain" else rsp + frame.down


def walk(machine, function, frame, rsp, rbp):
    """The names of a function and its callers, up to what started the thread."""
    while True:
        yield function.name
        if function.name in ROOTS:
            return
        at = place(frame, rsp, rbp)
        if frame.kind == "chain":
            rbp = machine.word(rbp)
        elif not frame.has_rbp:
            rbp = machine.word(at - frame.kept) if frame.kept is not None else None
        if frame.kind == "aligned":
            at = machine.word(at)
        back = machine.word(at)
        call = machine.call(back)
        if call is None:
            name, _, section = machine.symbol(back)
            if name and section != machine.section:
                yield f"{name}, which is foreign code"
                return
            raise Unclear(f"it would return to {back:#x}{f' in {name}' if name else ''}, but no call comes before that")
        if at < rsp:
            raise Unclear("its caller's frame would be below it")
        caller, frame, to = call
        called = machine.function(to) if to else function
        if called is not function:
            if not called or function not in called.tails():
                raise Unclear(f"{caller.name} would have called it, but calls something else")
            yield f"{called.name}, which ended in a jump"
        function, rsp = caller, at + 8


def without_room(machine, overflow, rsp, rbp):
    """The names from the function that found the stack full. It jumped to `_overflow`, which leaves no return address.

    So this looks for the return address of a call to a function that checks the stack where `rsp` is that far below. An
    old address can look like that too, but no unbroken list goes from there to the thread's start.
    """
    for at in range(rsp, rsp + REACH, 8):
        call = machine.call(machine.word(at))
        if not call:
            continue
        caller, frame, to = call
        if to == overflow.start and at == rsp:
            return list(walk(machine, overflow, Frame("return", 0), rsp, rbp))
        if to is None:
            tries = [("a function that was called through a pointer", caller, frame, at + 8)]
            rbp = machine.word(rbp) if rbp + 8 == at else rbp  # that one has begun a chain
        else:
            called = machine.function(to)
            tries = [
                ("", function, check, rsp)
                for function in (called.tails() if called else [])
                for check in function.jumps.get(overflow.start, ())
                if check.kind != "moved" and place(check, rsp, rbp) == at
            ]
        for unknown, function, frame, below in tries:
            try:
                return [overflow.name, *filter(None, [unknown]), *walk(machine, function, frame, below, rbp)]
            except Unclear:
                pass
    raise Unclear("nothing near the stack's end tells which function found it full")


class Callers(gdb.Command):
    """List who called whom in this thread of a Rattle program."""

    def __init__(self):
        super().__init__("callers", gdb.COMMAND_STACK)

    def invoke(self, argument, from_tty):
        machine, lines, why = Machine(), [], ""
        with gdb.with_parameter("disassembly-flavor", "att"):
            frame = gdb.newest_frame()
            while frame and not machine.function(frame.pc()):
                lines.append(f"{frame.name() or hex(frame.pc())}, which is foreign code")
                frame = frame.older()
            try:
                if frame:
                    at, rsp, rbp = (int(frame.read_register(name)) % 2**64 for name in ("rip", "rsp", "rbp"))
                    function = machine.function(at)
                    if function.name == "_overflow":
                        lines += without_room(machine, function, rsp, rbp)
                    else:
                        # One by one, since those before an error count too.
                        for name in walk(machine, function, function.frames.get(at), rsp, rbp):
                            lines.append(name)
            except Unclear as error:
                why = f"The list stops here: {error}."
        for number, line in enumerate(lines):
            if number < SHOWN or number >= len(lines) - SHOWN:
                print(f"#{number:<3} {line}")
            elif number == SHOWN:
                print(f"     and {len(lines) - 2 * SHOWN} more")
        if why:
            print(why)


Callers()
