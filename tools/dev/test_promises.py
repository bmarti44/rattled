#!/usr/bin/env python3
"""A promise that is taken back is listed, and a new one isn't."""

import unittest

from promises import taken_back

VEC = """
#![never_panics]
#![targets("x86_64-linux")]

pub trait Branded<R> {
    ghost lock_limit: { N } = { 0 };

    fn run(self, sizes: [u8; 4]) -> R
        requires { lock_limit ≤ this-call.lock_limit };
}

#[derive(Drop)]
pub struct Range {
    end: usize,
}

/// At most `ensures { 3 }`.
#[total] // it ends
pub fn at(&self, index: usize) -> &T
    requires { index < length self.now }
    ensures value {
        (i : N) -> at { i } self.now
    }
{
    while index > 3 { always { index < 9 } self.first("// {", r#"a " {"#, '{') }
}

fn helper() {}

macro_rules! getter {
    ($get:ident) => {
        pub fn $get() {}
    };
}

pub struct All;
"""
BUILD = """
rattle_library(
    name = "std",
    deps = ["//a"],
    unproved = ["io-error"],
)

theorem_test(
    name = "std_theorem",
    crate = ":std",
)

test_suite(
    name = "proved",
    tests = ["//a:theorem", "//b:theorem"],
)

[
    errors_test(
        name = src + "_test",
        src = src,
    )
    for src in glob(["*.rt"])
]
"""
HERE = "rattle/library/vec.rt"


def listed(old, new, text=VEC, file=HERE):
    assert text.count(old) == 1, old
    return list(taken_back(file, text, text.replace(old, new)))


class TakenBack(unittest.TestCase):
    def test_a_weaker_contract(self):
        at, helper, run, get = ([f"the contract of {name} in {HERE}"] for name in ("at", "helper", "run", "get"))
        self.assertEqual(listed("#[total] ", ""), at)
        self.assertEqual(listed("(i : N)", "(i : Empty)"), at)
        self.assertEqual(listed("requires { index", "// requires { index"), at)
        self.assertEqual(listed("    ensures value {", "    requires { false }\n    ensures value {"), at)
        self.assertEqual(listed("fn at", "fn other"), at)
        self.assertEqual(listed(" ≤ this", " < this"), run)
        for part in ("requires { false }", "total_if { false }", "panics_only_if { true }", "ghost never: { false }"):
            self.assertEqual(listed("fn helper() {}", f"fn helper()\n    {part}\n{{}}"), helper)
        self.assertEqual(listed("fn helper", "#[partial]\nfn helper"), helper)
        self.assertEqual(listed("fn helper", "#[inline] #[partial] fn helper"), helper)
        self.assertEqual(listed("fn $get()", "fn $get()\n    spec partial { true }\n"), get)

    def test_what_stands_outside_of_functions(self):
        found = [f"a mark or a ghost declaration in {HERE}"]
        self.assertEqual(listed("#![never_panics]\n", ""), found)
        self.assertEqual(listed("{ 0 };", "{ 1 };"), found)
        self.assertEqual(listed("{ N }", "{ false }"), found)
        self.assertEqual(listed("#![never_panics]", "#![never_panics]\n#![dialect(Rust)]"), found)
        self.assertEqual(listed("x86_64", "arm64"), found)
        self.assertEqual(listed("#[derive(Drop)]", "#[partial]\n#[derive(Drop)]"), found)
        self.assertEqual(listed("pub struct All;", "#[partial]\npub struct All;"), found)

    def test_what_takes_nothing_back(self):
        self.assertEqual(listed("while index > 3 { always { index < 9 }", "while index > 4 { always { index < 8 }"), [])
        self.assertEqual(listed("fn helper() {}", ""), [])
        self.assertEqual(listed("fn helper() {}", "fn helper()\n    ensures { true }\n{}"), [])
        self.assertEqual(listed("fn helper() {}", "fn helper() {}\n\nghost more = { 1 };\n\nfn new()\n    requires { x }\n{}"), [])
        self.assertEqual(listed("#![never_panics]", "#![never_panics]\n#![total]"), [])
        self.assertEqual(listed("requires { index", "requires {  index"), [])
        self.assertEqual(listed("At most `ensures { 3 }`", "At most 4"), [])

    def test_a_constant_that_contracts_name(self):
        old = "pub const LIMIT: [u8; 2] = [\n    1,\n    2,\n];\nconst OTHER: u8 = 3;\n"
        found = ["the contracts that rest on LIMIT in rattle/a.rt"]
        for new in (old.replace("1,", "7,"), old.replace("u8; 2", "u16; 2"), old.replace("LIMIT", "BOUND"), ""):
            self.assertEqual(list(taken_back("rattle/a.rt", old, new, lambda: {"LIMIT"})), found)
        self.assertEqual(list(taken_back("rattle/a.rt", old, old.replace("3", "4").replace("    1", "  1"), lambda: {"LIMIT"})), [])
        self.assertEqual(list(taken_back("rattle/a.rt", old, "", lambda: {"MORE"})), [])
        two = "impl A for B {\n    const LIMIT: u8 = 1;\n}\nimpl A for C {\n    const LIMIT: u8 = 2;\n}\n"
        self.assertEqual(list(taken_back("rattle/a.rt", two, two.replace("1", "7"), lambda: {"LIMIT"})), found)

    def test_a_problem_that_blocks_a_release(self):
        file, head = "docs/known-problems.csv", "id,problem,source,silent,blocks_1.0,phase,status,closed_by\n"
        old = head + 'S1,"It hangs, at times.",here,no,yes,6,open,\nP1,It is slow.,here,no,no,11,open,\n'
        found = [f"S1, which blocks 1.0, in {file}"]
        for new in (old.replace("open", "limit"), old.replace("yes", "no"), old.replace("open", "split"), head):
            self.assertEqual(list(taken_back(file, old, new)), found)
        for new in (
            old.replace("open", "fixed"),
            old.replace("open", "refused"),
            old.replace("hangs", "stops"),
            old + "S2,x,x,no,no,-,limit,x\n",
        ):
            self.assertEqual(list(taken_back(file, old, new)), [])

    def test_files_that_only_promise(self):
        for file in (
            "rattle/library/std/specs/Vec.antt",
            "antt/fixtures/reject/x.antt",
            "rattle/tests/errors/x/expected",
            "rattle/library/third_party/rust/std/specs/Vec.antt",
            "rattle/compiler/backend/abi/layout/usable/src/Proofs/Theorems.antt",
            "rattle/compiler/backend/passes/prune/pass/selected/stdout",
        ):
            self.assertEqual(listed("fn at", "fn to", file=file), [file])
        self.assertEqual(listed("fn at", "fn to", file="rattle/library/std/proofs/Vec.antt"), [])

    def test_builds_that_prove_or_test_less(self):
        def target(old, new):
            return "".join(listed(old, new, BUILD, "rattle/a/BUILD.bazel"))

        std = "the target 'std' in rattle/a/BUILD.bazel"
        self.assertEqual(target('"io-error"', '"io-error", "time"'), std)
        for word in ("proved = False", "proves_on_build = False", 'axioms = ["Prim.Axiom.lem"]', 'unproved_tests = ["a"]'):
            self.assertEqual(target('["//a"],\n', f'["//a"],\n    {word},\n'), std)
        self.assertEqual(target(', "//b:theorem"', ""), std.replace("std", "proved"))
        self.assertEqual(target("theorem_test(", "rattle_binary("), std.replace("std", "std_theorem"))
        self.assertEqual(target('crate = ":std"', 'crate = ":core"'), std.replace("std", "std_theorem"))
        self.assertEqual(target('glob(["*.rt"])', 'glob(["*.rt"], exclude = ["x.rt"])'), std.replace("'std'", "src + '_test'"))
        self.assertEqual(target('"//a"]', '"//a", "//c"]'), "")
        self.assertEqual(target("\nrattle_library(", '\nrattle_test(name = "new")\n\nrattle_library('), "")


if __name__ == "__main__":
    unittest.main()
