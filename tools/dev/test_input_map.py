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

    def test_only_module_consumers_depend_on_the_transfer(self):
        labels = (im.tests.COMMAND, im.tests.PROGRAMS, im.tests.FIRST_PROGRAM, im.tests.OTHER_MODULE)
        self.files[im.VERDICT] = "names"

        def keys():
            graph = [{"sourceFile": {"name": "//tests/verdict:BUILD.bazel"}}]
            self.files["rattle/tests/verdict/BUILD.bazel"] = "suite"
            graph.extend(rule(label, "//tests/verdict:inputs", kind="sh_test") for label in labels)
            return im.graph(graph, labels, self.files, "compiler", "antt", "flags")

        for script in ("verdict_modules.py", "receipts.py"):
            for version in ("added", "changed"):
                before = keys()
                self.files["tools/ci/" + script] = version
                after = keys()
                self.assertEqual([k for k in labels if before[k] != after[k]], list(labels[:2]))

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

    def host(self, cpu="7763", cores=4, last=None, image="123", arch="x86_64", limit=300, pages=25, quotas=()):
        flags = sorted(im.tests.AVX512)
        records = []
        for i in range(cores):
            have = last if last is not None and i + 1 == cores else flags
            records.append(f"processor: {i}\nmodel name: {cpu}\ncpu family: 25\nmodel: 1\nstepping: 2\nflags: {' '.join(have)}")
        with (
            mock.patch.dict(im.os.environ, {"ImageOS": "ubuntu24", "ImageVersion": image}),
            mock.patch.object(im, "quotas", return_value=quotas),
            mock.patch.object(Path, "read_text", return_value="\n\n".join(records)),
            mock.patch.object(Path, "read_bytes", return_value=b"tool"),
            mock.patch.object(im.platform, "machine", return_value=arch),
            mock.patch.object(im.os, "sched_getaffinity", create=True, return_value=set(range(cores))),
            mock.patch.object(im.os, "sysconf", return_value=pages),
            mock.patch.object(im.resource, "getrlimit", return_value=(limit, limit)),
        ):
            return im.machine()

    def test_runner_diagnostics_and_requirements_are_separate(self):
        def key(host, label=OTHER):
            return im.runner_key(host, label, {TEST})

        first = self.host()
        self.assertEqual(first["cpu"], {"model name": "7763", "cpu family": "25", "model": "1", "stepping": "2"})
        self.assertIn("NPROC", first["requirements"]["limits"])
        for other in (self.host(cpu="9V74"), self.host(last=[]), self.host(cores=1), self.host(pages=5), first | {"cpu": {}}):
            self.assertNotEqual(other, first)
            self.assertEqual(key(first), key(other))
        for other in (self.host(image="321"), self.host(arch="arm64"), self.host(limit=2), self.host(quotas=[("memory.max", "8")])):
            self.assertNotEqual(key(first), key(other))
        label = "//tests/release:kept_test"
        self.assertNotEqual(key(first, label), key(self.host(cores=1), label))
        self.assertEqual(key(first, TEST), key(self.host(cpu="9V74"), TEST))
        for missing in im.tests.AVX512:
            with self.assertRaisesRegex(ValueError, "missing processor features"):
                key(self.host(last=im.tests.AVX512 - {missing}), TEST)

    def test_processor_feature_is_checked_where_the_test_passed(self):
        capable, other = self.host(), self.host(last=[])
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            im.save(folder / "host-1.json", other)
            im.save(folder / "results-1-of-1.json", {TEST: {"status": "PASSED"}})
            with self.assertRaises(ValueError):
                im.produced(self.first, folder, {}, 1, {TEST})
            retried = {TEST: {"status": "PASSED"}}
            im.save(folder / "results-1-of-1.json", {TEST: {"status": im.tests.NOT_RUN}})
            with mock.patch.object(im, "machine", return_value=other), mock.patch.object(im, "save"), self.assertRaises(ValueError):
                im.produced(self.first, folder, retried, 1, {TEST})
            with mock.patch.object(im, "machine", return_value=capable), mock.patch.object(im, "save") as save:
                after = im.produced(self.first, folder, retried, 1, {TEST})
                save.assert_called_once_with("host-rest.json", capable)
            im.save(folder / "host-1.json", capable)
            im.save(folder / "results-1-of-1.json", {TEST: {"status": "PASSED"}})
            self.assertEqual(after, im.produced(self.first, folder, {}, 1, {TEST}))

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
