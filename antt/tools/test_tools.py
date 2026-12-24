#!/usr/bin/env python3
"""Tests of the tools and scripts here that have no cases of their own. devloop.sh runs them. They need no antt."""

import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ANTT = Path(__file__).resolve().parents[1]


class Tools(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.at = Path(folder.name).resolve()

    def write(self, name, text="", mode=0o644):
        file = self.at / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        file.chmod(mode)
        return file

    def run_tool(self, tool, *arguments, **variables):
        """Runs the tool in the test's own folder, and gives its exit status and what it printed."""
        by = "bash" if str(tool).endswith(".sh") else sys.executable
        command = [by, ANTT / tool, *arguments]
        done = subprocess.run(
            command, cwd=self.at, env=os.environ | variables, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
        )
        return done.returncode, done.stdout

    def test_a_copy_does_not_delete_its_source(self):
        for copy in ("libraries/lib", "libraries", "libraries/lib/copy"):
            with self.subTest(copy):
                file = self.write("libraries/lib/Lib.antt")
                status, said = self.run_tool("tools/call-twins/tree.py", file.parent, copy)
                self.assertEqual((status, file.exists()), (1, True), said)

    def test_a_mistyped_check_writes_nothing(self):
        for tool in ("carry-nat/carry_nat.py", "carry-text/carry_text.py"):
            for arguments in ([ANTT, "--chek"], ["--chek"], [ANTT, "--check", ANTT]):
                with self.subTest(tool, arguments=arguments):
                    status, said = self.run_tool(f"tools/{tool}", *arguments)
                    self.assertEqual((status, "Run from the antt folder" in said), (1, True), said)

    def test_a_relative_work_folder_is_the_callers(self):
        self.write("library/Cubical/A.agda")
        library = self.write("library/cubical.agda-lib")
        for program in ("cargo", "release/agda2antt", "release/antt"):
            self.write(f"bin/{program}", "#!/bin/sh\n", 0o755)
        variables = {"PATH": f"{self.at}/bin:{os.environ['PATH']}", "CARGO_TARGET_DIR": str(self.at / "bin")}
        status, said = self.run_tool("port/cubical/regen.sh", "work", CUBICAL_AGDA_LIB=str(library), **variables)
        self.assertEqual((status, (self.at / "work/tree").is_dir(), (ANTT / "work").exists()), (0, True, False), said)

    def test_two_failed_checks_that_leave_the_same_files_are_no_pass(self):
        antt = """#!/bin/sh
[ "$ANTT_FLIP" != none-such ] || { echo "no flip is called none-such"; exit 2; }
mkdir -p "$ANTT_CACHE_DIR"
touch "$ANTT_CACHE_DIR/A.oantt" "$ANTT_CACHE_DIR/B.oantt"
exit $STATUS
"""
        antt = self.write("antt", antt, 0o755)
        for expected in (0, 1):
            status, said = self.run_tool("tools/second-reading/fresh.sh", antt, "work", ".", STATUS=str(expected))
            self.assertEqual(status, expected, said)

    def test_what_only_tests_use_is_not_counted(self):
        without_tests = runpy.run_path(str(ANTT / "tools/front-page/counts.py"))["without_tests"]
        for only_tests in (
            "#[cfg(test)]\nuse a::{b, c};\n",
            "#[cfg(any(test, antt_audit))]\nfn f() {}\n",
            "#[cfg(any(antt_audit, test))]\nfn f() {}\n",
            "#[cfg(all(test, unix))]\nfn f() {}\n",
        ):
            with self.subTest(only_tests):
                self.assertEqual(without_tests(only_tests)[0].strip(), "")
        counted = "#[cfg(all(testing, unix))]\nfn f() {}\n"
        self.assertEqual(without_tests(counted)[0], counted)

    def test_a_copy_renames_constructors_below_a_comment(self):
        declared = runpy.run_path(str(ANTT / "bench/workload/gen/copies.py"))["declared"]
        self.assertEqual(declared("data D : Type where -- a note\n  c : D\nf : D\n"), {"D", "c", "f"})

    def test_a_benchmark_whose_rows_would_be_lost_does_not_start(self):
        rows = self.at / "not-there/rows.tsv"
        for script, *arguments in (
            ("real.sh", "/bin/true", rows, "1"),
            ("run.sh", self.at, rows, "1", "base"),
            ("run_negpath.sh", self.at, self.at, rows, "1", "1000"),
        ):
            with self.subTest(script):
                status, said = self.run_tool(f"bench/cross/{script}", *arguments)
                self.assertEqual((status, "wrote" in said), (2, False), said)

    def test_scripts_print_their_usage_and_not_the_license(self):
        for script in ("tools/second-reading/fresh.sh", *(f"bench/cross/{name}.sh" for name in ("real", "run", "run_negpath"))):
            with self.subTest(script):
                status, said = self.run_tool(script)
                usage = f"# {Path(script).name} " in said.replace("#   ", "# ")
                self.assertEqual((status, usage, "Copyright" in said, "set -u" in said), (2, True, False, False), said)

    def test_tools_leave_no_bytecode(self):
        for tool, *arguments in (
            ("paste-back/paste_back.py", "--cases"),
            ("long-mismatches/long_mismatches.py",),
            ("sketch-sweep/multi.py",),
            ("call-twins/libtwins.py",),
        ):
            with self.subTest(tool):
                tools = self.at / Path(tool).stem
                shutil.copytree(ANTT / "tools", tools, ignore=shutil.ignore_patterns("__pycache__"))
                self.run_tool(tools / tool, *arguments, PYTHONDONTWRITEBYTECODE="")
                self.assertEqual(list(tools.rglob("__pycache__")), [])


if __name__ == "__main__":
    unittest.main()
