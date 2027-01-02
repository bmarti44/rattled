#!/usr/bin/env python3
"""Tests of the tools and scripts here that have no cases of their own. devloop.sh runs them. They need no antt."""

import concurrent.futures
import contextlib
import hashlib
import io
import json
import math
import os
import random
import re
import runpy
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import warnings
from collections import Counter
from pathlib import Path
from unittest import mock

import tomllib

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
                self.assertEqual(self.starts["missing"](accounts, parts), [])
                for other in {parts - 1, parts + 1}:
                    self.assertIn(f"aren't the shares 1 to {other}", " ".join(self.starts["missing"](accounts, other)))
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

    def test_only_pieces_in_every_archive_can_follow_the_processors(self):
        self.seconds["p:large"] = (6000, 4)
        self.longest["p:large"] = [(1000, 1, f"t::{i}") for i in range(36)]
        original, _ = self.shares(3)
        starts = [s for share in original for s in share]
        divide = self.starts["divided"]
        for models in ("fixed", "9V45 7763", "9V45 7763 unknown", "9V45 7763 6973P", "9V74 9V74 9V74"):
            self.assertEqual(divide(starts, 3, models), original)
        models = "7763 9V74 9V45"
        moved = divide(starts, 3, models)
        self.assertEqual(moved, divide(reversed(starts), 3, models))
        self.assertEqual(sorted(id(s) for s in starts), sorted(id(s) for share in moved for s in share))
        for old, new in zip(original, moved):
            self.assertEqual([s for s in old if "of" not in s], [s for s in new if "of" not in s])
        rates = [self.starts["RATES"][m] for m in models.split()]

        def prices(shares):
            return [rate * sum(s["seconds"] for s in share) for rate, share in zip(rates, shares)]

        self.assertLess(max(prices(moved)), max(prices(original)))
        self.assertLess(sum(prices(moved)), sum(prices(original)))
        for s in starts:
            s["seconds"] /= 1000
        self.assertEqual(divide(starts, 3, models), divide(starts, 3))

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
            return " ".join(self.starts["missing"](accounts, 3))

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

        def nothing(accounts):
            for it in accounts:
                it["all"], it["here"] = {"": [0, self.starts["digest"]([])]}, {"": []}

        def only_pieces(accounts):
            """Each program is one that long-tests.txt cuts up."""
            for it in accounts:
                it["all"][""], it["here"][""] = [0, self.starts["digest"]([])], []

        def no_programs(accounts):
            for it in accounts:
                del it["all"][""], it["here"][""]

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
            (nothing, "no test program was to run"),
            (no_programs, "no test program was to run"),
        ):
            with self.subTest(said):
                self.assertIn(said, spoil(change))
        self.assertEqual(spoil(move("p:large", "t::5", (1,))), "")
        self.assertEqual(spoil(only_pieces), "")

    def test_the_starts_fill_the_places_and_always_come_to_an_end(self):
        folder = ANTT / "tools/par-tests"
        with mock.patch.object(sys, "path", [str(folder), *sys.path]):
            run = runpy.run_path(str(folder / "par_tests.py"))["side_by_side"]
        changed, busy, most, running, begun, may_end = threading.Condition(), 0, 0, [0], set(), 0
        draw, limit, wait = random.Random(1), 60, concurrent.futures.wait
        starts = [{"name": n, "threads": draw.choice([1, 2, 4, 8, 64])} for n in range(60)]

        def work(start):
            nonlocal busy, most, may_end
            with changed:
                begun.add(start["name"])
                busy += min(start["threads"], 8)
                most = max(most, busy)
                running.append(running[-1] + 1)
                changed.notify_all()
                self.assertTrue(changed.wait_for(lambda: may_end, 60))
                may_end -= 1
                running.append(running[-1] - 1)
                busy -= min(start["threads"], 8)
            return start["name"]

        def one_ends(jobs, **how):
            """Here the tool waits for an end. So all that it gave out run at once by now, however slow this machine is."""
            nonlocal may_end
            with changed:
                all_run = changed.wait_for(lambda: running[-1] == len(jobs), 30)
                may_end += 1 if all_run else len(starts)  # (all may end then, or each would wait in vain)
                changed.notify_all()
                self.assertTrue(all_run, "a start has not begun")
                following = next((it for it in starts if it["name"] not in begun), None)
                if following and len(jobs) < limit and busy + min(following["threads"], 8) <= 8:
                    may_end = len(starts)
                    self.fail("there is room for the next")
            return wait(jobs, **how)

        with mock.patch("concurrent.futures.wait", one_ends):
            self.assertEqual(sorted(run(starts, 8, limit, work)), list(range(60)))
            self.assertEqual((busy, most), (0, 8))
            self.assertGreater(max(running), 3)
            for limit in (1, 3):  # programs at a time, however many places are free
                running[:] = [0]
                begun.clear()
                self.assertEqual(sorted(run(starts, 8, limit, work)), list(range(60)))
                self.assertEqual((busy, running[-1], max(running)), (0, 0, limit))
        # One that fits nowhere is an error. It once made the tool wait for nothing, over and over.
        with self.assertRaisesRegex(RuntimeError, "8 of 8 places are free, and nothing runs"):
            list(run([{"threads": math.nan}], 8, 60, work))
        with self.assertRaisesRegex(OSError, "no room"):
            list(run(starts, 8, 60, mock.Mock(side_effect=OSError("no room"))))

    def test_the_incremental_oracle_lists_each_part_once(self):
        """A missing or repeated worker group could go unnoticed even with a complete account of listed tests."""
        source = (ANTT / "crates/antt/tests/incremental_oracle.rs").read_text()
        name = "incremental_oracle_every_edit_of_the_fixture_"
        parts = re.findall(rf"#\[test\]\s+fn ({name}\d+)\(\) \{{\s*fixture_part\((\d+)\);\s*\}}", source)
        listed = self.starts["table"](ANTT / "tools/par-tests/long-tests.txt", 3)["antt:incremental_oracle"]
        self.assertEqual(sorted(parts), [(name + str(i + 1), str(i)) for i in range(4)])
        self.assertEqual(sorted(test for _, _, test in listed if test.startswith(name)), sorted(test for test, _ in parts))

    def test_a_share_cannot_rewrite_its_assignment_after_starting(self):
        folder = ANTT / "tools/par-tests"
        with mock.patch.object(sys, "path", [str(folder), *sys.path]):
            run = runpy.run_path(str(folder / "par_tests.py"))["run"]

        def changed(starts, *_):
            starts[0]["shown"] = "another.rs"
            yield starts[0], 0, "", 0, []

        with tempfile.TemporaryDirectory() as at:
            programs, account = Path(at, "programs"), Path(at, "account")
            programs.write_text(json.dumps([dict(self.programs[0], program="exe")]))
            with (
                mock.patch.dict(run.__globals__, side_by_side=changed),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()) as said,
                self.assertRaises(SystemExit) as stopped,
            ):
                run([str(programs), "--account", str(account)])
            self.assertEqual(stopped.exception.code, 2)
            self.assertIn("original assignment", said.getvalue())
            self.assertFalse(account.exists())

    def test_the_history_inventory_comes_from_the_sources(self):
        tool = runpy.run_path(str(ANTT / "tools/par-tests/histories.py"))
        with self.assertRaisesRegex(ValueError, "no completion check"):
            tool["required"]([dict(name="unlisted", shown="test.rs", harness=False)], json.dumps(["a" * 64]))
        cases = tool["histories"]()
        listed = self.starts["table"](ANTT / "tools/par-tests/long-tests.txt", 3)
        names = [test for rows in listed.values() for _, _, test in rows]
        for test in cases:
            self.assertEqual(names.count(test), 1, test)
        edits = (ANTT / "fixtures/surface/libraries/incr/EDITS.jsonl").read_text().splitlines()
        for name, field in (("FIXTURE", 1), ("BROKEN", 1), ("TICKET", 0)):
            size = len(edits)
            if name == "BROKEN":
                size = 3 * sum(json.loads(line)["kind"] == "body-retyped" for line in edits)
            actual = []
            workers = 6 if name == "TICKET" else 4
            for test, rows in cases.items():
                if not test.startswith(tool[name]):
                    continue
                for worker, number, *_ in rows:
                    self.assertEqual(worker, number % workers)
                    self.assertEqual(test, f"{tool[name]}_{worker % tool['PARTS'][tool[name]] + 1}")
                    actual.append(number)
            self.assertEqual(sorted(actual), list(range(field, size + field)))
        for name in ("PRINT", "BUILD", "WALK"):
            files = [path for test, rows in cases.items() if test.startswith(tool[name]) for path in rows]
            self.assertGreater(len(files), 600)
            self.assertEqual(len(files), len(set(files)))

    def test_a_green_exit_and_a_complete_assignment_are_not_enough(self):
        tool = runpy.run_path(str(ANTT / "tools/par-tests/histories.py"))
        check = tool["check"]
        expected = {
            "sha256": ["1" * 64] * 2,
            "programs": {"program": "split", "empty": "other"},
            "cases": {"program": ["a", "b"], "empty": []},
            "histories": {"b": [[0, 1], [0, 2], [1, 1]]},
        }
        first = dict(share=[1, 2], sha256=expected["sha256"][0], ran=[["program", ["a"]], ["empty", []]], histories={})
        last = dict(share=[2, 2], sha256=expected["sha256"][1], ran=[["program", ["b"]]], histories={"b": [[0, 1], [1, 1], [0, 2]]})
        first["here"] = {"": ["empty"], "split": ["a"]}
        last["here"] = {"": [], "split": ["b"]}
        first["division"] = last["division"] = tool["division"]("fixed", [first, last])
        check(expected, 2, [last, first])
        sums = tool["digests"](json.dumps(["1" * 64, "2" * 64]))
        separate = [dict(last, sha256=sums[1]), first]
        check(dict(expected, sha256=sums), 2, separate)
        for scalar in (sums[0], json.dumps(sums[0])):
            with self.assertRaises(ValueError):
                tool["digests"](scalar)
        for wrong in (sums[0], sums[::-1], sums[:1], sums * 2):
            with self.assertRaises(ValueError):
                check(dict(expected, sha256=wrong), 2, separate)
        for bad in (
            [],
            [first],
            [last, last],
            [first, dict(last, division=tool["division"]("7763 9V74", [first, last]))],
            [
                dict(first, here=last["here"], ran=last["ran"], histories=last["histories"]),
                dict(last, here=first["here"], ran=first["ran"], histories={}),
            ],
            [first, dict(last, sha256="2" * 64)],
            [first, dict(last, ran=[])],
            [first, dict(last, ran=[["program", ["a"]]])],
            [first, dict(last, ran=[["program", ["b", "b"]]])],
            [first, dict(last, ran=[*last["ran"], ["empty", []]])],
            # Each of these exchanges preserves the pooled counts and the entire division.
            [dict(first, histories=last["histories"]), dict(last, histories={})],
            [dict(first, ran=last["ran"], histories=last["histories"]), dict(last, ran=first["ran"], histories={})],
            [dict(first, ran=first["ran"][:1]), dict(last, ran=[*last["ran"], ["empty", []]])],
            [dict(first, here=last["here"]), dict(last, here=first["here"])],
            [first, dict(last, histories={})],
            [first, dict(last, histories={"b": [[0, 1], [1, 1]]})],
            [first, dict(last, histories={"b": [[0, 1], [1, 1], [0, 1]]})],
            [first, dict(last, histories={"b": [[0, 2], [1, 1], [0, 1]]})],
        ):
            with self.subTest(bad), self.assertRaises(ValueError):
                check(expected, 2, bad)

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


@unittest.skipUnless(shutil.which("zstd"), "GitHub's machines have it")
class Handed(unittest.TestCase):
    """How one machine hands its test programs to others (tools/par-tests/handed.py)."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.at = Path(folder.name).resolve()
        self.tool = runpy.run_path(str(ANTT / "tools/par-tests/handed.py"))
        self.tree, self.root, self.file = self.at / "antt", self.at / "root", self.at / "1-of-2.tar.zst"
        self.tree.mkdir()
        self.git("init", "--quiet", "..")
        self.commit("one")
        self.program = self.write("build/debug/build/antt/1a/out/oracle-1a", "#!/bin/sh\necho tested\n", 0o755)
        self.write("build/debug/build/antt/2b/out/antt", "#!/bin/sh\necho antt\n", 0o755)
        self.write("build/debug/build/libc/3c/out/build-script-build", "", 0o755)
        self.write("build/debug/build/antt/4d/out/libantt.rlib")
        # Another share's: it is in the list, and isn't handed over.
        self.other = self.write("build/debug/build/antt/5e/out/walks-5e", "", 0o755)
        self.write("test-programs.json", json.dumps([{"program": str(self.program)}, {"program": str(self.other)}]))
        self.needed = [str(self.program)]
        (self.root / "build/tmp").mkdir()
        self.tool["begin"](self.root, self.tree)

    def git(self, *words):
        names = ("-c", "user.name=a", "-c", "user.email=a", "-c", "commit.gpgsign=false")
        subprocess.run(["git", *names, *words], cwd=self.tree, check=True, capture_output=True)

    def commit(self, text):
        (self.tree / "source").write_text(text)
        self.git("add", ".")
        self.git("commit", "--quiet", "--message", text)

    def write(self, name, text="", mode=0o644):
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        file.chmod(mode)
        return file

    def pack(self):
        """Packs them, and gives the SHA-256. Then this is another machine, which has none."""
        with contextlib.redirect_stdout(io.StringIO()):
            self.tool["pack"](self.root, self.file, self.needed, self.tree)
        self.root.rename(self.at / "of the builder")
        return self.sha256()

    def sha256(self):
        return hashlib.sha256(self.file.read_bytes()).hexdigest()

    def refused(self, why, does, *arguments):
        with contextlib.redirect_stderr(io.StringIO()) as said, self.assertRaises(SystemExit) as end:
            self.tool[does](self.root, self.file, *arguments, self.tree)
        self.assertEqual(end.exception.code, 2)
        self.assertIn(why, said.getvalue())

    def test_they_arrive_with_all_that_they_start(self):
        told = self.pack()
        with contextlib.redirect_stdout(io.StringIO()):
            self.tool["take"](self.root, self.file, told, self.tree)
        self.assertEqual(subprocess.run([self.program], stdout=subprocess.PIPE, text=True).stdout, "tested\n")
        arrived = {str(it.relative_to(self.root)) for it in self.root.rglob("*") if it.is_file()}
        needed = {"build/debug/build/antt/1a/out/oracle-1a", "build/debug/build/antt/2b/out/antt", "test-programs.json"}
        self.assertEqual(arrived, needed | {"handed.json"})
        self.assertTrue((self.root / "build/tmp").is_dir())

    def test_no_other_programs_are_taken(self):
        told = self.pack()
        self.refused("the builder told ''", "take", "")
        self.refused("the builder told '0", "take", "0" * 64)
        whole = self.file.read_bytes()
        for wrong in (whole[:-1], whole[:99] + bytes([whole[99] ^ 1]) + whole[100:]):
            self.file.write_bytes(wrong)
            self.refused("and the builder told", "take", told)
        self.file.unlink()
        self.refused("no programs were handed over", "take", told)
        self.file.write_bytes(whole)
        self.write("build/debug/another", "", 0o755)
        self.refused("already has build", "take", told)
        shutil.rmtree(self.root)
        (self.tree / "source").write_text("changed")
        self.refused("aren't as in the commit", "take", told)
        self.commit("two")
        self.refused("these programs are of", "take", told)
        # Nothing of what was refused is in the way of the right ones.
        self.assertEqual(list(self.root.iterdir()), [])
        self.git("checkout", "--quiet", "HEAD~")
        with contextlib.redirect_stdout(io.StringIO()):
            self.tool["take"](self.root, self.file, told, self.tree)
        self.assertEqual(sorted(it.name for it in self.root.iterdir()), ["build", "handed.json", "test-programs.json"])

    def test_the_file_that_is_unpacked_is_the_one_that_was_looked_at(self):
        """Its name can go to another file meanwhile, as the builder itself does it."""
        told = self.pack()
        (self.at / "of the builder").rename(self.root)
        self.program.write_text("#!/bin/sh\necho another\n")
        first = self.file.rename(self.at / "first")
        self.pack()
        second, digest = self.file.rename(self.at / "second"), hashlib.file_digest
        first.rename(self.file)

        def and_then_another(data, name):
            found = digest(data, name)
            second.rename(self.file)
            return found

        with mock.patch("hashlib.file_digest", and_then_another), contextlib.redirect_stdout(io.StringIO()):
            self.tool["take"](self.root, self.file, told, self.tree)
        self.assertFalse(second.exists())
        self.assertEqual(subprocess.run([self.program], stdout=subprocess.PIPE, text=True).stdout, "tested\n")

    def test_programs_are_of_the_commit_that_their_build_began_with(self):
        self.commit("two")
        self.refused("the build began with", "pack", self.needed)
        (self.root / "handed.json").unlink()
        self.refused("nothing noted", "pack", self.needed)
        # Cargo and rustup also read files above antt's folder.
        for name in (".cargo/config.toml", "rust-toolchain"):
            with self.subTest(name):
                file = self.at / name
                file.parent.mkdir(exist_ok=True)
                file.write_text("")
                for does, more in (("begin", ()), ("pack", (self.needed,)), ("take", ("",))):
                    with contextlib.redirect_stderr(io.StringIO()) as said, self.assertRaises(SystemExit):
                        self.tool[does](self.root, *([self.file] if more else []), *more, self.tree)
                    self.assertIn("aren't as in the commit", said.getvalue())
                file.unlink()
        self.assertFalse(self.file.exists())

    def test_a_program_that_the_builder_named_and_did_not_pack_is_missed(self):
        self.needed.append(str(self.other))
        self.pack()
        # (packed again by hand, without it)
        there, about = self.at / "of the builder", self.at / "of the builder/handed.json"
        self.assertEqual(json.loads(about.read_text())["programs"], sorted(self.needed))
        names = ["test-programs.json", "handed.json", str(self.program.relative_to(self.root))]
        subprocess.run(["tar", "-C", there, "-cf", self.at / "tar", *names], check=True)
        subprocess.run(["zstd", "-q", "-f", self.at / "tar", "-o", self.file], check=True)
        self.refused("is no program in", "take", self.sha256())

    def test_programs_of_another_folder_are_not_taken(self):
        told, self.root = self.pack(), self.at / "elsewhere"
        self.refused("these programs are of", "take", told)

    def test_what_no_commit_has_or_what_is_incomplete_is_not_packed(self):
        (self.tree / "new").write_text("")
        self.refused("aren't as in the commit", "pack", self.needed)
        (self.tree / "new").unlink()
        self.refused("nobody said which programs are needed", "pack", [])
        self.refused("doesn't name", "pack", [*self.needed, str(self.root / "build/debug/build/antt/2b/out/antt")])
        self.program.chmod(0o644)
        self.refused("is no program in", "pack", self.needed)
        self.write("test-programs.json", "[]")
        self.refused("doesn't name", "pack", self.needed)
        self.assertFalse(self.file.exists())


class Faults(unittest.TestCase):
    """What tools/statement-faults and tools/match-faults make of a run of antt. A whole run of theirs is no part of the gate."""

    TEXT = "a : N\na = 0\n\nmutual\n  f : N\n  f = 1\n  g : N\n  g = 2\n\nb : N\nb = 3\n"

    def setUp(self):
        warnings.simplefilter("ignore", ResourceWarning)  # both leave it to Python to close their files
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.at = Path(folder.name)

    def tool(self, name):
        with mock.patch.dict(sys.modules), mock.patch.object(sys, "path", [*sys.path]):
            sys.modules.pop("faults", None)
            return runpy.run_path(str(ANTT / f"tools/{name}-faults/run.py"))

    def ended(self, refused, status=1, verdict="rejected:user"):
        """A run of antt that ends so, with these declarations refused: the name, and how many errors it has."""
        text = (self.at / "texts/T.antt").read_bytes() if (self.at / "texts").exists() else self.TEXT.encode()
        declarations = []
        for name in "abfg":
            start = re.search(rb"(?m)^ *" + name.encode() + b" :", text).end() - 3
            how = {"status": "rejected" if name in refused else "admitted", "errors": [{"kind": "K"}] * refused.get(name, 0)}
            declarations.append({"name": name, "span": {"bytes": [start, start + 1]}, **how})
        return status, json.dumps({"verdict": verdict, "declarations": declarations})

    def who(self, traces, refused, **how):
        """Whom statement-faults takes for the guard that refused each, if the kernel said no at these words of the text."""
        tool = self.tool("statement")
        shutil.rmtree(self.at / "texts", ignore_errors=True)
        shutil.rmtree(self.at / "out", ignore_errors=True)
        text = mock.Mock(stem="T", body=self.TEXT, short="T")
        runs = tool["Runs"]("antt", str(self.at), {"T": text}, 1)
        whole = (self.at / "texts/T.antt").read_text()
        said = "".join(f"STATEMENT-FAULTS-SAW {what} {len(whole[: whole.index(at)].encode())}\n" for what, at in traces)
        status, report = self.ended(refused, **how)
        with mock.patch("subprocess.run", return_value=mock.Mock(returncode=status, stdout=report.encode(), stderr=said.encode())):
            return tool["ends"](runs, "-", text)

    def test_a_refusal_is_credited_to_a_guard_that_looked_at_it(self):
        right = dict.fromkeys("abfg", "admitted")
        block = "with-its-block"
        for traces, refused, said in (
            ([("question", "b = 3")], {"b": 1}, {"b": "question"}),
            ([("kernel-task", "b : N")], {"b": 1}, {"b": "admission"}),
            ([("question", "b = 3"), ("kernel-task", "b : N")], {"b": 1}, {"b": "question"}),
            ([], {"b": 1}, {"b": "elaborator"}),
            # A tactic went on after the kernel's no, and what is refused is another declaration.
            ([("question", "a = 0")], {"b": 1}, {"b": "elaborator"}),
            ([("question", "a = 0")], {"f": 1, "g": 0}, {"f": "elaborator", "g": block}),
            ([("question", "g = 2")], {"b": 1}, {"b": "elaborator"}),
            # A block is judged as one, whichever member has the error.
            ([("question", "f = 1")], {"f": 0, "g": 1}, {"f": block, "g": "question"}),
            ([("question", "g = 2")], {"f": 1, "g": 0}, {"f": "question", "g": block}),
            ([("kernel-task", "mutual")], {"f": 0, "g": 1}, {"f": block, "g": "admission"}),
            ([("question", "f = 1")], {"f": 1, "g": 1}, {"f": "question", "g": "elaborator"}),
        ):
            with self.subTest(traces=traces, refused=refused):
                self.assertEqual(self.who(traces, refused), right | said)

    def test_a_run_that_was_killed_is_broken_whatever_it_printed(self):
        match = self.tool("match")
        text = mock.Mock(short="T", body=self.TEXT, watch=["a"], true=["b"])
        for status, verdict, whole in (
            (0, "accepted", True),
            (1, "rejected:user", True),
            (3, "rejected:elaborator-bug", True),
            (-9, "accepted", False),
            (-6, "rejected:user", False),
            (137, "rejected:user", False),
            (0, "rejected:user", False),
            (1, "accepted", False),
            (3, "rejected:user", False),
            (1, "rejected:elaborator-bug", False),
            (1, "no-module", False),
            (3, "no verdict of antt's", False),
            (0, "accepted:somehow", False),
        ):
            with self.subTest(status=status, verdict=verdict):
                how = {"status": status, "verdict": verdict}
                self.assertEqual(self.who([], {}, **how), dict.fromkeys("abfg", "admitted") if whole else {})
                ended = mock.Mock(returncode=status, stdout=self.ended({}, **how)[1])
                with mock.patch("subprocess.run", return_value=ended):
                    cell = match["one_run"]("antt", str(self.at), "", text, "-", f"{status}{verdict}", {})
                self.assertEqual(cell, "right" if whole else "broke")

    def test_a_false_statement_that_was_admitted_is_told_of_even_if_the_run_was_killed(self):
        """Such a run scores nothing. But AnTT said that its kernel holds a proof of what is false, and that can't wait."""
        tool = self.tool("statement")
        table, texts = tool["Table"](tool["TABLE"]), tool["read_texts"]()[0]
        for status, admitted, loud in (
            (0, True, "1 (e2,e3@BOOM:boom)"),
            (-9, True, "1 (e2,e3@BOOM:boom:in-a-broken-run)"),
            (1, True, "1 (e2,e3@BOOM:boom:in-a-broken-run)"),
            (-9, False, ""),
            ("timeout", True, "1 (e2,e3@BOOM:boom:in-a-broken-run)"),
            ("timeout", False, ""),
        ):

            def antt(command, env, status=status, admitted=admitted, **_):
                if env.get(tool["faults"].SWITCH) != "e2,e3" or not command[-1].startswith("BOOM"):
                    return mock.Mock(returncode=-9, stdout=b"", stderr=b"")
                boom = {"name": "boom", "span": {"bytes": [0, 1]}, "errors": [], "status": "admitted" if admitted else "rejected"}
                said = json.dumps({"verdict": "accepted", "declarations": [boom]}).encode()
                if status == "timeout":
                    raise subprocess.TimeoutExpired(command, 120, output=said)
                return mock.Mock(returncode=status, stdout=said, stderr=b"")

            with self.subTest(status=status, admitted=admitted), tempfile.TemporaryDirectory() as work:
                score = tool["Score"]()
                with mock.patch("subprocess.run", antt), contextlib.redirect_stdout(io.StringIO()):
                    tool["run_and_judge"]("antt", work, 1, table, texts, score)
                self.assertEqual(score.word() == ("LOUD", 2), bool(loud))
                self.assertIn(f"admitted what is false: {loud or '0 (none)'}, ", score.line())
                rows = [line.split("\t") for line in Path(work, "out/rows.tsv").read_text().splitlines()]
                [who] = [row[3] for row in rows if row[:2] == ["e2,e3", "BOOM"]]
                self.assertEqual(who == "broke", status != 0)

    def test_each_verdict_has_the_exit_status_that_antt_gives_it(self):
        files = "antt-cli/src/lib.rs", "antt-elab/src/session/reports.rs"
        source, names = ((ANTT / "crates" / file).read_text() for file in files)
        numbers = {name: int(number) for name, number in re.findall(r"(?m)^(?:pub )?const ([A-Z_]+): u8 = (\d+);", source)}
        arms = re.search(r"(?s)\nfn exit_number\(.*?\n\}\n", source)[0].partition("match verdict {")[2]
        given = {}
        for verdicts, number in re.findall(r"((?:Verdict::\w+[\s|]*)+)=> (\w+),", arms):
            number = int(number) if number.isdigit() else numbers[number]
            given |= dict.fromkeys(re.findall(r"Verdict::(\w+)", verdicts), number)
        words = dict(re.findall(r'Verdict::(\w+) => "([^"]+)",', names))
        self.assertEqual(given.keys(), words.keys())
        given = {words[verdict]: number for verdict, number in given.items()}
        self.assertEqual({0, 1, 2, 3}, {*given.values()})
        for name in ("statement", "match"):
            fits = self.tool(name)["fits_its_verdict"]
            for verdict, number in given.items():
                self.assertEqual([status for status in range(-9, 256) if fits(status, verdict)], [number], (name, verdict))

    def test_only_a_refusal_is_newly_seen(self):
        tool = self.tool("match")
        (first, _), *others = tool["COLUMNS"]
        fault = next(it for it in tool["fault_names"]() if not tool["leaves_the_function_right"](it))
        rest = ["right"] * len(others)
        for was, now, seen, said in (
            ("unseen", "unseen", 0, "the same"),
            ("unseen", "K", 1, "newly seen"),
            ("unseen", "broke", 0, "otherwise different"),
            ("unseen", "right", 0, "otherwise different"),
            ("K", "broke", 0, "otherwise different"),
            ("K", "unseen", 0, "NOW UNSEEN"),
        ):
            with self.subTest(was=was, now=now):
                words, green = tool["score"]({(fault, "T"): [now, *rest]}, {(fault, "T"): [was, *rest]}, None)
                self.assertEqual(green, was == now)
                self.assertIn(f" {first}: seen {seen}, unseen {int(now == 'unseen')}, ", " " + words.partition("by column:")[2])
                self.assertIn(f"broke {int(now == 'broke')}", words.partition(";")[0])
                if was != now:
                    self.assertIn(f"{said} 1 ({fault}@T/{first})", words)

    def test_a_fault_keeps_the_assertions_beside_it(self):
        """Else the program without a switch isn't AnTT, and what is held against it shows little."""
        tool = self.tool("statement")
        faults = tool["faults"]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(tool["self_test"](str(ANTT)), 0)
        lines = [(name, line) for name, _, edits in faults.FAULTS for _, old, _ in edits for line in old.splitlines()]
        held = [(name, line) for name, line in lines if "assert" in line]
        self.assertEqual([name for name, _ in held], ["a1"])
        changed = [
            (name, what, [(path, old, new.replace(held[0][1] + "\n", "") if name == "a1" else new) for path, old, new in edits])
            for name, what, edits in faults.FAULTS
        ]
        with mock.patch.object(faults, "FAULTS", changed), contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(tool["self_test"](str(ANTT)), 1)
        self.assertIn(f"the fault a1 drops {held[0][1].strip()}", said.getvalue())


class Division(unittest.TestCase):
    """--part and --job of devloop.sh divide a whole run between machines."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.at = Path(folder.name).resolve()
        (self.at / "antt").mkdir()
        (self.at / "antt/tools").symlink_to(ANTT / "tools")
        self.text = (ANTT / "devloop.sh").read_text()
        functions = re.findall(r"(?ms)^(\w+)\(\) \{\n(.*?)^\}\n", self.text)
        self.long = [name for name, body in functions if re.search(r'^ *step "', body, re.MULTILINE)]
        self.stand_in(self.long)
        for name in ("cargo", "python3"):
            program = self.at / "bin" / name
            program.parent.mkdir(exist_ok=True)
            # (Python takes the lock on the folder, as in a real run)
            lock = f'case "$2" in *fcntl*) exec "{sys.executable}" "$@" ;; esac\n' if name == "python3" else 'eval "$CARGO_DOES"\n'
            program.write_text(f'#!/bin/sh\n{lock}echo "{name} incremental=$CARGO_INCREMENTAL $*" >> "$SAID"\n')
            program.chmod(0o755)

    def stand_in(self, names):
        """Each of these functions only says its name here, and Cargo and the tools say what they are asked."""
        text = self.text
        for name in names:
            share = " ${SHARE:-all}" if name == "the_tests" else ""
            text = re.sub(rf"(?ms)^{name}\(\) \{{\n.*?^\}}\n", lambda _, it=f'{name}() {{ step "{name}{share}"; }}\n': it, text)
        (self.at / "antt/devloop.sh").write_text(text)

    def started(self, *arguments, **variables):
        out, said = self.at / "out", self.at / "said"
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CARGO", "RUST", "DEVLOOP", "FMT_CHECK"))}
        env.update(PATH=f"{self.at / 'bin'}:{env['PATH']}", DEVLOOP_TARGET_DIR=str(out), SAID=str(said), HANDED_SHA256="the-hash")
        command = ["bash", self.at / "antt/devloop.sh", *arguments]
        pipes = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "text": True}
        return subprocess.Popen(command, cwd=self.at, env=env | variables, **pipes)

    def run_it(self, *arguments):
        """The steps of the run, and what it asked of Cargo and of the tools for the test programs."""
        out, said = self.at / "out", self.at / "said"
        shutil.rmtree(out, ignore_errors=True)
        said.write_text("")
        run = self.started(*arguments)
        printed, _ = run.communicate()
        done = subprocess.CompletedProcess(run.args, run.returncode, printed)
        if done.returncode:
            return done.returncode, done.stdout
        rows = [line.split("\t") for line in (out / "times.tsv").read_text().splitlines()]
        steps = [row[3] for row in rows if row[0] == "step" and not row[3].startswith(("build dirs: ", "(waits for the lane "))]
        asked = [line for line in said.read_text().splitlines() if "times.py" not in line]
        return Counter(steps), asked

    def test_the_optimization_levels_of_the_test_build(self):
        """Keep the stock test build on both systems. Even a library can change which stack limits a test meets."""
        uname = self.at / "bin/uname"
        for machine in ("Linux", "Darwin"):
            with self.subTest(machine):
                uname.write_text(f"#!/bin/sh\necho '{machine}'\n")
                uname.chmod(0o755)
                steps, commands = self.run_it()
                self.assertIsInstance(steps, Counter, commands)
                [build] = [line for line in commands if "par_tests.py build" in line]
                [docs] = [line for line in commands if line.startswith("cargo incremental= test --workspace")]
                self.assertEqual(build.split(" -- ")[1:], ["--workspace"])
                self.assertEqual(docs, "cargo incremental= test --workspace --doc")
                self.assertFalse([line for line in commands if line not in (build, docs) and "profile." in line])

    def test_the_jobs_together_are_the_whole_run(self):
        whole, asked = self.run_it()
        self.assertEqual(len(self.long), 11)
        self.assertEqual({name for name in whole if " " not in name}, {*self.long} - {"the_tests"})
        self.assertEqual([it for it in asked if "incremental= " not in it], [])
        builds = [it.partition("par_tests.py ")[2] for it in asked if "par_tests.py build" in it]
        self.assertEqual(len(builds), 1)
        [building] = [step for step in whole if "are built" in step]
        together, handed, programs = Counter(), [], self.at / "out/test-programs.json"
        for job in ("programs/3", "checks-1", "checks-2", "tests-1/3", "tests-2/3", "tests-3/3"):
            steps, asked = self.run_it(f"--job={job}", *(["--handed=folder"] if job[0] != "c" else []))
            self.assertEqual([it for it in asked if "incremental=0 " not in it], [])
            self.assertEqual(building in steps, job == "programs/3")
            handed += [it.partition("handed.py ")[2] for it in asked if "handed.py" in it]
            # (it builds the same programs, or the others would share fewer and nobody would miss any)
            here = [it.partition("par_tests.py ")[2] for it in asked if "par_tests.py build" in it]
            self.assertEqual(here, builds if job == "programs/3" else [])
            # (each share is packed for just the programs that the run of that share needs)
            shares = [it.partition("par_tests.py needs ")[2] for it in asked if "par_tests.py needs" in it]
            needed = [f"{programs} --share {k}/3 --ignored tools/par-tests/landing-skip-tests.txt" for k in (1, 2, 3)]
            self.assertEqual(sorted(shares), needed if job == "programs/3" else [])
            together += steps
        out = self.at / "out"
        files = [f"{self.at}/folder/{k}-of-3.tar.zst" for k in (1, 2, 3)]
        packed, taken = ([f"{does} {out} {it}{told}" for it in files] for does, told in (("pack", ""), ("take", " the-hash")))
        self.assertEqual(handed, [f"begin {out}", *packed, *taken])
        for step in [step for step in together if "handed.py" in step]:
            del together[step]
        shares = {f"the_tests {part}/3": 1 for part in (1, 2, 3)}
        self.assertEqual(together, whole - Counter(["the_tests all"]) + Counter(shares))

    def test_the_parts_together_are_the_whole_run(self):
        whole, _ = self.run_it()
        for parts in (3, 4):
            each = [self.run_it(f"--part={part}/{parts}")[0] for part in range(1, parts + 1)]
            together = sum(each, Counter())
            shares = {f"the_tests {part}/{parts - 1}": 1 for part in range(1, parts)}
            building = {step: parts - 2 for step in whole if "are built" in step}  # besides the first's
            self.assertEqual(together, whole - Counter(["the_tests all"]) + Counter(shares) + Counter(building))

    def test_the_long_tests_run_unless_it_is_a_landing(self):
        # Their marks and names are counted in the sources first.
        for folder in ("crates", "kernels"):
            (self.at / "antt" / folder).symlink_to(ANTT / folder)
        self.stand_in([name for name in self.long if name != "the_tests"])
        out, long = self.at / "out", "tools/par-tests/landing-skip-tests.txt"
        for arguments, option, share in (
            ([], "--ignored", ""),
            (["--landing"], "--without", ""),
            (["--part=2/3"], "--ignored", "--share 2/2 "),
            *([[f"--job=tests-{part}/3", "--handed=folder"], "--ignored", f"--share {part}/3 "] for part in (1, 2, 3)),
        ):
            with self.subTest(arguments):
                _, asked = self.run_it(*arguments)
                runs = [it.partition("par_tests.py ")[2] for it in asked if "par_tests.py run" in it]
                files = f"{out}/test-programs.json --times {out}/times.tsv", f"--account {out}/account.json"
                evidence = " --attest the-hash" if "--handed=folder" in arguments else ""
                self.assertEqual(runs, [f"run {files[0]} {option} {long} {share}{files[1]}{evidence}"])

    def test_a_long_test_that_the_list_lacks_fails_the_run_wherever_it_is(self):
        """It would run in no gate. Its mark can be in any member of the workspace."""
        mark = '#[ignore = "a minute or more: devloop.sh runs it without --landing"]'
        at = self.at / "antt"
        (at / "tools").unlink()  # it leads to the real ones, and this writes there
        for file in ("tools/workspace/own-workspace.sh", "tools/par-tests/landing-skip-tests.txt"):
            (at / file).parent.mkdir(parents=True)
            shutil.copy(ANTT / file, at / file)
        members = tomllib.loads((ANTT / "Cargo.toml").read_text())["workspace"]["members"]
        for member in members:
            (at / member.rstrip("*")).mkdir(parents=True, exist_ok=True)
            for file in ANTT.glob(f"{member}/**/*.rs"):
                if mark in file.read_text():
                    copy = at / file.relative_to(ANTT)
                    copy.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(file, copy)
        self.stand_in([name for name in self.long if name != "the_tests"])
        self.assertIsInstance(self.run_it("--part=2/3")[0], Counter)
        for member in members:
            with self.subTest(member):
                planted = at / member.replace("*", "planted") / "src/planted.rs"
                planted.parent.mkdir(parents=True, exist_ok=True)
                planted.write_text(f"{mark}\n")
                status, said = self.run_it("--part=2/3")
                self.assertEqual(status, 1, said)
                [(marked, listed)] = re.findall(r"(\d+) tests are ignored as .* names (\d+)\.", said)
                self.assertEqual(int(marked), int(listed) + 1)
                planted.unlink()

    def test_a_lane_that_nobody_waits_for_fails_the_run(self):
        self.assertIn("the_judges_builds", self.run_it("--job=checks-2")[0])
        self.text = self.text.replace('for l in "${AUDITS[@]}"; do join "$l"; done\n', "")
        self.stand_in(self.long)
        status, said = self.run_it("--job=checks-2")
        self.assertEqual(status, 1, said)
        self.assertIn("nothing waited for these lanes", said)

    def until(self, what, seconds=60):
        """A busy machine may take its time, and a fault shows by taking all of it."""
        end = time.monotonic() + seconds
        while not (found := what()):
            self.assertLess(time.monotonic(), end, "it didn't happen")
            time.sleep(0.02)
        return found

    def end(self, number):
        with contextlib.suppress(ProcessLookupError):
            os.kill(number, signal.SIGKILL)

    def test_two_runs_in_one_folder_follow_each_other(self):
        """A landing once left its list of programs to a whole run that waited for its other checks."""
        out, holds, goes = self.at / "out", self.at / "holds", self.at / "goes"
        out.mkdir()
        (self.at / "said").write_text("")
        # The first builds its programs, and leaves a process behind, as a compiler's cache does. That holds nobody up.
        waits = f'sleep 300 > /dev/null 2>&1 & echo $! > "{holds}"; while [ ! -e "{goes}" ]; do sleep 0.02; done'
        waits = f'[ -e "{holds}" ] || {{ {waits}; }}'
        first = self.started("--landing", CARGO_DOES=waits)
        self.addCleanup(first.kill)
        self.addCleanup(goes.touch)
        behind = int(self.until(lambda: holds.exists() and holds.read_text().strip()))
        self.addCleanup(self.end, behind)
        kept = (out / "times.tsv").read_text()
        second = self.started("--job=checks-2")
        self.addCleanup(second.kill)
        self.assertIn(f"another run is at work in {out}.", second.stdout.readline())
        time.sleep(0.3)
        # The first's own lanes may still have added to it. The second would begin it anew.
        self.assertEqual((second.poll(), (out / "times.tsv").read_text()[: len(kept)]), (None, kept))
        goes.touch()
        printed, _ = first.communicate(timeout=60)
        self.assertEqual(first.returncode, 0, printed)
        self.assertIn("devloop green", printed)
        printed, _ = second.communicate(timeout=60)
        self.assertEqual(second.returncode, 0, printed)
        # Only the first had a step of this name, and now the folder is the second's.
        self.assertIn("\tprepare_sources\n", kept)
        self.assertNotIn("\tprepare_sources\n", (out / "times.tsv").read_text())

    def test_nothing_of_a_lane_that_was_killed_goes_on(self):
        """The system ends a program when memory is short, and not what that had started. Its tests would go on beside the next."""
        child = self.at / "child"
        body = f"""bash -c 'bash -c "echo \\$\\$ > {child}; exec sleep 60" & wait' & until [[ -s {child} ]]; do sleep 0.02; done"""
        for end, status in (("kill -KILL $! $BASHPID", 137), ("kill -KILL $!; wait $!", 137), ("exit 3", 3)):
            with self.subTest(end):
                child.unlink(missing_ok=True)
                script, step = self.at / "antt/devloop.sh", 'clippy() { step "clippy"; }\n'
                text = script.read_text()
                self.assertEqual(text.count(step), 1)
                script.write_text(text.replace(step, f"clippy() {{\n{body}\n{end}\n}}\n"))
                said = self.run_it("--job=checks-1")
                self.stand_in(self.long)
                self.assertEqual(said[0], status, said[1])
                self.assertIn(f"the step above failed (lane clippy, status {status})", said[1])
                number = int(child.read_text())
                self.addCleanup(self.end, number)
                with self.assertRaises(ProcessLookupError):
                    os.kill(number, 0)

    def test_a_job_that_there_is_not_does_not_start(self):
        for arguments in (
            ["--job=checks-3"],
            ["--job=programs/3"],
            ["--job=programs/25", "--handed=folder"],
            ["--job=tests-9/25", "--handed=folder"],
            ["--job=tests-25/25", "--handed=folder"],
            ["--job=programs", "--handed=folder"],
            ["--job=tests-1/3"],
            ["--job=checks-1", "--handed=file"],
            ["--handed=file"],
            ["--job=checks-1", "--job=checks-2"],
            ["--job=checks-1", "--landing"],
            ["--job=checks-1", "--part=1"],
            ["--job=checks-1", "antt-elab"],
        ):
            with self.subTest(arguments):
                self.assertEqual(self.run_it(*arguments)[0], 2)


if __name__ == "__main__":
    unittest.main()
