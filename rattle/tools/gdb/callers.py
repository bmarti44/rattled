# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""A command for gdb that lists who called whom in a Rattle program, proved or not, as it was built.

    gdb -batch -x callers.py -ex run -ex callers ./app              a program that stops
    gdb -batch -x callers.py -ex 'thread apply all callers' -p PID  one that hangs
    gdb -batch -x callers.py -ex callers ./app core                 what one left as it died

An executable names its functions, but doesn't say where they keep their return addresses, so gdb's own `bt` guesses.
This follows a function's instructions along every jump, which tells how far each has moved the stack. It lists a caller
only if the code there calls the function below, or one that jumped to it, or calls through a pointer. After a full stack
it lists what all callers that fit have in common. Else it stops, and says why.

Linux may let `-p` attach only to gdb's own children. `sudo sysctl kernel.yama.ptrace_scope=0` changes that until the next
start, for every program of yours. Without it, start the program in gdb and interrupt it.
"""

import heapq
import re
from collections import deque
from typing import NamedTuple

import gdb

SHOWN = 40  # lines at each end of a long list
NO_LIMIT = -(1 << 31)  # what `r15` is while it holds no stack's limit
ROOTS = ("_start", "_spawn")  # what starts the program, and a thread
TRAPS = ("_overflow", "_table_overflow", "_panic")  # what ends the program, so a function may jump there from its frame
RBP = ("%rbp", "%ebp", "%bp", "%bpl")


class Unclear(Exception):
    """Why the list has to stop."""


class Impossible(Unclear):
    """The same, where no running program could look like that."""


class Frame(NamedTuple):
    """What an instruction finds. `down` bytes above `rsp` is the return address, or if `kind` is "aligned", the address
    of that. In a "chain" it is also just above what `rbp` points to, which is the caller's `rbp`, and `down` may be None.
    "moved" means that nothing tells."""

    kind: str
    down: object
    kept: object = None  # how far below that place the caller's `rbp` is stored, if it is. In a chain, where `rax` points
    has_rbp: bool = True  # whether that is still in `rbp`


def slot(argument, base="%rsp"):
    """The distance from `rsp`, or another register, of a place in memory, if it has one."""
    found = re.fullmatch(rf"(-?\w*)\({base}\)", argument)
    return int(found[1] or "0", 0) if found else None


def after_in_chain(frame, op, args):
    """The same in a baseline function. Its first instructions put in `rax` where its frame ends, and check that."""
    source, to = (args[0], args[-1]) if args else ("", "")
    from_rbp = slot(source, "%rbp") if op == "lea" else None
    if op in ("cmp", "test", "jl"):
        return frame
    if to in RBP:
        return Frame("return", 0) if op == "mov" and slot(source, "%rbp") == 0 else Frame("moved", 0)
    if to == "%rax" and from_rbp is not None:
        return Frame("chain", frame.down, 8 - from_rbp)
    if to == "%rsp" and from_rbp is not None:
        return Frame("chain", 8 - from_rbp)
    if to == "%rsp" and op == "lea" and slot(source) is not None and frame.down is not None:
        return Frame("chain", frame.down - slot(source))
    if to == "%rsp" or op in ("push", "pop"):
        return Frame("chain", frame.kept if (op, source) == ("mov", "%rax") else None)
    return Frame("chain", frame.down)


def after(frame, op, args):
    """The frame after an instruction in AT&T's syntax."""
    kind, down, kept, has_rbp = frame
    if kind == "chain":
        return after_in_chain(frame, op, args)
    if op == "push":
        return Frame(kind, down + 8, down + 8 if args == ["%rbp"] and has_rbp else kept, has_rbp)
    if op == "pop":
        return Frame(kind, down - 8, None, kept == down) if args == ["%rbp"] else frame._replace(down=down - 8)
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
    if to in RBP:
        if op == "lea" and offset == -8 and frame == ("return", 0, 8, True):
            return Frame("chain", 0)
        if op == "mov" and offset is not None and kept == down - offset:
            return Frame(kind, down)
        return frame._replace(has_rbp=False)
    return frame


def joined(one, other):
    """What holds on both ways to an instruction."""
    if one[:2] != other[:2]:
        return Frame("chain", None) if one.kind == other.kind == "chain" else Frame("moved", 0)
    return Frame(*one[:2], one.kept if one.kept == other.kept else None, one.has_rbp and other.has_rbp)


class NoMemory(Impossible):
    """An address leads nowhere."""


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
                    self.frames[following] = after(frame, op, args)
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
        try:
            self.section = self.symbol(int(gdb.parse_and_eval("(long)&_overflow")))[2]
        except gdb.error:
            why = "This isn't a Rattle program, its names were stripped, or gdb needs the program beside the core file."
            raise gdb.GdbError(why) from None

    def largest_frame(self):
        """At least the size of any frame without a chain. A function takes all but a few words of it in one step."""
        files, name = gdb.execute("info files", to_string=True), self.section.partition(" of ")[0]
        start, end = re.search(rf"(0x\w+) - (0x\w+) is {re.escape(name)}$", files, re.MULTILINE).groups()
        code = self.memory(int(start, 16), int(end, 16) - int(start, 16))
        # `sub $N,%rsp`, `and $N,%rsp` and `lea N(%rsp),%rsp`, for an N of over a byte.
        steps = re.findall(rb"(?=\x48(?:\x81[\xec\xe4]|\x8d\xa4\x24)(.{4}))", code, re.DOTALL)
        return 4096 + 2 * max((abs(int.from_bytes(step, "little", signed=True)) for step in steps), default=0)

    def memory(self, at, size):
        try:
            return bytes(gdb.selected_inferior().read_memory(at, size))
        except (gdb.MemoryError, OverflowError):
            raise NoMemory(f"there is no memory at {at:#x}") from None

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
        """The function whose call returns to this address, the frame there, and what it calls. None if no call does."""
        function = self.function(following - 1)
        if not function or following in function.calls:
            return (function, *function.calls[following]) if function else None
        code = self.memory(following - 7, 7)
        if code[-5] != 0xE8 and not any(code[-size] == 0xFF and code[1 - size] & 0x38 == 0x10 for size in (2, 3, 4, 6, 7)):
            return None
        if function.name in ROOTS:  # libc gets the address of the half that runs in the child
            return function, Frame("moved", 0), None
        raise Unclear(f"this can't follow the code of {function.name}")


def place(machine, frame, rsp, rbp):
    """What `kept` counts from, and where the return address is."""
    is_chain = frame and frame.kind == "chain"
    if not frame or frame.kind in ("moved", "aligning") or (is_chain and rbp is None and frame.down is None):
        raise Unclear("its code doesn't tell where its return address is")
    base = rbp + 8 if frame.down is None else rsp + frame.down
    if is_chain and rbp not in (None, base - 8):
        raise Impossible("its registers don't fit its code")
    return base, machine.word(base) if frame.kind == "aligned" else base


def walk(machine, function, frame, rsp, rbp):
    """The names of a function and its callers, up to what started the thread, each with the rest's arguments, if any."""
    is_part = False
    while True:
        if not is_part:
            yield function.name, (function, frame, rsp, rbp)
        # Its other half runs in the parent, and has a caller.
        if function.name in ROOTS and (function.name == "_start" or not frame or frame.kind == "moved"):
            return
        base, at = place(machine, frame, rsp, rbp)
        if frame.kind == "chain":
            rbp = machine.word(base - 8)
        elif not frame.has_rbp:
            rbp = machine.word(base - frame.kept) if frame.kept is not None else None
        if at < rsp:
            raise Impossible("its caller's frame would be below it")
        back = machine.word(at)
        call = machine.call(back)
        if call is None:
            name, _, section = machine.symbol(back)
            if name and section != machine.section:
                yield f"{name}, which is foreign code", None
                return
            raise Impossible(f"{back:#x}{f' in {name}' if name else ''} should be its return address, but follows no call")
        caller, frame, to = call
        called = machine.function(to) if to else function
        # A generic function's wrapper calls the rest of it, under the same name.
        is_inner = caller is called and to not in (None, called.start)
        if called is not function:
            tails = called.tails() if called else []
            if function not in tails:
                is_known = called and not any(None in tail.jumps for tail in tails)
                name = called.name if called else "foreign code"
                raise (Impossible if is_known else Unclear)(f"{caller.name} calls {name} there, which doesn't lead to it")
            if not is_inner:
                yield f"{called.name}, which ended in a jump", None
        is_part = is_inner and called is function
        function, rsp = caller, at + 8


def jumped(machine, trap, at, rsp, rbp):
    """What may have jumped to a trap, if its return address is at `at`: what to call it, and where to walk from."""
    call = machine.call(machine.word(at))
    if not call:
        return
    caller, frame, to = call
    called = machine.function(to) if to else None
    tails = called.tails() if called else []
    if not to or any(None in tail.jumps for tail in tails):
        # If that has begun a chain, the caller's `rbp` is there. Else it may have changed it.
        before = machine.word(rbp) if rbp + 8 == at else None
        yield "a function that a pointer led to", (caller, frame, at + 8, before)
    for tail in tails:
        frame = None
        for check in tail.jumps.get(trap.start, ()):
            try:
                if place(machine, check, rsp, rbp)[1] == at:
                    frame = joined(frame, check) if frame else check
            except Impossible:
                pass
        if frame:
            yield None, (tail, frame, rsp, rbp)


def trapped(machine, trap, rsp, rbp):
    """The names from a trap.

    A function that finds the stack full jumps here from its frame, so nothing says where its return address is. That
    frame may still hold addresses of calls that have ended, and they can look the same. So this tries each address that
    a call to such a function could have left. Those that are left over mostly lead to a contradiction. What the others
    have in common is sure, since the right one is among them.
    """
    call = machine.call(machine.word(rsp))
    if call and call[2] == trap.start:  # such a call never ends, so this can't be left over from one
        yield from walk(machine, trap, Frame("return", 0), rsp, rbp)
        return
    yield trap.name, None
    if int(gdb.newest_frame().read_register("r15")) == NO_LIMIT:
        raise Unclear("it failed before the stack had a limit, or as foreign code called")
    first, known, common, is_same = None, {}, 0, True
    near = range(rsp, rsp + machine.largest_frame(), 8)
    for at in heapq.merge([] if rbp + 8 in near else [rbp + 8], near):
        try:
            tries = list(jumped(machine, trap, at, rsp, rbp))
        except NoMemory:
            if at in near:  # a stack has no gaps, so it ends below this
                break
            continue
        for unknown, start in tries:
            found, why, meets = [(unknown, None)] if unknown else [], None, None
            try:
                for name, rest in walk(machine, *start):
                    # Two lists that have a function and its frame at one place differ at most in what they know of `rbp`.
                    meets = known.get(rest and (rest[0], rest[1][:2], rest[2]))
                    if meets is not None:
                        is_same &= rest[3] == first[0][meets][1][3]
                        break
                    found.append((name, rest))
            except Impossible:
                continue
            except Unclear as error:
                why = error
            if first is None:
                first = found, why
                known = {(rest[0], rest[1][:2], rest[2]): number for number, (_, rest) in enumerate(found) if rest}
            else:
                common = max(common, len(first[0]) if meets is None else meets)
        if any(start[0].name == "_spawn" and start[1].kind == "moved" for _, start in tries):
            break  # a thread's first call, at its stack's top
    if first is None:
        raise Unclear("nothing near the stack's end tells which function jumped there")
    names, why = first
    if common == 0:
        yield from names
        if why:
            raise why
    elif common == len(names):
        raise Unclear("addresses that calls have left behind hide what jumped there")
    else:
        yield "calls that can't be told from others, which have ended", None
        function, frame, rsp, rbp = names[common][1]
        yield from walk(machine, function, frame, rsp, rbp if is_same else None)


class Callers(gdb.Command):
    """List who called whom in this thread of a Rattle program."""

    def __init__(self):
        super().__init__("callers", gdb.COMMAND_STACK)

    def invoke(self, argument, from_tty):
        machine, lines, why = Machine(), [], ""
        with gdb.with_parameter("disassembly-flavor", "att"):
            frame = gdb.newest_frame()
            # A call may be a function's last instruction, so a frame that waits for one may stand behind its end.
            while frame and not machine.function(frame.pc() - bool(lines)):
                lines.append(f"{frame.name() or hex(frame.pc())}, which is foreign code")
                frame = frame.older()
            try:
                if frame:
                    at, rsp, rbp = (int(frame.read_register(name)) % 2**64 for name in ("rip", "rsp", "rbp"))
                    # One by one, since those before an error count too.
                    for name, _ in self.names(machine, at, rsp, rbp, bool(lines)):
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

    def names(self, machine, at, rsp, rbp, is_waiting):
        """The names from the function at an address, which may be waiting for foreign code."""
        if not is_waiting:
            function = machine.function(at)
            if function.name in TRAPS:
                return trapped(machine, function, rsp, rbp)
            return walk(machine, function, function.frames.get(at), rsp, rbp)
        function, frame, to = machine.call(at) or (None, None, None)
        called = machine.function(to) if to else None
        # In a program with foreign code, that code's names are here too, each a jump to where it really is.
        if not function or (called and not any(None in tail.jumps for tail in called.tails())):
            raise Unclear("gdb doesn't know what called that")
        return walk(machine, function, frame, rsp, rbp)


Callers()
