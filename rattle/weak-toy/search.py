#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Looks for a counterexample to src/Statement.antt among small random programs.

Each program runs in every way on the machine of src/Ordered.antt. If no run has a clash, the machine of
src/Weak.antt may end with no registers that the ordered one can't end with.

  search.py --seconds 60 --jobs 6                 the statement
  search.py --drop chosen --seconds 60            the same without one rule: this should find something
  search.py --drop study --seconds 60             with the study's machine of promises instead
  search.py --litmus DIR --count 500              writes programs as litmus tests for herd7
  search.py --compare DIR LOG                     each result in herd7's LOG must be one that `Weak` allows

With --emitted, the last two are about the code that ARM64 Linux will run instead: every load is an LDAPR, and a DMB ISH
stands before each CASAL. Then each result must be one of the ordered machine, also if the program has a race.
Tests written with --drop ldapr or --drop dmb lack those, and should show results that it doesn't have.
"""
import argparse, json, multiprocessing, os, random, re, sys, time

PLACES = 4
REGISTERS = 5
# Before the comparison with herd7, `Weak` also let a load wait for what its address depends on.
OLD = "loads wait"
RULES = ["acquired", "chosen", "handed", "latest", "bounds", "known", OLD]

# A term: (value, register or None, takes the register's value). The term's value is `value`, plus the register's if
# the third is true. With a register and False it only depends on it, as `eor` with itself does.
# Code: None, ("L", acquires, into, place, rest), ("S", releases, place, value, rest), ("C", test, if_zero, otherwise),
# ("U", into, place, (expected, new), rest). That last one is a compare-exchange, `casal`, which src/ doesn't have yet.


def value_of(term, registers):
    return term[0] + (registers[term[1]] if term[2] else 0)


def bound_of(term, bounds):
    return 0 if term[1] is None else bounds[term[1]]


# ## The ordered machine

class TooMany(Exception):
    pass


def choices_done(code, registers):
    while code and code[0] == "C":
        code = code[2] if value_of(code[1], registers) == 0 else code[3]
    return code


def ordered(program, cap=60000, with_memory=False):
    """All final registers, or None if some run has a clash. `with_memory` adds the memory, and allows clashes."""
    threads = len(program)
    none = (0,) * REGISTERS
    first = (tuple(choices_done(c, none) for c in program), (none,) * threads, (0,) * PLACES, ((),) * threads)
    seen, todo, ends = {first}, [first], set()
    while todo:
        codes, registers, ram, buffers = todo.pop()
        touches = []
        for t in range(threads):
            mine = [(p, True, plain) for p, _, plain in buffers[t]]
            code = codes[t]
            if code and code[0] == "U":  # one that would fail now only reads
                place = value_of(code[2], registers[t])
                now = next((v for p, v, _ in reversed(buffers[t]) if p == place), ram[place])
                mine.append((place, now == code[3][0], False))
            elif code:
                mine.append((value_of(code[3] if code[0] == "L" else code[2], registers[t]), code[0] == "S", not code[1]))
            touches.append(mine)
        for t in range(threads):
            for u in range(t):
                for p, w, plain in touches[t]:
                    for q, x, simple in touches[u]:
                        if p == q and (w or x) and (plain or simple) and not with_memory:
                            return None
        nexts = []
        for t in range(threads):
            code, buffer = codes[t], buffers[t]
            if code and code[0] == "U":
                if not buffer:
                    place, (expected, new) = value_of(code[2], registers[t]), code[3]
                    mine = registers[t][:code[1]] + (ram[place],) + registers[t][code[1] + 1:]
                    now = ram[:place] + (new,) + ram[place + 1:] if ram[place] == expected else ram
                    nexts.append((codes[:t] + (choices_done(code[4], mine),) + codes[t + 1:],
                                  registers[:t] + (mine,) + registers[t + 1:], now, buffers))
            elif code:
                mine = registers[t]
                if code[0] == "L":
                    place = value_of(code[3], mine)
                    value = next((v for p, v, _ in reversed(buffer) if p == place), ram[place])
                    mine = mine[:code[2]] + (value,) + mine[code[2] + 1:]
                    rest, after = code[4], buffer
                else:
                    after = buffer + ((value_of(code[2], mine), value_of(code[3], mine), not code[1]),)
                    rest = code[4]
                nexts.append((codes[:t] + (choices_done(rest, mine),) + codes[t + 1:],
                              registers[:t] + (mine,) + registers[t + 1:], ram,
                              buffers[:t] + (after,) + buffers[t + 1:]))
            for i, (p, v, plain) in enumerate(buffer):
                if i and not (plain and all(q != p for q, _, _ in buffer[:i])):
                    continue
                now = ram[:p] + (v,) + ram[p + 1:]
                nexts.append((codes, registers, now, buffers[:t] + (buffer[:i] + buffer[i + 1:],) + buffers[t + 1:]))
                if plain:  # `flushes_early` with `stays`
                    nexts.append((codes, registers, now, buffers))
        if not any(codes) and not any(buffers):
            ends.add(registers + (ram,) if with_memory else registers)
        for it in nexts:
            if it not in seen:
                seen.add(it)
                todo.append(it)
        if len(seen) > cap:
            raise TooMany
    return ends


# ## What the stores of a program may write

def stores_of(code, out):
    if code:
        if code[0] == "C":
            stores_of(code[2], out), stores_of(code[3], out)
        else:
            if code[0] == "S":
                out.append((code[2], code[3]))
            if code[0] == "U":
                out.append((code[2], number(code[3][1])))
            stores_of(code[4], out)
    return out


def most_stores(code):
    if not code:
        return 0
    if code[0] == "C":
        return max(most_stores(code[2]), most_stores(code[3]))
    return (code[0] in "SU") + most_stores(code[4])


def may_be_written(program):
    """For each thread, the (place, value) pairs that its stores could make. More than it can make does no harm."""
    stores = [stores_of(code, []) for code in program]
    values = {0}
    for _ in range(4):
        values |= {v[0] + (x if v[2] else 0) for of in stores for _, v in of for x in values}
    return [{(place, value)
             for p, v in of
             for place in ({p[0]} if not p[2] else {p[0] + x for x in values}) if place < PLACES
             for value in ({v[0]} if not v[2] else {v[0] + x for x in values})} for of in stores]


# ## The machine of src/Weak.antt

def weak(program, drop=frozenset(), with_memory=False):
    """All final registers, and for each whether it needed a store that passed an earlier load."""
    threads = len(program)
    can_write = may_be_written(program)
    most = [most_stores(code) for code in program]
    left_after = [sum(most[t + 1:]) for t in range(threads)]
    ends = {}

    for count in range(sum(most) + 1):
        made = [None] * (count + 1)  # (writer, place, value) once a thread has made it
        asked = [None] * (count + 1)  # (place, value) that a load has found there before that
        never = [()] * (count + 1)  # places that it can't be to
        finals = [None] * threads

        def begin(t):
            if t == threads:
                if all(made[1:]):
                    key = tuple(finals)
                    if with_memory:
                        last = {it[1]: it[2] for it in made[1:]}
                        key += (tuple(last.get(p, 0) for p in range(PLACES)),)
                    early = passed[0] > 0
                    ends[key] = ends.get(key, False) or early
                return
            run(t, program[t], (0,) * REGISTERS, (0,) * REGISTERS, 0, 0, 0, (0,) * PLACES, (0,) * PLACES, 0)

        passed = [0]

        def put(table, at, it):
            return table[:at] + (it,) + table[at + 1:]

        def bar(numbers, place):
            """From here on, none of these writes is to this place. None if one already is."""
            if any((made[m] and made[m][1] == place) or (asked[m] and asked[m][0] == place) for m in numbers):
                return None
            kept = [(m, never[m]) for m in numbers if not made[m]]
            for m, _ in kept:
                never[m] = never[m] + (place,)
            return kept

        def unbar(kept):
            for m, it in kept:
                never[m] = it

        def look(t, place, floor):
            """What a load may read: (number, whether it's the thread's own, value). It holds until the next one."""
            for n in range(count + 1):
                own, asks = False, False
                if n == 0:
                    found = [0]
                elif made[n]:
                    if made[n][1] != place:
                        continue
                    own, found = made[n][0] == t, [made[n][2]]
                elif asked[n]:
                    if asked[n][0] != place:
                        continue
                    found = [asked[n][1]]
                elif place in never[n]:
                    continue
                else:
                    asks = True
                    found = sorted({v for u in range(threads) if u != t for p, v in can_write[u] if p == place})
                # An own write that isn't made yet needs no case: `known` refuses it later.
                kept = bar(range(n + 1, min(floor, count) + 1), place)
                if kept is None:
                    continue
                for value in found:
                    if asks:
                        asked[n] = (place, value)
                    yield n, own, value
                    if asks:
                        asked[n] = None
                unbar(kept)

        def run(t, code, registers, bounds, acquired, chosen, latest, known, handed, loaded, released=0):
            if not code:
                if sum(1 for it in made[1:] if it is None) <= left_after[t]:
                    finals[t] = registers
                    begin(t + 1)
                return
            if code[0] == "C":
                test = code[1]
                run(t, code[2] if value_of(test, registers) == 0 else code[3], registers, bounds, acquired,
                    max(chosen, 0 if "chosen" in drop else bound_of(test, bounds)), latest, known, handed, loaded, released)
                return
            at = code[3] if code[0] == "L" else code[2]
            place, place_bound = value_of(at, registers), bound_of(at, bounds)
            if place >= PLACES:
                return
            chosen_next = max(chosen, 0 if "chosen" in drop else place_bound)
            if code[0] == "L":
                _, acquires, into, _, rest = code
                floor = max(acquired, place_bound if OLD in drop else 0, known[place])
                for n, own, value in look(t, place, floor):
                    bound = max(acquired, place_bound, handed[place] if own else n)
                    if own and "handed" in drop:
                        bound = max(acquired, place_bound)
                    floor_next, stores_next = acquired, chosen_next
                    if acquires and "acquired" not in drop:
                        if OLD in drop:
                            floor_next = bound
                        else:
                            floor_next, stores_next = max(acquired, 0 if own else n), max(chosen_next, bound)
                    run(t, rest, put(registers, into, value),
                        bounds if "bounds" in drop else put(bounds, into, bound), floor_next, stores_next,
                        max(latest, bound), put(known, place, max(known[place], n)), handed, max(loaded, bound), released)
                return
            if code[0] == "U":
                # `casal` reads after each earlier `stlr` of the thread has landed: `[L]; po; [A]` in `bob`. A plain load
                # or an `ldapr` doesn't wait for that.
                _, into, _, (expected, new), rest = code
                for n, own, value in look(t, place, max(acquired, known[place], released)):
                    after = put(registers, into, value)
                    if value != expected:
                        # It writes nothing, but still acquires: what follows comes after its read, so after those too.
                        bound = max(acquired, released, place_bound, handed[place] if own else n)
                        run(t, rest, after, put(bounds, into, bound), max(acquired, released, 0 if own else n),
                            max(chosen_next, bound), max(latest, bound), put(known, place, max(known[place], n)), handed,
                            max(loaded, bound), released)
                        continue
                    # Its write comes after all that the thread did, and no other write to the place comes between.
                    for m in range(max(acquired, chosen_next, known[place], latest, n) + 1, count + 1):
                        if made[m] or place in never[m] or (asked[m] and asked[m] != (place, new)):
                            continue
                        kept = bar(range(n + 1, m), place)
                        if kept is not None:
                            made[m] = (t, place, new)
                            run(t, rest, after, put(bounds, into, m), m, m, m, put(known, place, m),
                                put(handed, place, m), loaded, m)
                            made[m] = None
                            unbar(kept)
                return
            _, releases, _, term, rest = code
            value, own_bound = value_of(term, registers), max(place_bound, bound_of(term, bounds))
            above = max(acquired, chosen, own_bound, 0 if "known" in drop else known[place],
                        latest if releases and "latest" not in drop else 0)
            for n in range(above + 1, count + 1):
                if made[n] or place in never[n] or (asked[n] and asked[n] != (place, value)):
                    continue
                made[n] = (t, place, value)
                passed[0] += n < loaded
                run(t, rest, registers, bounds, acquired, chosen_next, max(latest, n),
                    put(known, place, n), put(handed, place, own_bound), loaded,
                    n if releases else released)
                passed[0] -= n < loaded
                made[n] = None

        begin(0)
    return ends


# ## The study's machine: promises, and no dependencies

def study(program, cap=60000):
    threads = len(program)
    can_write = may_be_written(program)
    limit = sum(most_stores(code) for code in program)
    kept = {}

    def moves(t, writes, me, appends):
        """Steps of thread t alone: (writes, thread) after each."""
        code, registers, floor, latest, known, promised = me
        place = value_of(code[3] if code[0] == "L" else code[2], registers)
        if place >= PLACES:
            return
        if code[0] == "L":
            for n in range(len(writes) + 1):
                if n and writes[n - 1][1] != place:
                    continue
                if n in promised:
                    continue
                if any(writes[m - 1][1] == place for m in range(n + 1, max(floor, known[place]) + 1)):
                    continue
                value = writes[n - 1][2] if n else 0
                mine = registers[:code[2]] + (value,) + registers[code[2] + 1:]
                own = n and writes[n - 1][0] == t
                yield writes, (choices_done(code[4], mine), mine, max(floor, n) if code[1] and not own else floor,
                               max(latest, n), known[:place] + (max(known[place], n),) + known[place + 1:], promised)
            return
        value = value_of(code[3], registers)
        above = max(floor, known[place], latest if code[1] else 0)
        for n in promised:
            if n > above and writes[n - 1][1:] == (place, value):
                yield writes, (choices_done(code[4], registers), registers, floor, max(latest, n),
                               known[:place] + (n,) + known[place + 1:], promised - {n})
        if appends and len(writes) < limit:
            n = len(writes) + 1
            yield writes + ((t, place, value),), (choices_done(code[4], registers), registers, floor, n,
                                                  known[:place] + (n,) + known[place + 1:], promised)

    def can_keep(t, writes, me):
        key = (t, writes, me)
        if key not in kept:
            kept[key] = not me[5] or (me[0] is not None and any(can_keep(t, w, it) for w, it in moves(t, writes, me, True)))
        return kept[key]

    none = (0,) * REGISTERS
    first = ((), tuple((choices_done(c, none), none, 0, 0, (0,) * PLACES, frozenset()) for c in program))
    seen, todo, ends = {first}, [first], {}
    while todo:
        writes, views = todo.pop()
        if all(me[0] is None and not me[5] for me in views):
            ends[tuple(me[1] for me in views)] = True
            continue
        for t, me in enumerate(views):
            if not me[0]:
                continue
            nexts = [(w, it) for w, it in moves(t, writes, me, True)]
            if len(writes) < limit:
                for place, value in can_write[t]:
                    longer = writes + ((t, place, value),)
                    it = me[:5] + (me[5] | {len(longer)},)
                    nexts.append((longer, it))
            for w, it in nexts:
                if it[5] and not can_keep(t, w, it):
                    continue
                state = (w, views[:t] + (it,) + views[t + 1:])
                if state not in seen:
                    seen.add(state)
                    todo.append(state)
        if len(seen) > cap:
            raise TooMany
    return ends


# ## Programs

def number(n):
    return (n, None, False)


def draw(rng, most=4, by_value=True, updates=False):
    """A program that often synchronizes. Places have a use, which one access in ten ignores."""
    threads = rng.choice([2, 2, 3])
    uses = [rng.choice(["flag", "data", "data"]) for _ in range(PLACES)]
    uses[rng.randrange(PLACES)] = "flag"
    breaks = rng.choice([0, 0, 0.1, 0.3])

    def term(top, loaded, rate):
        if loaded and rng.random() < rate:
            r = rng.choice(loaded)
            if by_value and rng.random() < 0.5:
                return (0, r, True)
            return (rng.randrange(top), r, False)
        return number(rng.randrange(top))

    def code(left, loaded):
        if left == 0:
            return None
        if loaded and rng.random() < 0.45:
            test = (0, loaded[-1] if rng.random() < 0.7 else rng.choice(loaded), True)
            arms = [code(left, loaded), None if rng.random() < 0.5 else code(rng.randrange(left + 1), loaded)]
            if rng.random() < 0.75:
                arms.reverse()
            return ("C", test, arms[0], arms[1])
        place = term(PLACES, loaded, 0.12)
        ordered_one = uses[place[0]] == "flag"
        if rng.random() < breaks:
            ordered_one = not ordered_one
        if updates and ordered_one and rng.random() < 0.25 and len(loaded) < REGISTERS:
            into = len(loaded)
            return ("U", into, place, (rng.choice([0, 0, 1, 3]), rng.randrange(1, 3)), code(left - 1, loaded + [into]))
        if rng.random() < 0.5 and len(loaded) < REGISTERS:
            into = len(loaded)
            return ("L", ordered_one, into, place, code(left - 1, loaded + [into]))
        value = term(2, loaded, 0.3) if rng.random() < 0.5 else number(1)
        return ("S", ordered_one, place, value, code(left - 1, loaded))

    return tuple(code(rng.randrange(1, most + 1), []) for _ in range(threads))


def draw_circle(rng):
    """Threads in a circle: each reads a place and, if it finds something there, writes the next thread's place. On the
    way the value may go through a place of the thread's own. Then a few accesses are added or changed."""
    threads = rng.choice([2, 2, 3])
    own = threads if threads < PLACES else None
    keeper = rng.randrange(threads)

    def code(t):
        source, sink = number(t), number((t + 1) % threads)
        flag = lambda: rng.random() < 0.25
        last = 0
        plain = lambda r: (0, r, True) if rng.random() < 0.7 else (1, r, False)

        def end():
            how = rng.random()
            if how < 0.7:
                return ("C", (0, last, True), extra(None), ("S", flag(), sink, number(1), extra(None)))
            if how < 0.85:
                return ("S", flag(), (sink[0], last, False), number(1), None)
            return ("S", flag(), sink, plain(last), extra(None))

        def extra(rest):
            if rng.random() > 0.15:
                return rest
            place = number(rng.randrange(PLACES))
            if rng.random() < 0.5:
                return ("L", flag(), 3, place, rest)
            return ("S", flag(), place, number(rng.randrange(2)), rest)

        if own is not None and t == keeper and rng.random() < 0.7:
            last = 1
            middle = lambda rest: ("S", flag(), number(own), plain(0), ("L", flag(), 1, number(own), rest))
        else:
            middle = lambda rest: rest
        return extra(("L", flag(), 0, source, middle(extra(end()))))

    return tuple(code(t) for t in range(threads))


def draw_lock(rng):
    """Threads that try once to take a lock, and work on common data if they get it. Some also try an update that
    always fails on a place that others only read."""
    slips = rng.choice([0, 0, 0.1])
    flag = lambda is_flag: is_flag != (rng.random() < slips)

    def works(left, registers, rest):
        if left == 0:
            return rest
        place = number(rng.randrange(1, 3))
        if rng.random() < 0.5 and registers < REGISTERS:
            return ("L", flag(False), registers, place, works(left - 1, registers + 1, rest))
        return ("S", flag(False), place, rng.choice([number(1), number(2), (0, 0, True), (1, registers - 1, False)]),
                works(left - 1, registers, rest))

    def code(t):
        frees = ("S", flag(True), number(0), number(0), None)
        busy = None
        if rng.random() < 0.4:
            busy = ("L", flag(False), 1, number(3), None)
        it = ("C", (0, 0, True), works(rng.randrange(1, 3), 1, frees), busy)
        it = ("U", 0, number(0), (0, 1), it)
        if rng.random() < 0.4:
            it = ("U", 4, number(3), (rng.choice([3, 3, 0]), 1), it)
        elif rng.random() < 0.4:
            it = ("L", flag(False), 4, number(3), it)
        return it

    return tuple(code(t) for t in range(rng.choice([2, 2, 3])))


def draw_message(rng):
    """Threads in a line: each waits for the one before to say so, works on common data, and tells the next one."""
    threads = rng.choice([2, 3])
    slips = rng.choice([0, 0, 0.1])
    flag = lambda is_flag: is_flag != (rng.random() < slips)

    def works(left, registers, rest):
        if left == 0:
            return rest
        place = number(rng.randrange(2)) if threads == 3 or rng.random() < 0.8 else number(3)
        if rng.random() < 0.6 and registers < REGISTERS:
            return ("L", flag(False), registers, place, works(left - 1, registers + 1, rest))
        r = rng.randrange(registers) if registers else None
        value = number(rng.randrange(1, 3)) if r is None or rng.random() < 0.5 else (0, r, True)
        if r is not None and rng.random() < 0.2:
            return ("C", (0, r, True), works(left - 1, registers, rest), ("S", flag(False), place, value, rest))
        return ("S", flag(False), place, value, works(left - 1, registers, rest))

    def code(t):
        tells = ("S", flag(True), number(2 + t), number(1), None) if t + 1 < threads else None
        body = works(rng.randrange(1, 4), min(t, 1), tells)
        if t == 0:
            return body
        return ("L", flag(True), 0, number(1 + t), ("C", (0, 0, True), None, body))

    return tuple(code(t) for t in range(threads))


def could_be_early(program):
    """Some thread reads a place plainly and stores somewhere later, and another thread writes that place plainly."""
    def loads(code, out):
        if not code:
            return out
        if code[0] == "C":
            return loads(code[2], loads(code[3], out))
        if code[0] == "L" and not code[1] and most_stores(code[4]):
            out.add(code[3][0])
        return loads(code[4], out)
    stores = [{p[0] for p, _ in stores_of(code, [])} for code in program]
    return any(place in stores[u]
               for t, code in enumerate(program) for place in loads(code, set())
               for u in range(len(program)) if u != t)


def shown(program):
    def term(it):
        if it[1] is None:
            return str(it[0])
        return ("%d+r%d" % it[:2] if it[0] else "r%d" % it[1]) if it[2] else "%d@r%d" % it[:2]

    def code(it):
        if not it:
            return ""
        if it[0] == "L":
            return "r%d = %s[%s]; " % (it[2], "ACQ" if it[1] else "", term(it[3])) + code(it[4])
        if it[0] == "U":
            return "r%d = CAS([%s], %d, %d); " % (it[1], term(it[2]), *it[3]) + code(it[4])
        if it[0] == "S":
            return "%s[%s] = %s; " % ("REL" if it[1] else "", term(it[2]), term(it[3])) + code(it[4])
        return "if %s == 0 { %s} else { %s}" % (term(it[1]), code(it[2]), code(it[3]))

    return "\n".join("  %d: %s" % (t, code(c)) for t, c in enumerate(program))


# The README's example. FLAG, x, y and N are four places.
def example():
    F, X, Y, N = map(number, range(4))
    one = number(1)
    first = ("S", True, F, one, None)
    is_early = ("S", False, Y, one, ("S", True, N, one, None))
    is_late = ("S", True, N, one, ("L", False, 1, X, ("C", (0, 1, True), None, ("S", False, Y, one, None))))
    second = ("L", True, 0, F, ("C", (0, 0, True), is_early, is_late))
    third = ("L", True, 0, N, ("C", (0, 0, True), None,
                               ("L", False, 1, Y, ("C", (0, 1, True), None, ("S", False, X, one, None)))))
    return (first, second, third)


def size(program):
    def of(code):
        if not code:
            return 0
        return 1 + (of(code[2]) + of(code[3]) if code[0] == "C" else of(code[4]))
    return sum(map(of, program))


def shorter(program):
    """Programs with one instruction less."""
    def of(code):
        if not code:
            return
        if code[0] == "C":
            yield code[2]
            yield code[3]
            for it in of(code[2]):
                yield code[:2] + (it, code[3])
            for it in of(code[3]):
                yield code[:3] + (it,)
        else:
            if code[0] == "S":
                yield code[4]
            elif not uses(code[4], code[2 if code[0] == "L" else 1]):
                yield code[4]
            for it in of(code[4]):
                yield code[:4] + (it,)
    for t in range(len(program)):
        for it in of(program[t]):
            yield program[:t] + (it,) + program[t + 1:]


def uses(code, register):
    if not code:
        return False
    if any(isinstance(it, tuple) and len(it) == 3 and it[1] == register and isinstance(it[2], bool) for it in code[1:4]):
        return True
    return any(uses(it, register) for it in (code[2:4] if code[0] == "C" else code[4:]))


def judge(program, drop):
    """(kind, what `Weak` shows and the ordered machine doesn't)"""
    ends = ordered(program)
    if ends is None:
        return "race", ()
    if sum(map(most_stores, program)) > 7:  # `Weak` tries all orders of the writes
        raise TooMany
    more = study(program) if drop == "study" else weak(program, frozenset([drop] if drop else []))
    wrong = sorted(set(more) - ends)
    if wrong:
        return "wrong", wrong
    if any(more.values()) and drop is None:
        raise AssertionError("no race, and yet a store passed a load that it waits for: " + repr(program))
    if not could_be_early(program):
        return "dull", ()
    # A program counts as `real` if another thread's write is read in some run.
    return ("real" if len(ends) > 1 else "one end"), ()


def any_program(rng, most, updates=True):
    kind = rng.random()
    if updates and kind < 0.3:
        return draw_lock(rng) if kind < 0.15 else draw(rng, most, updates=True)
    return draw(rng, most) if kind < 0.5 else draw_circle(rng) if kind < 0.75 else draw_message(rng)


def has_update(code):
    if not code:
        return False
    if code[0] == "C":
        return has_update(code[2]) or has_update(code[3])
    return code[0] == "U" or has_update(code[4])


def shrunk(program, drop):
    while True:
        for it in shorter(program):
            try:
                if judge(it, drop)[0] == "wrong":
                    program = it
                    break
            except TooMany:
                pass
        else:
            return program


def work(job):
    seed, until, drop, most = job
    rng = random.Random(seed)
    counts = {"race": 0, "dull": 0, "one end": 0, "real": 0, "real, with updates": 0, "wrong": 0, "too many": 0}
    best = None
    while time.time() < until:
        program = any_program(rng, most, drop != "study")
        try:
            kind, wrong = judge(program, drop)
        except TooMany:
            kind = "too many"
        if kind == "real" and any(map(has_update, program)):
            kind = "real, with updates"
        counts[kind] += 1
        if kind == "wrong" and counts[kind] <= 200:
            program = shrunk(program, drop)
            if best is None or size(program) < size(best):
                best = program
    return counts, best


def search(args):
    # The README's example has to fail with the study's machine and with no other.
    program = example()
    assert judge(program, "study")[0] == "wrong"
    if args.drop == "study":
        program = shrunk(program, "study")
        print("The README's example, made as short as it goes:")
        print(shown(program))
    assert judge(example(), None)[0] != "wrong"
    until = time.time() + args.seconds
    jobs = [(args.seed * 1000 + i, until, args.drop, args.most) for i in range(args.jobs)]
    with multiprocessing.Pool(args.jobs) as pool:
        results = pool.map(work, jobs)
    total = {k: sum(c[k] for c, _ in results) for k in results[0][0]}
    print("%-9s %s" % (args.drop or "as it is", total), flush=True)
    found = [p for _, p in results if p]
    if found:
        program = min(found, key=size)
        print(shown(program))
        print("  shows", judge(program, args.drop)[1][:2])
    return bool(found)


# ## The same programs for herd7

NAMES = "xyzw"


def litmus(program, name, rng, kinds, as_emitted=False):
    """The program as an AArch64 test. A value that only depends on a register comes from `eor`, `csel` or `csinc`.
    `kinds` gets the kinds of dependency that it has. `as_emitted` puts `DMB ISH` before each compare-exchange, as
    the encoding for programs with threads does. That one has LDAPUR for LDAPR, which herd7 knows for vectors only."""
    columns = []
    for code in program:
        lines, labels = [], [0]

        def term(it, into, use):
            """Puts the term into a register of its own, and returns that."""
            value, r, by_value = it
            if r is None:
                lines.append("MOV W%d,#%d" % (into, value))
            elif by_value:
                lines.append("ADD W%d,W%d,#%d" % (into, r, value))
                kinds.add(use + " by value")
            else:
                how = rng.choice(["eor", "csel", "csinc"])
                kinds.add(use + " by " + how)
                if how == "eor":
                    lines.append("EOR W%d,W%d,W%d" % (into, r, r))
                    lines.append("ADD W%d,W%d,#%d" % (into, into, value))
                elif how == "csel":
                    lines.append("MOV W%d,#%d" % (into, value))
                    lines.append("CMP W%d,#0" % r)
                    lines.append("CSEL W%d,W%d,W%d,EQ" % (into, into, into))
                else:  # both ways give the value plus 1
                    lines.append("MOV W%d,#%d" % (into, value + 1))
                    lines.append("MOV W24,#%d" % value)
                    lines.append("CMP W%d,#0" % r)
                    lines.append("CSINC W%d,W%d,W24,EQ" % (into, into))
                    lines.append("SUB W%d,W%d,#1" % (into, into))
            return into

        def address(it, use):
            place, r, by_value = it
            assert not by_value
            if r is None:
                return "X%d" % (10 + place)
            offset = term((0, r, False), 20, use)
            lines.append("ADD X21,X%d,W%d,SXTW" % (10 + place, offset))
            return "X21"

        def write(code):
            if not code:
                lines.append("B END")
            elif code[0] == "C":
                labels[0] += 1
                other = "L%d" % labels[0]
                lines.append("CBNZ W%d,%s" % (term(code[1], 22, "control"), other))
                write(code[2])
                lines.append(other + ":")
                write(code[3])
            elif code[0] == "L":
                at = address(code[3], "address of a load")
                lines.append("%s W%d,[%s]" % ("LDAPR" if code[1] else "LDR", code[2], at))
                write(code[4])
            elif code[0] == "U":
                kinds.add("casal")
                at = address(code[2], "address of an update")
                lines.append("MOV W%d,#%d" % (code[1], code[3][0]))
                lines.append("MOV W25,#%d" % code[3][1])
                if as_emitted:
                    lines.append("DMB ISH")
                lines.append("CASAL W%d,W25,[%s]" % (code[1], at))
                write(code[4])
            else:
                at = address(code[2], "address of a store")
                value = term(code[3], 23, "data")
                lines.append("%s W%d,[%s]" % ("STLR" if code[1] else "STR", value, at))
                write(code[4])

        write(code)
        lines.append("END:")
        columns.append(lines)
    # Labels are common to all threads, and stand beside an instruction. herd7 takes one that starts with P0 for a thread.
    for t, lines in enumerate(columns):
        columns[t] = [re.sub(r"\b(END|L\d+)\b", lambda m: "Q%d%s" % (t, m.group()), it) for it in lines]
        columns[t] = [it + " NOP" if it.endswith(":") else it for it in columns[t]]
    height = max(map(len, columns))
    rows = [" | ".join(c[i] if i < len(c) else "" for c in columns) for i in range(height)]
    start = "\n".join("%d:X%d=%s;" % (t, 10 + p, NAMES[p]) for t in range(len(program)) for p in range(PLACES))
    shows = "".join("%d:X%d; " % (t, r) for t in range(len(program)) for r in range(REGISTERS))
    return "AArch64 %s\n{\n%s\n}\n %s ;\n%s\nlocations [%s%s]\nexists (true)\n" % (
        name, start, " | ".join("P%d" % t for t in range(len(program))), "".join(" %s ;\n" % row for row in rows),
        shows, " ".join("%s;" % n for n in NAMES[:PLACES]))


def depends_by_value(code):
    if not code:
        return False
    if code[0] == "C":
        return depends_by_value(code[2]) or depends_by_value(code[3])
    return (code[3] if code[0] == "L" else code[2])[2] or depends_by_value(code[4])


def known_cases():
    """A message between two threads, as programs, each with whether the reader may see the flag and an old message."""
    cases = {}
    for releases in (False, True):
        for acquires in (False, True):
            message, flag, one = number(0), number(1), number(1)
            writer = ("S", False, message, one, ("S", releases, flag, one, None))
            reader = ("L", acquires, 0, flag, ("L", False, 1, message, None))
            cases["K%d%d" % (releases, acquires)] = ((writer, reader), not (releases and acquires))
    return cases


def failed_update():
    """Two threads that each store with STLR, fail to update another place, and load what the other one stored. The
    longer search found it when `Weak` forgot that what follows a failed update comes after earlier STLRs too."""
    one, two, three = number(0), number(1), number(2)
    return (("S", True, one, number(1), ("U", 0, two, (3, 1), None)),
            ("S", True, two, number(1), ("U", 0, three, (3, 1), ("L", True, 1, one, None))))


def check_known(found):
    """Whether herd7's results for the known cases are the ones that everybody knows."""
    for name, (_, is_weak) in known_cases().items():
        had = {state[1][:2] for state in found.get(name, ())}
        due = {(0, 0), (0, 1), (1, 1)} | ({(1, 0)} if is_weak else set())
        print("known case %s (STLR %s, LDAPR %s): %s" % (name, name[1], name[2], "as it should be" if had == due else
                                                         "WRONG, %s" % sorted(had)))
        if had != due:
            return False
    return True


def write_tests(args):
    rng = random.Random(args.seed)
    os.makedirs(args.litmus, exist_ok=True)
    programs = {}
    for name, program in [(name, it[0]) for name, it in known_cases().items()] + [
            ("FAILED", failed_update()), ("EMITTED", failed_update())]:
        with open(os.path.join(args.litmus, name + ".litmus"), "w") as out:
            out.write(litmus(program, name, rng, set(), name == "EMITTED"))
        programs[name] = (program, [])
    while len(programs) < args.count:
        program = any_program(rng, args.most)
        if rng.random() < 0.5:  # without ordered accesses there is more to see
            program = tuple(all_plain(code, rng) for code in program)
        if args.emitted:
            program = program if args.drop == "ldapr" else tuple(all_acquire(code) for code in program)
        if any(map(depends_by_value, program)) or not 0 < sum(map(most_stores, program)) < 8:
            continue
        name = "T%05d" % len(programs)
        kinds = set()
        with open(os.path.join(args.litmus, name + ".litmus"), "w") as out:
            out.write(litmus(program, name, rng, kinds, args.emitted and args.drop != "dmb"))
        programs[name] = (program, sorted(kinds))
    with open(os.path.join(args.litmus, "programs.json"), "w") as out:
        json.dump(programs, out)


def all_plain(code, rng):
    if not code:
        return code
    if code[0] == "C":
        return code[:2] + (all_plain(code[2], rng), all_plain(code[3], rng))
    if code[0] == "U":
        return code[:4] + (all_plain(code[4], rng),)
    return (code[0], code[1] and rng.random() < 0.4) + code[2:4] + (all_plain(code[4], rng),)


def all_acquire(code):
    if not code:
        return code
    if code[0] == "C":
        return code[:2] + (all_acquire(code[2]), all_acquire(code[3]))
    return (code[0], True if code[0] == "L" else code[1]) + code[2:4] + (all_acquire(code[4]),)


def tuples(it):
    return tuple(map(tuples, it)) if isinstance(it, list) else it


def compare_one(job):
    name, program, states, drop, emitted = job
    try:
        allowed = ordered(program, 400000, True) if emitted else set(weak(program, drop, True))
    except TooMany:
        return name, [], 0, 0
    return name, sorted(states - allowed), len(states), len(allowed - states)


def compare(args):
    folder, log = args.compare
    with open(os.path.join(folder, "programs.json")) as it:
        programs, kinds = {}, {}
        for name, (program, has) in json.load(it).items():
            programs[name], kinds[name] = tuples(program), has
    found, name = {}, None
    with open(log) as lines:
        for line in lines:
            if line.startswith("Test "):
                name = line.split()[1]
                found[name] = set()
            elif name and "=" in line and line.rstrip().endswith(";"):
                values = dict(re.findall(r"\[?([\w:]+)\]?=(\d+);", line))
                found[name].add(tuple(tuple(int(values["%d:X%d" % (t, r)]) for r in range(REGISTERS))
                                      for t in range(len(programs[name])))
                                + (tuple(int(values[n]) for n in NAMES[:PLACES]),))
    if not check_known(found):
        sys.exit("herd7 doesn't read these programs as we do, so its other results say nothing")
    if not args.drop:
        for case, what in (("FAILED", "a failed CASAL"), ("EMITTED", "DMB ISH, a failed CASAL")):
            had = found.get(case)
            both = any(state[0][0] == state[1][1] == 0 for state in had or ())
            print("STLR, %s, then a load, in two threads: Arm's model %s that both miss the other's store" % (
                what, "ALLOWS" if both else "forbids" if had else "SAYS NOTHING on whether it allows"))
    drop = frozenset([args.drop] if args.drop else [])
    jobs = [(name, programs[name], states, drop, args.emitted and name not in known_cases()) for name, states in found.items() if states]
    with multiprocessing.Pool(args.jobs) as pool:
        results = pool.map(compare_one, jobs, 20)
    wrong = [it for it in results if it[1]]
    print("%s: %d of %d programs have results; %d results of Arm's model, %d that only our machine allows; "
          "%d programs with a result that our machine refuses" % (
              args.drop or "as it is", sum(it[2] > 0 for it in results), len(programs), sum(it[2] for it in results),
              sum(it[3] for it in results), len(wrong)))
    if not args.drop:
        had = [kind for name, *_ in jobs for kind in kinds[name]]
        for kind in sorted(set(had)):
            print("  %5d programs have: %s" % (had.count(kind), kind))
    for name, states, *_ in sorted(wrong, key=lambda it: size(programs[it[0]]))[:3]:
        print(name)
        print(shown(programs[name]))
        print("  Arm allows", states[0])
    return bool(wrong) or not jobs


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--most", type=int, default=4)
    parser.add_argument("--drop", choices=RULES + ["study", "ldapr", "dmb"])
    parser.add_argument("--litmus", metavar="DIR")
    parser.add_argument("--count", type=int, default=500)
    parser.add_argument("--emitted", action="store_true")
    parser.add_argument("--compare", nargs=2, metavar=("DIR", "LOG"))
    args = parser.parse_args()
    if args.litmus:
        write_tests(args)
        sys.exit(0)
    if args.compare:
        sys.exit(compare(args))
    sys.exit(1 if search(args) and not args.drop else 0)
