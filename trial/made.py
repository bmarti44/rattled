# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Small checked modules for the tests, written as antt-bytes/src/items.rs writes them, and the end of a contract file."""


def uint(n):
    out = bytearray()
    while n > 127:
        out.append(n & 127 | 128)
        n >>= 7
    return bytes([*out, n])


def blob(data):
    return uint(len(data)) + data


def interface(value, modules, words=b"none 0 x Rattle core contracts\n"):
    """`value`, its checksum and an interface with these modules, as `write_before` in compiler/cli/rattle/src/proofs.rt and
    `encode_interface` in antt-facade/src/interface.rs leave them"""
    head = words + b"\0" + len(modules).to_bytes(8, "little")
    for name, data in modules.items():
        head += len(name).to_bytes(8, "little") + name.encode() + len(data).to_bytes(8, "little")
    head += b"blocksum"
    tail = b"0123456789abcdef" + b"%016x" % len(head) + head + b"".join(modules.values()) + bytes(32)
    return value + b"\x10" + tail[:16] + b"checksum" + tail + len(tail).to_bytes(8, "little")


def binds(name):
    return (name,)


def module(name, items, imports=(), lines=()):
    """`items` has for each definition its name, the terms of its statement and those of its body. A term is a name that it
    refers to, bytes for a literal, or `binds(name)` for a function type from the term before it to that one. `lines` are more
    lines for the head."""
    own = {f"{name}.{item}": i for i, (item, _, _) in enumerate(items)}
    terms = [it for _, said, body in items for it in (*said, *body)]
    references = list(dict.fromkeys(it for it in terms if isinstance(it, str)))
    names = list(dict.fromkeys([*own, *references, "label", *(it[0] for it in terms if isinstance(it, tuple))]))
    at = {it: i for i, it in enumerate(names)}
    body = b"ATB2" + uint(len(names)) + b"".join(blob(it.encode()) for it in names) + uint(0) + uint(len(references))
    body += b"".join(uint(4) + uint(own[it]) if it in own else uint(0) + uint(at[it]) for it in references) + uint(len(items))
    for item, said, rest in items:
        nodes = [
            bytes([1]) + uint(references.index(it)) + uint(0)
            if isinstance(it, str)
            else bytes([5]) + uint(at[it[0]]) + uint(1) + uint(1)
            if isinstance(it, tuple)
            else bytes([48]) + uint(at["label"]) + blob(it)
            for it in (*said, *rest)
        ]
        body += (
            uint(0)
            + uint(at[f"{name}.{item}"])
            + uint(0)
            + uint(len(said))
            + uint(len(nodes))
            + b"".join(nodes)
            + uint(len(said) - 1)
            + uint(len(nodes) - 1)
        )
    lines = [
        "antt-checked 98",
        f"module {name}",
        *lines,
        *(it if " " in it else f"import {it} - -" for it in imports),
        "shows 0",
        "reads complete 0 0",
        f"body {len(body)}",
    ]
    return "\n".join("--@ " + it for it in lines).encode() + b"\n" + body
