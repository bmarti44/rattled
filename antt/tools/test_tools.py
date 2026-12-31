#!/usr/bin/env python3
"""Tests of the tools and scripts here that have no cases of their own. devloop.sh runs them. They need no antt."""

import math
import os
import random
import runpy
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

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


class Shares(unittest.TestCase):
    """What par_tests.py starts on each of several machines (tools/par-tests/starts.py)."""

    def setUp(self):
        self.starts = runpy.run_path(str(ANTT / "tools/par-tests/starts.py"))
        self.programs = [
            {"name": f"p:{name}", "shown": f"tests/{name}.rs", "rerun": f"-p p --test {name}"} for name in ("large", *"abcdef")
        ]
        # a package's library and its program may have one name
        self.programs.append({"name": "p:a", "shown": "src/main.rs", "rerun": "-p p --bin a"})
        self.wanted = {"p:large": {f"t::{number}" for number in range(97)}}
        self.longest = {"": [], "p:large": [(90, 1, "t::9"), (30, 8, "t::96"), (50, 1, "t::gone")]}
        self.seconds = {"p:large": (200, 4), "p:b": (60, 1), "p:c": (11, 2)}

    def shares(self, parts, programs=None):
        """Each share's starts, and its account."""
        everything = self.starts["of_all"](programs or self.programs, self.seconds, self.longest, self.wanted, parts, 4)
        shares = self.starts["divided"](everything, parts)
        accounts = [self.starts["account"](everything, mine, self.wanted, part, parts) for part, mine in enumerate(shares, 1)]
        return shares, accounts

    def test_each_program_and_test_is_in_one_share(self):
        for parts in range(1, 9):
            with self.subTest(parts=parts):
                shares, accounts = self.shares(parts)
                starts = [start for share in shares for start in share]
                tests = [test for start in starts if "of" in start for test in start["tests"]]
                self.assertEqual(sorted(tests), sorted(self.wanted["p:large"]))
                whole = [(start["name"], start["shown"]) for start in starts if "of" not in start]
                self.assertEqual(sorted(whole), sorted((it["name"], it["shown"]) for it in self.programs[1:]))
                self.assertEqual(self.starts["missing"](accounts), [])
                self.assertEqual(len({start["name"] + start["shown"] for start in starts}), len(starts))

    def test_a_piece_is_given_the_tests_that_are_counted_for_it(self):
        (share,), _ = self.shares(1)
        for start in (it for it in share if "of" in it):
            self.assertEqual(start["arguments"], ["--include-ignored", "--exact", *start["tests"]])
        alone = {start["tests"][0]: start for start in share if "of" in start and len(start["tests"]) == 1}
        self.assertEqual({test: (it["seconds"], it["threads"]) for test, it in alone.items()}, {"t::9": (90, 1), "t::96": (30, 4)})
        self.assertEqual(alone["t::9"]["rerun"], "-p p --test large -- --include-ignored --exact t::9")

    def test_the_order_in_which_cargo_lists_the_programs_does_not_matter(self):
        right, draw = self.shares(3), random.Random(1)
        for _ in range(20):
            self.assertEqual(self.shares(3, draw.sample(self.programs, len(self.programs))), right)

    def test_no_share_has_more_to_do_than_another_by_more_than_one_start(self):
        for parts in (2, 3, 5):
            work = [[start["seconds"] for start in share] for share in self.shares(parts)[0]]
            self.assertLessEqual(max(map(sum, work)) - min(map(sum, work)), max(map(max, work)))
            self.assertTrue(
                all(share == sorted(share, key=lambda it: -it["seconds"] / it["threads"]) for share in self.shares(parts)[0])
            )

    def test_the_accounts_show_what_ran_twice_or_not_at_all(self):
        def spoil(change):
            _, accounts = self.shares(3)
            change(accounts)
            return " ".join(self.starts["missing"](accounts))

        def move(name, test, to):
            """Takes the test out of its share, and puts it into those named by `to`."""

            def change(accounts):
                for it in accounts:
                    it["here"][name] = [other for other in it["here"][name] if other != test] + [test] * (it["share"][0] in to)

            return change

        def rename(accounts):
            move("p:large", "t::5", ())(accounts)
            move("p:large", "t::new", (1,))(accounts)

        def other_tests(accounts):
            accounts[1]["all"]["p:large"] = [1, "0"]

        program = "p:b (tests/b.rs)"
        for change, said in (
            (move("p:large", "t::5", ()), "tests of p:large: 97 were to run, and the shares name 96"),
            (move("p:large", "t::5", (1, 2)), "tests of p:large in more than one share: t::5"),
            (move("p:large", "t::new", (1,)), "tests of p:large: 97 were to run, and the shares name 98"),
            (rename, "tests of p:large: 97 were to run, and the shares name 97, which aren't those"),
            (move("", program, ()), "programs: 7 were to run, and the shares name 6"),
            (move("", program, (2, 3)), f"programs in more than one share: {program}"),
            (lambda accounts: accounts.pop(), "aren't the shares 1 to 3: 1/3, 2/3"),
            (lambda accounts: accounts.append(accounts[0]), "aren't the shares 1 to 3"),
            (lambda accounts: accounts.clear(), "there is no account"),
            (other_tests, "didn't divide the same"),
        ):
            with self.subTest(said):
                self.assertIn(said, spoil(change))
        self.assertEqual(spoil(move("p:large", "t::5", (1,))), "")

    def test_the_starts_fill_the_places_and_always_come_to_an_end(self):
        folder = ANTT / "tools/par-tests"
        with mock.patch.object(sys, "path", [str(folder), *sys.path]):
            run = runpy.run_path(str(folder / "par_tests.py"))["side_by_side"]
        lock, busy, most, draw = threading.Lock(), 0, 0, random.Random(1)

        def work(start):
            nonlocal busy, most
            with lock:
                busy += min(start["threads"], 8)
                most = max(most, busy)
            time.sleep(start["seconds"])
            with lock:
                busy -= min(start["threads"], 8)
            return start["name"]

        starts = [{"name": n, "threads": draw.choice([1, 2, 4, 8, 64]), "seconds": draw.random() / 100} for n in range(60)]
        self.assertEqual(sorted(run(starts, 8, work)), list(range(60)))
        self.assertEqual((busy, most), (0, 8))
        # One that fits nowhere is an error. It once made the tool wait for nothing, over and over.
        with self.assertRaisesRegex(RuntimeError, "8 of 8 places are free, and nothing runs"):
            list(run([{"threads": math.nan}], 8, work))
        with self.assertRaisesRegex(OSError, "no room"):
            list(run(starts, 8, mock.Mock(side_effect=OSError("no room"))))

    def test_the_lists_of_times_are_read(self):
        folder = ANTT / "tools/par-tests"
        programs = self.starts["table"](folder / "slow-first.txt", 3)
        longest = self.starts["table"](folder / "long-tests.txt", 3)
        self.assertEqual((list(programs), longest[""]), ([""], []))
        for name, rows in ("slow-first.txt", programs[""]), *longest.items():
            with self.subTest(name):
                self.assertEqual(len({row[-1] for row in rows}), len(rows))
        self.assertLessEqual(set(longest) - {""}, {name for *_, name in programs[""]})
        with tempfile.TemporaryDirectory() as at:
            file = Path(at, "list")
            for line in ("12", "x a", "1 a b", "1.5 2 a"):
                file.write_text(line + "\n")
                with self.subTest(line), self.assertRaisesRegex(ValueError, "list:1: it takes 2 number"):
                    self.starts["table"](file, 3)


if __name__ == "__main__":
    unittest.main()
