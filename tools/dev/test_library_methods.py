#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What could let a method that Rust lacks go unnoticed."""

import contextlib
import io
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import library_methods

SOURCE = """
pub trait Future: Sized {}
pub trait Future<level m> {
    fn poll(&pin mut self) -> Poll<u8>
        requires { x };
    final fn finish(pin self) {}
}
macro_rules! more {
    ($($T:ident)*) => {$(
        impl<A> $T<A> {
            pub fn $name(self) {}
        }
    )*}
}
impl<'a, T: Fn() -> u8> MutSlice<'a, T> {
    pub const fn first<F: FnOnce(T) -> u8>(
        &'a mut self,
        f: F,
    ) {}
    fn private(&self) {}
    pub fn not_a_method(it: u8) {}
}
impl<T> *const T {
    pub fn cast(self) {}
}
impl [T; 2] {
    pub fn pair(&self) {}
}
impl Clone for Vec<u8> {
    fn clone(&self) -> Self {}
}
"""


class Methods(unittest.TestCase):
    def test_each_form_of_a_method_is_found(self):
        found = {("Future", "poll"), ("Future", "finish"), ("$T", "$name"), ("MutSlice", "first"), ("$pointer", "cast")}
        self.assertEqual(set(library_methods.methods_in(SOURCE)), found | {("impl [T; 2]", "pair")})

    def test_the_list_can_be_read(self):
        ours, listed = library_methods.listed_in(library_methods.LIST.read_text(encoding="utf-8"))
        self.assertIn("Arena", ours)
        self.assertIn("try_push", listed["Vec"])
        self.assertIn("finish", listed["Future"])

    def test_only_an_error_about_the_name_counts(self):
        for code, refused in (({"code": "E0658"}, {"b"}), (None, {"b"}), ({"code": "E0282"}, set())):
            error = {"level": "error", "code": code, "spans": [{"line_start": 2, "is_primary": True}]}
            results = [mock.Mock(stderr=json.dumps(error)), mock.Mock(stderr="")]
            with mock.patch.object(subprocess, "run", side_effect=results):
                self.assertEqual(library_methods.compiling(["a", "b"]), {"a", "b"} - refused)

    def run_with(self, methods, listed, lacked, ours=frozenset()):
        """Whether the script fails, and what it prints, if Rust refuses the lines that `lacked` matches."""
        with (
            mock.patch.object(library_methods, "methods_of", return_value=methods),
            mock.patch.object(library_methods, "listed_in", return_value=(ours, listed)),
            mock.patch.object(library_methods, "compiling", lambda lines: {it for it in lines if not lacked.search(it)}),
            contextlib.redirect_stdout(io.StringIO()) as told,
            self.assertRaises(SystemExit) as ended,
        ):
            library_methods.main()
        return bool(ended.exception.code), told.getvalue()

    def test_wrong_rows_fail(self):
        methods = {("Vec", "push"), ("Vec", "try_push"), ("Vec", "close"), ("$Handle", "write_fmt")}
        listed = {"Vec": {"push", "close", "gone"}, "Stdout": {"write_fmt"}, "Stderr": {"write_fmt"}}
        fails, told = self.run_with(methods, listed, re.compile("try_push|close|write_fmt"))
        self.assertTrue(fails)
        locks = ('("StdoutLock", &["write_fmt"])', '("StderrLock", &["write_fmt"])')
        for part in ('("Vec", &["try_push"])', "Vec::push,", "Vec::gone,", *locks):
            self.assertIn(part, told)
        for part in ("Vec::close", '("Stdout",', "Stdout::write_fmt"):
            self.assertNotIn(part, told)

    def test_a_name_that_nobody_decided_about_fails(self):
        methods, lacked = {("Vec", "push"), ("Fresh", "start")}, re.compile("Fresh")
        fails, told = self.run_with(methods, {}, lacked)
        self.assertTrue(fails)
        self.assertIn("Not in Rust: Fresh.", told)
        self.assertEqual(self.run_with(methods, {}, lacked, ours={"Fresh"})[0], False)
        with mock.patch.dict(library_methods.UNMET, {"Fresh": "nothing gives one"}):
            self.assertEqual(self.run_with(methods, {}, lacked)[0], False)

    def test_a_name_in_a_prelude_is_met(self):
        with mock.patch.dict(library_methods.UNMET, {"ExtendZeroed": "wrong"}):
            fails, told = self.run_with({("ExtendZeroed", "extend_zeroed")}, {}, re.compile("ExtendZeroed"))
        self.assertTrue(fails)
        self.assertIn("Not in Rust: ExtendZeroed.", told)


if __name__ == "__main__":
    unittest.main()
