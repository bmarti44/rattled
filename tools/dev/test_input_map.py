# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Faults in the source closure and in the union of old and new results."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import input_map as im  # noqa: E402

TEST, OTHER = "//top:case", "//top:plain"


def rule(name, *sources, flags="", kind="filegroup", output=None):
    attr = {"name": "flags", "explicitlySpecified": True, "stringValue": flags}
    return {
        "rule": {
            "name": name,
            "ruleClass": kind,
            "ruleInput": list(sources),
            "attribute": [attr],
            "ruleOutput": [] if output is None else [output],
        }
    }


def rows(flags="", deps=()):
    return [
        {"sourceFile": {"name": "//top:BUILD.bazel", "subinclude": ["//top:rules.bzl"]}},
        rule("//top:producer", "//top:a", "//:build/rattle", "@antt_src//:antt", *deps, flags=flags, output="//top:generated"),
        rule(TEST, "//top:generated", kind="sh_test"),
        rule(OTHER, "//top:plain.txt"),
    ]


class Inputs(unittest.TestCase):
    def setUp(self):
        self.files = {"rattle/top/" + k: "100644 blob first" for k in ("BUILD.bazel", "rules.bzl", "plain.txt", "a", "b")}
        self.first = self.keys()

    def keys(self, rules=None, compiler="a", antt="b", command="same"):
        return im.graph(rows() if rules is None else rules, [TEST, OTHER], self.files, compiler, antt, command)

    def test_generated_input_and_tool_reach_just_their_consumers(self):
        for new in [self.keys(compiler="c"), self.keys(antt="c"), self.keys(rows("more")), self.keys(rows(deps=["//top:b"]))]:
            self.assertNotEqual(self.first[TEST], new[TEST])
            self.assertEqual(self.first[OTHER], new[OTHER])
        self.files["rattle/top/a"] = "100755 blob second"
        self.assertNotEqual(self.first[TEST], self.keys()[TEST])
        self.assertEqual(self.first[OTHER], self.keys()[OTHER])

    def test_missing_input_cannot_get_a_key(self):
        del self.files["rattle/top/a"]
        with self.assertRaises(ValueError):
            self.keys()

    def test_order_and_unrelated_files(self):
        self.files["README.md"] = "doc edit"
        self.assertEqual(self.keys(reversed(rows())), self.first)
        self.assertNotEqual(self.keys(command="different options or limits")[TEST], self.first[TEST])
        for name in ("BUILD.bazel", "rules.bzl"):
            with mock.patch.dict(self.files, {"rattle/top/" + name: "changed"}):
                self.assertTrue(all(v != self.first[k] for k, v in self.keys().items()))

    def test_inputs_of_the_private_copy(self):
        self.files[im.VERDICT] = "names"
        self.files["rattle/verdict.sh"] = "old"
        graph = [*rows(), rule(TEST, "//tests/verdict:inputs", kind="sh_test")]
        old = self.keys(graph)
        self.files["rattle/verdict.sh"] = "new"
        self.assertNotEqual(old[TEST], self.keys(graph)[TEST])
        self.assertEqual(old[OTHER], self.keys(graph)[OTHER])

    def test_directory_link_counts_its_destination_and_cannot_escape(self):
        self.files["rattle/linked"] = "120000 blob link"
        with mock.patch("os.readlink", return_value="top"):
            before = im.source(self.files, "rattle/linked/a")
            self.files["rattle/top/a"] = "new"
            self.assertNotEqual(im.source(self.files, "rattle/linked/a"), before)
        with mock.patch("os.readlink", return_value="../../elsewhere"), self.assertRaises(ValueError):
            im.source(self.files, "rattle/linked/a")

    def test_old_and_new_are_disjoint_complete_and_green(self):
        ok = {TEST: {"status": "PASSED"}}
        kept = {OTHER: [1, *self.first[OTHER]]}
        self.assertEqual(im.tally(self.first, ok, {}, kept), 1)
        for bad in ({}, {TEST: [1, *self.first[TEST]], **kept}, {OTHER: [1, "BUILT", "wrong"]}):
            with self.assertRaises(ValueError):
                im.tally(self.first, ok, {}, bad)
        for bad in ("NO RESULT", "FAILED", "BUILT", im.tests.NOT_RUN):
            with self.assertRaises(ValueError):
                im.tally(self.first, {TEST: {"status": bad}}, {}, kept)
        self.assertEqual(im.tally(self.first, {TEST: {"status": im.tests.NOT_RUN}}, ok, kept), 1)

    def test_no_shadowed_result(self):
        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=im.tests.unique)

    def test_verdict_copy_contains_no_history_or_outside_link(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            tree = root / "before"
            tree.mkdir()

            def git(*args):
                return subprocess.check_output(
                    ["git", "-c", "commit.gpgsign=false", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],
                    cwd=tree,
                )

            git("init", "-q")
            (tree / im.VERDICT).parent.mkdir(parents=True)
            (tree / im.VERDICT).write_text("in\n")
            (tree / "in").mkdir()
            (tree / "in/file").write_text("proof")
            (tree / "unrelated").write_text("outside")
            git("add", "-A")
            git("commit", "-qm", "first")
            for name in ("good", "missing", "link"):
                copy = root / name
                copy.mkdir()
                if name == "missing":
                    (tree / im.VERDICT).write_text("not-there\n")
                if name == "link":
                    (tree / im.VERDICT).write_text("in\n")
                    (tree / "in/bad").symlink_to("../../outside")
                    git("add", "-A")
                    git("commit", "-qm", "link")
                step = subprocess.run(["bash", ROOT / "rattle/tests/verdict/copy.sh", tree, copy], capture_output=True)
                if name == "good":
                    self.assertEqual(step.returncode, 0, step.stderr)
                    self.assertEqual((copy / "in/file").read_text(), "proof")
                    self.assertFalse((copy / "unrelated").exists())
                    self.assertFalse((copy / ".git/objects/info/alternates").exists())
                else:
                    self.assertNotEqual(step.returncode, 0)

    def test_machine_image_kind_features_limits_and_memory_are_inputs(self):
        def host(image="123", cpu="7763", flags="a b", cores=4, pages=25, limit=300):
            cpuinfo = f"model name : {cpu}\nflags: {flags}\n"
            with (
                mock.patch.dict(im.os.environ, {"ImageOS": "ubuntu24", "ImageVersion": image}),
                mock.patch.object(Path, "read_text", return_value=cpuinfo),
                mock.patch.object(Path, "read_bytes", return_value=b"tool"),
                mock.patch.object(im.os, "sched_getaffinity", create=True, return_value=set(range(cores))),
                mock.patch.object(im.os, "sysconf", return_value=pages),
                mock.patch.object(im.resource, "getrlimit", return_value=(limit, limit)),
            ):
                return im.machine()

        self.assertEqual(host(), host(flags="b a"))
        self.assertEqual(
            len({host(), host(image="321"), host(cpu="9V74"), host(flags="a"), host(cores=2), host(pages=5), host(limit=2)}), 7
        )

    def test_job_commands_and_checks_exist_and_change_the_key(self):
        key = im.settings()
        for job in ["compiler", "same-compiler", "compile-antt", "model", "arm64", "macos-std", "antt"]:
            self.assertTrue(im.invocation(job))
        with mock.patch.object(im, "invocation", return_value=["run: replace one command"]):
            self.assertNotEqual(im.settings(), key)
        with mock.patch.object(im, "semantics", return_value={}):
            self.assertNotEqual(im.settings(), key)

    def test_add_remove_and_edit_locks(self):
        roots = {"rattle/MODULE.bazel.lock", "rattle/.bazelrc"}
        for root in roots:
            for change in ["new", "replaced"]:
                before = im.select(self.files, roots)
                self.files[root] = change
                self.assertNotEqual(im.select(self.files, roots), before)
