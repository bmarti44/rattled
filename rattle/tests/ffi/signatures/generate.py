#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Writes a program that compares Rattle's calls of C, and C's of Rattle, with random signatures.

    generate.py SEED COUNT FOLDER [empty|macos]

For each signature, Rattle calls a C function, and C calls a Rattle function through a pointer. The callee checks each
number that it gets, and the caller each number of the result. A sixth more have slices, at the end of C's registers.
FOLDER gets src/main.rt and signatures.c. With `empty`, each struct also has an array without elements. With `macos`
there are more narrow arguments, which that packs on the stack, and many functions with C's `...`. All that stands for
those is on the stack there, so their marks say where it begins.
"""

import random
import re
import sys
from pathlib import Path

INTEGERS = {
    **{f"i{bits}": f"int{bits}_t" for bits in (8, 16, 32, 64)},
    **{f"u{bits}": f"uint{bits}_t" for bits in (8, 16, 32, 64)},
    "i128": "__int128",
    "u128": "unsigned __int128",
}
FLOATS = {"f32": "float", "f64": "double"}
NUMBERS = {**INTEGERS, **FLOATS, "bool": "_Bool"}
# What C's `...` passes as it is.
PROMOTED = ("i32", "u32", "i64", "u64", "f64", "i128")
# Two of C's arguments. An empty one is null there. Each other element is 7.
SLICE = "&[u8]"
POINTER = "&i32"
COLOR = ("Red", "Blue")


class Types:
    def __init__(self, choice, kind):
        self.choice = choice
        self.with_empty = kind == "empty"
        self.on_macos = kind == "macos"
        self.structs = []  # each one's fields, as a type and how many it has in an array, or None

    def number(self):
        if self.choice.random() < 0.35:
            return self.choice.choice(tuple(FLOATS))
        return self.choice.choice(tuple(NUMBERS))

    def field(self, make):
        return make(), self.choice.choice((None, None, None, 1, 2, 3))

    def struct(self):
        """Half have floats of one size only, as Arm's rules pass those in registers of their own."""
        random = self.choice
        if random.random() < 0.5:
            one = random.choice(tuple(FLOATS))
            inner = [n for n in self.small() if self.floats(n) == {one}]
            fields = [self.field(lambda: random.choice([one, one, *inner[-1:]])) for _ in range(random.randint(1, 3))]
        else:
            inner = self.small()
            kinds = [self.number, self.number, lambda: random.choice(inner) if inner else self.number()]
            fields = [self.field(lambda: random.choice(kinds)()) for _ in range(random.randint(1, 4))]
        if self.with_empty:
            fields.insert(random.randint(0, len(fields)), (random.choice([self.number(), *self.small()]), 0))
        self.structs.append(fields)
        return len(self.structs) - 1

    def small(self):
        return [n for n in range(len(self.structs)) if len(self.leaves(n, "")) <= 3]

    def floats(self, it):
        if isinstance(it, str):
            return {it}
        return {name for kind, many in self.structs[it] if many != 0 for name in self.floats(kind)}

    def any(self):
        if self.choice.random() < 0.5:
            return self.number()
        return self.struct() if self.choice.random() < 0.3 or not self.structs else self.choice.randrange(len(self.structs))

    def many(self):
        """More arguments than C has registers for, of few kinds. Most rules are about the ones that no longer fit."""
        floats = [n for n in range(len(self.structs)) if len(self.floats(n)) == 1 and self.floats(n) <= set(FLOATS)]
        kinds = ["i64", "u8", "i128", "f64", *floats[-3:]]
        if self.on_macos:
            kinds += ["i8", "bool", "u16", "i32", "f32", "Color", *self.small()[-2:]]
        return [self.choice.choice(kinds) for _ in range(self.choice.randint(9, 14))]

    def unnamed(self):
        """What stands for C's `...`. Any of these may, and nothing else."""
        return self.choice.choice(("i32", "u32", "i64", "u64", "f64", "f64", POINTER, SLICE))

    def leaves(self, it, place):
        """Each number's place and type, in the order in which both languages list them."""
        if it == POINTER:
            return [(f"*{place}", "i32")]
        if isinstance(it, str):
            return [(place, it)]
        found = []
        for index, (kind, count) in enumerate(self.structs[it]):
            field = f"{place}.f{index}"
            for each in [field] if count is None else [f"{field}[{n}]" for n in range(count)]:
                found += self.leaves(kind, each)
        return found

    def checks(self, names, kinds, values, write):
        """That each value's numbers are these, in either language."""
        found = []
        for name, it, numbers in zip(names, kinds, values):
            if it == SLICE:
                length = f"{name}.len()" if write is in_rattle else f"{name}_length"
                found.append(f"{length} == {numbers[0]}" + (f" && {name}[{numbers[0] - 1}] == 7" if numbers[0] else ""))
                continue
            found += [f"{place} == {write(kind, number)}" for (place, kind), number in zip(self.leaves(it, name), numbers)]
        return " && ".join(found) or "true"

    def value(self, it, values, write):
        """A value in Rattle's syntax or C's. `write` has one function for numbers, one for structs and one for arrays."""
        number, struct, array = write
        if isinstance(it, str):
            return number(it, next(values))
        fields = []
        for kind, count in self.structs[it]:
            parts = [self.value(kind, values, write) for _ in range(1 if count is None else count)]
            fields.append(parts[0] if count is None else array(parts))
        return struct(it, fields)


def random_value(choice, kind):
    if kind == SLICE:
        return choice.choice((0, 0, 3))
    if kind == "bool":
        return choice.random() < 0.5
    if kind == "Color":
        return choice.choice(COLOR)
    if kind in FLOATS:
        return choice.randint(-(2**20), 2**20) / 4
    bits = int(kind[1:])
    return choice.randint(1 - 2 ** (bits - 1), 2 ** (bits - 1) - 1) if kind[0] == "i" else choice.getrandbits(bits)


def in_rattle(kind, value):
    if kind == POINTER:
        return "&" + in_rattle("i32", value)
    if kind == SLICE:
        return f"&[7; {value}]"
    if kind == "bool":
        return str(value).lower()
    if kind == "Color":
        return f"Color::{value}"
    return f"({value}{kind})" if value < 0 else f"{value}{kind}"


def in_c(kind, value):
    if kind == POINTER:
        return f"&(int32_t){{{in_c('i32', value)}}}"
    if kind == SLICE:
        return "(const uint8_t[]){7, 7, 7}, 3" if value else "0, 0"
    if kind == "Color":
        return value
    if kind in FLOATS or kind == "bool":
        return f"({NUMBERS[kind]}){float(value) if kind in FLOATS else int(value)}"
    bits = value % 2**128
    if kind.endswith("128"):
        return f"({NUMBERS[kind]})(((unsigned __int128){bits >> 64}u << 64) | {bits % 2**64}u)"
    return f"({NUMBERS[kind]}){value % 2 ** int(kind[1:])}u"


def rattle_name(it):
    return it if isinstance(it, str) else f"S{it}"


def c_name(it):
    if it == SLICE:
        return "const uint8_t *, size_t"
    if it == POINTER:
        return "const int32_t *"
    return NUMBERS.get(it, it) if isinstance(it, str) else f"S{it}"


RATTLE = (
    in_rattle,
    lambda it, fields: f"S{it} {{ " + ", ".join(f"f{n}: {field}" for n, field in enumerate(fields)) + " }",
    lambda parts: "[" + ", ".join(parts) + "]",
)
C = (in_c, lambda it, fields: f"(S{it}){{" + ", ".join(fields) + "}", lambda parts: "{" + ", ".join(parts) + "}")


def program(seed, count, kind):
    choice = random.Random(seed)
    types = Types(choice, kind)
    declared, defined, tried, code = [], [], [], []

    for n in range(count + count // 6):
        variadic = choice.random() < (0.4 if types.on_macos else 0.15)
        arguments = types.many() if choice.random() < 0.3 else [types.any() for _ in range(choice.choice((0, 1, 2, 3, 4, 6)))]
        if variadic:
            arguments = ["i32"] + [it if it in PROMOTED or isinstance(it, int) else "f64" for it in arguments]
        if n >= count:
            variadic, arguments = False, types.many()
            for _ in range(2):
                arguments.insert(choice.randint(4, 10), SLICE)
        named = 1
        if variadic and types.on_macos:
            named = choice.randint(1, 13)
            arguments = [types.number() for _ in range(named - 1)] + [choice.choice(PROMOTED)]  # `va_start` takes no other
            arguments += [types.unnamed() for _ in range(choice.randint(1, 12))]
        result = types.any() if choice.random() < 0.85 else None
        values = [[random_value(choice, kind) for _, kind in types.leaves(it, "")] for it in arguments]
        returned = [random_value(choice, kind) for _, kind in types.leaves(result, "")] if result is not None else []

        names = [f"a{index}" for index in range(len(arguments))]
        to = f" -> {rattle_name(result)}" if result is not None else ""
        parameters = ", ".join(f"{name}: {rattle_name(it)}" for name, it in zip(names, arguments))
        ours = ", ".join(types.value(it, iter(numbers), RATTLE) for it, numbers in zip(arguments, values))
        answer = types.value(result, iter(returned), RATTLE) if result is not None else ""
        kinds = ", ".join(rattle_name(it) for it in arguments)
        arrived = types.checks(names, arguments, values, in_rattle)
        given = (["it"], [result], [returned]) if to else ([], [], [])

        # Rattle refuses the mark where a struct or 128 bits stand for `...`. Linux passes those without it.
        if variadic and (types.on_macos or all(it in PROMOTED and it != "i128" for it in arguments[named:])):
            declared.append(f"    #[variadic({named})]")
        declared.append(f"    safe fn c{n}({parameters}){to};")
        defined.append(f'extern "C" fn r{n}({parameters}){to} {{\n    assert!({arrived});\n    {answer}\n}}')
        let = "let it = " if to else ""
        tried.append(
            f"fn try{n}() {{\n    {let}c{n}({ours});\n    assert!({types.checks(*given, in_rattle)});\n    call{n}(r{n});\n}}"
        )
        declared.append(f'    safe fn call{n}(callee: extern "C" fn({kinds}){to});')

        came_back = types.checks(*given, in_c)
        back = c_name(result) if to else "void"
        theirs = ", ".join(types.value(it, iter(numbers), C) for it, numbers in zip(arguments, values))
        listed = ", ".join(f"{c_name(it)} {name}" for name, it in zip(names, arguments)) or "void"
        listed = re.sub(r"(uint8_t \*), size_t (\w+)", r"\1\2, size_t \2_length", listed)
        taken = ""
        if variadic:
            listed = ", ".join([*listed.split(", ")[:named], "..."])
            taken = f"    va_list rest;\n    va_start(rest, a{named - 1});\n"
            for name, it in list(zip(names, arguments))[named:]:
                parts = [(name, "const uint8_t *"), (f"{name}_length", "size_t")] if it == SLICE else [(name, c_name(it))]
                taken += "".join(f"    {kind} {part} = va_arg(rest, {kind});\n" for part, kind in parts)
            taken += "    va_end(rest);\n"
        value = f"    return {types.value(result, iter(returned), C)};\n" if to else ""
        code.append(f"{back} c{n}({listed}) {{\n{taken}    CHECK({n}, {types.checks(names, arguments, values, in_c)});\n{value}}}")
        pointed = ", ".join(c_name(it) for it in arguments) or "void"
        kept = f"{back} it = " if to else ""
        code.append(f"void call{n}({back} (*callee)({pointed})) {{\n    {kept}callee({theirs});\n    CHECK({n}, {came_back});\n}}")

    shapes, layouts = [], []
    if types.on_macos:
        values = " ".join(f"{name}," for name in COLOR)
        shapes.append(f"#[repr(u8)]\n#[derive(Clone, Copy, PartialEq, Eq)]\nenum Color {{ {values} }}")
        layouts.append(f"typedef uint8_t Color;\nenum {{ {values} }};")
    for index, fields in enumerate(types.structs):
        each = [
            f"    f{n}: " + (rattle_name(kind) if many is None else f"[{rattle_name(kind)}; {many}]") + ","
            for n, (kind, many) in enumerate(fields)
        ]
        shapes.append(f"#[repr(C)]\n#[derive(Clone, Copy)]\nstruct S{index} {{\n" + "\n".join(each) + "\n}")
        each = [f"{c_name(kind)} f{n}{'' if many is None else f'[{many}]'};" for n, (kind, many) in enumerate(fields)]
        layouts.append("typedef struct { " + " ".join(each) + f" }} S{index};")

    words = f"{seed} {count}" + (f" {kind}" if kind else "")
    head = f"// By the Rattled project.\n// SPDX-License-Identifier: Apache-2.0\n\n// Written by `generate.py {words}`.\n"
    rattle = [
        head + "\n#![allow(unproved_code)]",
        *shapes,
        'unsafe extern "C" {\n' + "\n".join(declared) + "\n}",
        *defined,
        *tried,
        "fn main() {\n" + "\n".join(f"    try{n}();" for n in range(len(tried))) + "\n}",
    ]
    check = '#define CHECK(n, holds) \\\n    if (!(holds)) printf("signature %d: C got something else\\n", n), exit(1)'
    includes = "\n".join(f"#include <{name}.h>" for name in ("stdarg", "stdbool", "stdint", "stdio", "stdlib"))
    return "\n\n".join(rattle) + "\n", "\n\n".join([head, includes, check, "\n".join(layouts), *code]) + "\n"


def main(seed, count, folder, kind=None):
    rattle, c = program(int(seed), int(count), kind)
    out = Path(folder)
    (out / "src").mkdir(parents=True, exist_ok=True)
    (out / "src" / "main.rt").write_text(rattle, encoding="utf-8")
    (out / "signatures.c").write_text(c, encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:])
