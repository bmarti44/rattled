#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Checks that extras.rt lists each method of our library that Rust's library lacks.

    tools/ci/library_methods.py    asks the `rustc` in PATH, and has to run on Linux

A method that is missing there silently hides a program's own method of that name. Rust has a method if
`Type::name` or `Trait::name` compiles, with the traits of its prelude in scope and without unstable features.

A type or a trait whose name Rust lacks fails until somebody decides about it: it belongs in OURS there, or in
IN_RUST or UNMET here. Each list goes by the name alone, so a second type of that name goes unnoticed. What this
can't ask is printed: methods that a macro names.

A listed method that Rust has, or that our library lacks, fails too. It goes unnoticed for a type some of whose
methods a macro names, such as `f32`, and in OURS. It can only refuse a right program.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

RATTLE = Path(__file__).resolve().parents[2] / "rattle"
LIST = RATTLE / "compiler/typeck/src/checker/methods/extras.rt"
MODULES = """
    alloc any array backtrace borrow boxed cell char clone cmp collections collections::binary_heap
    collections::btree_map collections::btree_set collections::hash_map collections::hash_set collections::linked_list
    collections::vec_deque convert env error ffi fmt fs future hash io iter marker mem net num ops option os::fd
    os::linux::fs os::linux::net os::unix::ffi os::unix::fs os::unix::net os::unix::process panic path pin process ptr rc
    result slice str string sync sync::atomic sync::mpsc task thread time vec
"""
# What Rust calls a type or a trait of ours that has another name there, or a macro's. A + stands for a space.
IN_RUST = {
    "RefStr StrExt AsStr": "str",
    "BoxStr IntoString": "Box<str> str",
    "RcStr": "std::rc::Rc<str>",
    "ArcStr $Text $Slice $plain": "std::sync::Arc<str>",
    "CowStr": "std::borrow::Cow<'_,str>",
    "CowSlice": "std::borrow::Cow<'_,[u8]>",
    "RefSlice MutSlice Sort LooseSort Concat Join JoinSlices Repeat ToVec": "[u8] [&str] [Vec<u8>] [[u8;1]]",
    "AsSlice AsMutSlice": "[u8]",
    "BoxSlice": "Box<[u8]> [u8]",
    "RcSlice": "std::rc::Rc<[u8]>",
    "ArcSlice": "std::sync::Arc<[u8]>",
    "ArcWeakSlice ArcWeakStr RcWeakSlice RcWeakStr $weak $Weak": "std::sync::Weak<u8>",
    "ToAsciiCase": "[u8] str",
    "RefPath BoxPath AsPath $Ref": "std::path::Path",
    "RefOsStr AsOsStr": "std::ffi::OsStr",
    "RefCStr": "std::ffi::CStr",
    "PinBox PinBoxDyn": "std::pin::Pin<Box<u8>>",
    "BoxDyn RefDyn MutDyn Downcast": "Box<dyn+std::any::Any> dyn+std::any::Any",
    "DowncastRef DowncastMut": "dyn+std::any::Any",
    "RcDyn": "std::rc::Rc<dyn+std::any::Any>",
    "ArcDyn": "std::sync::Arc<dyn+std::any::Any+Send+Sync>",
    "Unwrap UnwrapErr Expect ExpectErr": "Option<u8> Result<u8,u8>",
    "RefMutex": "std::sync::Mutex<u8>",
    "RefRwLock": "std::sync::RwLock<u8>",
    "RefRefCell": "std::cell::RefCell<u8>",
    "Atomic": "std::sync::atomic::AtomicU8 std::sync::atomic::AtomicBool std::sync::atomic::AtomicPtr<u8>",
    "Merged": "std::collections::btree_set::Union<'_,u8>",
    "LooseMap": "std::collections::HashMap<u8,u8>",
    "$T $Signed $Unsigned": "i32 u32 f64",
    "$Range": "std::ops::Range<u8> std::ops::RangeInclusive<u8>",
    "$pointer": "*const+u8 *mut+u8",
    "$Handle": "std::io::Stdout std::io::Stderr std::io::StdoutLock<'_> std::io::StderrLock<'_>",
    "LooseIterator $Walk": "Iterator",
    "Peeking": "std::iter::Peekable<std::vec::IntoIter<u8>>",
    "LooseOrd": "Ord",
    "LoosePartialOrd": "PartialOrd",
    "LoosePartialEq": "PartialEq",
    "LooseHash": "std::hash::Hash",
    "LooseRangeBounds": "std::ops::RangeBounds",
    "LooseBuildHasher": "std::hash::BuildHasher",
    "DerefStr DerefSlice DerefUnsized": "std::ops::Deref",
    "DerefSliceMut DerefUnsizedMut": "std::ops::DerefMut",
    "BorrowStr BorrowSlice": "std::borrow::Borrow",
    "BorrowMutSlice": "std::borrow::BorrowMut",
    "bool char f32 f64 i8 i16 i32 i64 i128 isize u8 u16 u32 u64 u128 usize": "",
}
IN_RUST = {ours: rust.split() or [ours] for names, rust in IN_RUST.items() for ours in names.split()}
IN_RUST |= {f"impl &'a {it}(dyn Any + 'b)": ["dyn+std::any::Any"] for it in ("", "mut ")} | {"impl [T; N]": ["[u8;1]"]}
IN_RUST |= {"impl &'a pin mut T": ["std::pin::Pin<&mut+u8>"], "pub trait $name": ["std::fmt::Binary", "std::fmt::LowerExp"]}
# What no program meets that stable Rust accepts, and why. A trait is met by a glob of a module that Rust has, such as
# `use std::vec::*`, and a type also by a function that Rust has.
UNMET = {
    "SimdFloat SimdInt SimdOrd SimdPartialEq SimdPartialOrd SimdUint StdFloat": "in `std::simd`, which is unstable",
    "Elementary Select ToBytes": "in `std::simd`, which is unstable",
    "Pattern": "in `std::str::pattern`, which is unstable",
    "AnyArguments Pieces Printer": "in `pieces` and `printing` of `std::fmt`, modules that Rust lacks",
    "Logged Stream": "in `std::fs::logged`, a module that Rust lacks",
    "Name Resolver": "in `std::net::dns`, a module that Rust lacks",
    "Branded": "in `std::sync::promise`, a module that Rust lacks",
    "FloatCast": "in `std::num::casts`, a module that Rust lacks",
    "Magnitude": "in `core::str::print_float`, a module that Rust lacks",
    "Order": "in `core::slice::sort`, which is unstable",
    "RefTail Table": "in `core::object`, a module that Rust lacks",
    "LocationText": "in `core::panicking`, and only `Location::text` gives one, which Rust lacks",
    "MaybeNan": "a type that a program has to name to get one",
    "Outline": "only `Error::error_outline` gives one, which Rust lacks",
    "RawMap": "private to `std`",
    "$name": "a thread local of `access`, a crate for the library alone",
}
UNMET = {name: reason for names, reason in UNMET.items() for name in names.split()}
# Rust knows the name if it only asks for a type, sees two such methods, or forbids the call of a destructor.
KNOWN = {"E0034", "E0040", "E0282", "E0283", "E0284", "E0790"}

HEADER = re.compile(r"^( *)(pub )?(?:unsafe )?(impl|trait)\b(?![^\n]*\{\}$)[^{]*", re.MULTILINE)
METHOD = r"^{}    {}(?:(?:const|unsafe|async|final) )*fn (\$?\w+)(?:<.*?>)?\(\s*(?:&(?:'\w+ )?)?(?:pin |const |mut |move )*self\b"


def methods_in(source):
    """Each public method that takes `self`, with the type or the trait that it is written in."""
    source = re.sub(r"//.*", "", source)
    for start in HEADER.finditer(source):
        indent, public, kind = start.groups()
        header = re.sub(r"[-=]>", "", re.split(r"\bwhere\b", start[0])[0])
        while (shorter := re.sub(r"<[^<>]*>|\$\([^()]*\)[?*]?", "", header)) != header:
            header = shorter
        # An impl of a trait has only the trait's methods.
        if " for " in header if kind == "impl" else not public:
            continue
        named = re.search(r"\btrait (\w+)|\bimpl\s+(?:(\*)(?:const|mut) )?(?:\w+::)*(\$?\w+)", header)
        name = ("$pointer" if named[2] else named[1] or named[3]) if named else " ".join(header.split())
        pattern = re.compile(METHOD.format(indent, "pub " if kind == "impl" else ""), re.MULTILINE)
        for method in pattern.finditer(source, start.end(), source.find(f"\n{indent}}}", start.end())):
            yield name, method[1]


def methods_of(library):
    found = set()
    for folder, _, files in os.walk(library, followlinks=True):
        if not {"third_party", "tests", "proofs", "specs"} & set(Path(folder).relative_to(library).parts):
            for name in files:
                if name.endswith(".rt"):
                    found.update(methods_in((Path(folder) / name).read_text(encoding="utf-8")))
    return found


def listed_in(source):
    """The names whose methods are all listed, and the listed methods of each other."""
    ours, methods = (re.search(rf"const {it}.*?\[\n(.*?)\n\];", source, re.DOTALL)[1] for it in ("OURS", "METHODS"))
    rows = re.findall(r'\("([$\w]+)", &\[(.*?)\]\)', methods, re.DOTALL)
    return set(re.findall(r"\w+", ours)), {name: set(re.findall(r"\w+", row)) for name, row in rows}


def compiling(lines):
    """Those of the lines that Rust accepts. An error can hide others, so it asks until there is none."""
    lines = list(lines)
    with tempfile.TemporaryDirectory() as folder:
        while True:
            Path(folder, "ask.rs").write_text("\n".join([*lines, "fn main() {}\n"]), encoding="utf-8")
            command = ["rustc", "--edition=2024", "--error-format=json", "--emit=metadata", "-Awarnings", "ask.rs"]
            result = subprocess.run(command, cwd=folder, stderr=subprocess.PIPE, text=True)
            wrong = set()
            for error in map(json.loads, result.stderr.splitlines()):
                # One without a code is of the syntax, or counts the others and has no span.
                if error["level"] == "error" and (error["code"] or {}).get("code") not in KNOWN:
                    wrong.update(span["line_start"] - 1 for span in error["spans"] if span["is_primary"])
            if not wrong:
                return set(lines)
            if not wrong <= set(range(len(lines))):
                sys.exit(result.stderr)
            lines = [it for index, it in enumerate(lines) if index not in wrong]


def main():
    ours, listed = listed_in(LIST.read_text(encoding="utf-8"))
    methods = {it for it in methods_of(RATTLE / "library") if it[0] not in ours}
    names = sorted({name for name, _ in methods} - IN_RUST.keys())
    preludes = " ".join((RATTLE / "library" / it / "src/prelude.rt").read_text(encoding="utf-8") for it in ("core", "std"))
    places = defaultdict(list, IN_RUST)
    ways = [(it, f"std::{module}::{it}") for it in names if it.isidentifier() for module in re.findall(r"\S+", MODULES)]
    uses = {f"use {path} as _;": (name, path) for name, path in ways}
    for line in compiling(uses):
        places[uses[line][0]].append(uses[line][1])

    asked = {}
    for name, method in sorted(it for it in methods if "$" not in it[1]):
        for place in places.get(name, []):
            path = place if re.fullmatch(r"[\w:]+", place) else f"<{place.replace('+', ' ')}>"
            asked[f"fn ask{len(asked)}() {{ let _ = {path}::r#{method}; }}"] = (name, method)
    lacking = set(asked.values()) - {asked[line] for line in compiling(asked)}
    missing = defaultdict(list)
    for name, method in sorted(lacking):
        # A macro writes the same methods for each of its types, and each needs its row.
        for owner in [re.sub("<.*", "", it).split("::")[-1] for it in places[name]] if "$" in name else [name]:
            if method not in listed.get(owner, ()):
                missing[owner].append(method)

    # A macro's methods are the only ones that may be listed without having been asked.
    by_macro = {name for name, method in methods if "$" in method} | {it for name, it in lacking if "$" in name}
    known = {it for name, row in listed.items() for it in ((name, method) for method in row)} - lacking
    wrong = sorted(it for it in known if it in asked.values() or not by_macro & set(it))
    unknown = [it for it in names if not places.get(it)]
    # Every program meets what is in a prelude.
    undecided = [it for it in unknown if it not in UNMET or it in re.findall(r"\w+", preludes)]

    print("Named by a macro:", *sorted("::".join(it) for it in methods if "$" in it[1]))
    print(f"Rust has {len(set(asked.values())) - len(lacking)} of the other methods, and lacks {len(lacking)}.")
    for name, row in missing.items():
        print(f'Add to {LIST.name}: ("{name}", &[{", ".join(json.dumps(it) for it in row)}]),')
    for name, method in wrong:
        print(f"Take out of {LIST.name}: {name}::{method}, which Rust has or our library lacks")
    for name in undecided:
        print(f"Not in Rust: {name}. Add it to OURS in {LIST.name} if a program for stable Rust can meet it, as after a")
        print("    glob import. If not, add it to UNMET in this script, or to IN_RUST if Rust has it by another name")
    sys.exit(bool(missing or wrong or undecided))


if __name__ == "__main__":
    main()
