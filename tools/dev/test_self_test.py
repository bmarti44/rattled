#!/usr/bin/env python3
"""The compiler's test of itself, which begins before the compiler's verdict, with a small script in the compiler's place."""

import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "rattle/compiler/cli/verified/tests"
# It "compiles" itself to a copy of itself, as the real one does to a program that then writes the same bytes.
COMPILER = """#!/usr/bin/env bash
while [ $# -gt 1 ]; do level="$level $1"; shift; done
case "$level $1" in
  " mir"*) cat > /dev/null; echo mir ;;
  *) cat > /dev/null; cat "$0" ;;
esac
"""


def newer_bash():
    """macOS has version 3, which has no mapfile."""
    said = subprocess.run(["bash", "-c", "echo $BASH_VERSINFO"], capture_output=True, text=True)
    return int(said.stdout or 0) >= 4


@unittest.skipUnless(newer_bash(), "no bash from version 4 on")
class SelfTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.write("early", COMPILER)
        self.write("proved", COMPILER)
        self.write("bin/tar", "#!/bin/sh\necho sources\n")  # a Mac's lacks the options, and its `paste` wants a file
        self.write("bin/paste", '#!/bin/sh\nexec /usr/bin/paste "$@" -\n')
        self.write("crates", "std=library/std/src/lib.rt\nverified=compiler/main.rt,std\n")
        self.write("paths", "")

    def write(self, name, text):
        file = self.folder / name
        file.parent.mkdir(exist_ok=True)
        file.write_text(text)
        file.chmod(0o755)

    def run_script(self, name, names, *words):
        text = (FOLDER / name).read_text(encoding="utf-8")
        for old, new in names.items():
            self.assertIn(old, text)
            text = text.replace(old, new)
        self.assertNotRegex(text, r"(?<!\$)\{[a-z]+\}")
        self.write(name, text)
        env = {"PATH": f"{self.folder / 'bin'}:{os.environ['PATH']}", "TMPDIR": str(self.folder)}
        return subprocess.run(["bash", name, *words], cwd=self.folder, env=env, capture_output=True, text=True)

    def self_test(self, *words):
        return self.run_script("compiles_itself.sh", {"{crates}": "crates", "{paths}": "paths", "{program}": "./early"}, *words)

    def compared(self):
        return self.run_script("same_program.sh", {"{ran}": "ran", "{program}": "proved"})

    def test_the_program_that_ran_is_handed_on_and_is_the_proved_one(self):
        done = self.self_test("ran")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual((self.folder / "ran").read_bytes(), (self.folder / "early").read_bytes())
        self.assertEqual(self.compared().returncode, 0)
        left = {it.name for it in self.folder.iterdir()}
        self.assertEqual(left, {"bin", "crates", "paths", "early", "proved", "ran", "compiles_itself.sh", "same_program.sh"})

    def test_another_program_than_the_proved_one_is_red(self):
        """Each passes its own test. The older one could come from a cache or an archive, and it once had a verdict of its own."""
        for why, text in {
            "one byte more": COMPILER + "#",
            "an older compiler": COMPILER.replace("echo mir", "echo older mir"),
        }.items():
            with self.subTest(why):
                self.write("early", text)
                self.assertEqual(self.self_test("ran").returncode, 0)
                done = self.compared()
                self.assertEqual(done.returncode, 1)
                self.assertIn("error: the script ran another program than the one that is proved", done.stdout)

    def test_a_program_is_not_compared_with_itself(self):
        for link in (os.symlink, os.link):
            with self.subTest(link.__name__):
                (self.folder / "ran").unlink(missing_ok=True)
                link(self.folder / "proved", self.folder / "ran")
                done = self.compared()
                self.assertEqual(done.returncode, 1)
                self.assertIn("error: both names lead to one file", done.stdout)

    def test_neither_program_comes_from_a_cache_or_another_job(self):
        """If both were old, they could be equal. A step that isn't made by `actions_for` has no key to be taken with."""
        early = re.search(r"(?ms)^def compile_early\(.*?^\S", (ROOT / "rattle/tests/defs.bzl").read_text(encoding="utf-8"))[0]
        self.assertNotIn("actions_for", early + (FOLDER / "sources.bzl").read_text(encoding="utf-8"))
        kinds = re.search(r"(?m)^_PROOFS = (.*)$", (ROOT / "rattle/bazel/checked.bzl").read_text(encoding="utf-8"))[1]
        self.assertEqual(kinds, '["contracts", "typing", "theorem", "linked-theorem"]')
        for name in (
            "rattle/.bazelrc",
            ".github/workflows/tests.yml",
            *(f"tools/ci/{it}.py" for it in ("tests", "shares", "kept_proofs")),
        ):
            self.assertNotRegex((ROOT / name).read_text(encoding="utf-8"), "--(disk|remote)_cache", name)

    def test_without_a_proved_program_it_is_red(self):
        self.assertEqual(self.self_test("ran").returncode, 0)
        (self.folder / "proved").unlink()
        self.assertEqual(self.compared().returncode, 1)

    def test_a_compiler_that_fails_hands_nothing_on_so_its_proof_does_not_count(self):
        broken = {
            "at O3 it writes another program": COMPILER.replace("  *)", '  *-O3*) cat > /dev/null; cat "$0"; echo "#" ;;\n  *)'),
            "what it compiles writes other MIR": COMPILER.replace('cat "$0"', "sed 's/echo mir/echo other/' \"$0\""),
            "what it compiles always fails": COMPILER.replace('cat "$0"', "echo '#!/bin/sh'; echo exit 1"),
            "it always fails": "#!/bin/sh\nexit 1\n",
        }
        for why, text in broken.items():
            with self.subTest(why):
                self.write("early", text)
                self.write("proved", text)
                self.assertNotEqual(self.self_test("ran").returncode, 0)
                self.assertFalse((self.folder / "ran").exists())
                self.assertEqual(self.compared().returncode, 1)

    @unittest.skipUnless(shutil.which("timeout"), "no timeout, which Linux has")
    def test_a_script_that_hangs_ends_by_the_tests_own_limit(self):
        """It runs in a step of the build, and Bazel's limits are for tests only."""
        rule = (FOLDER / "sources.bzl").read_text(encoding="utf-8")
        command = re.search(r"(?m)^        command = '(.*)',$", rule)[1]
        (self.folder / "script.runfiles/main").mkdir(parents=True)
        for why, text, status in (
            ("it ends in time", 'echo it > "$1"', [0]),
            ("it hangs", 'sleep 30; echo it > "$1"', [124]),
            # `timeout` then ends by the same signal.
            ("it hangs, and doesn't end when told to", 'trap "" TERM; sleep 30; sleep 30; echo it > "$1"', [137, -9]),
        ):
            with self.subTest(why):
                self.write("script", f"#!/bin/bash\n{text}\n")
                (self.folder / "ran").unlink(missing_ok=True)
                words, began = ["bash", "-c", command, "", "script", "ran", "main", "1", "1"], time.monotonic()
                done = subprocess.run(words, cwd=self.folder, capture_output=True, text=True, timeout=25)
                self.assertIn(done.returncode, status, done.stderr)
                self.assertEqual((self.folder / "ran").exists(), status == [0])
                self.assertLess(time.monotonic() - began, 20)
        self.assertIn("arguments = [script.path, ran.path, ctx.workspace_name, str(_LIMIT), str(_GRACE)],\n", rule)
        limit, grace = map(int, re.search(r"(?m)^_LIMIT, _GRACE = (\d+), (\d+)$", rule).groups())
        self.assertIn('size = "enormous"', (FOLDER / "BUILD.bazel").read_text(encoding="utf-8"))  # Bazel's word for `eternal`
        limits = re.search(r"(?m)^test --test_timeout=(.*)$", (ROOT / "rattle/.bazelrc").read_text(encoding="utf-8"))[1]
        self.assertEqual((limit, grace), (int(limits.split(",")[3]), 15))  # Bazel waits 15 s for a test that it ends

    def test_on_another_target_it_hands_nothing_on(self):
        self.assertEqual(self.self_test().returncode, 0)

    def test_the_test_compares_wherever_it_ran_the_program_early(self):
        """Without this line Bazel would take the script's success for the test's."""
        rule = (FOLDER / "sources.bzl").read_text(encoding="utf-8")
        body = re.search(r"(?ms)^def _with_sources_impl\(ctx\):\n(.*?)^\S", rule)[1]
        self.assertIn("template = ctx.file._same, output = same, substitutions = names", body)
        self.assertIn("DefaultInfo(executable = same, runfiles = ctx.runfiles([ran, program]))", body)
        self.assertEqual(body.count("return "), 2)
        # With Bazel's usual reservation the large proofs, which want the whole machine, would wait for the script.
        self.assertIn('execution_requirements = {"resources:cpu:0": "", "resources:memory:0": ""}', body)


if __name__ == "__main__":
    unittest.main()
