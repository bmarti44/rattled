#!/usr/bin/env python3
"""Tests of the tools and scripts here that have no cases of their own. devloop.sh runs them. They need no antt."""

import contextlib
import io
import json
import math
import os
import random
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from collections import Counter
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
        lock, busy, most, running, draw = threading.Lock(), 0, 0, [0], random.Random(1)

        def work(start):
            nonlocal busy, most
            with lock:
                busy += min(start["threads"], 8)
                most = max(most, busy)
                running.append(running[-1] + 1)
            time.sleep(start["seconds"])
            with lock:
                running.append(running[-1] - 1)
                busy -= min(start["threads"], 8)
            return start["name"]

        starts = [{"name": n, "threads": draw.choice([1, 2, 4, 8, 64]), "seconds": draw.random() / 100} for n in range(60)]
        self.assertEqual(sorted(run(starts, 8, 60, work)), list(range(60)))
        self.assertEqual((busy, most), (0, 8))
        self.assertGreater(max(running), 3)
        for limit in (1, 3):  # programs at a time, however many places are free
            running[:] = [0]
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

    def test_the_history_inventory_comes_from_the_sources(self):
        tool = runpy.run_path(str(ANTT / "tools/par-tests/histories.py"))
        with self.assertRaisesRegex(ValueError, "no completion check"):
            tool["required"]([dict(name="unlisted", shown="test.rs", harness=False)], "a" * 64)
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
            actual = [row[1] for test, rows in cases.items() if test.startswith(tool[name]) for row in rows]
            self.assertEqual(sorted(actual), list(range(field, size + field)))
        for name in ("PRINT", "BUILD", "WALK"):
            files = [path for test, rows in cases.items() if test.startswith(tool[name]) for path in rows]
            self.assertGreater(len(files), 600)
            self.assertEqual(len(files), len(set(files)))

    def test_a_green_exit_and_a_complete_assignment_are_not_enough(self):
        tool = runpy.run_path(str(ANTT / "tools/par-tests/histories.py"))
        check = tool["check"]
        expected = {
            "sha256": "1" * 64,
            "cases": {"program": ["a", "b"], "empty": []},
            "histories": {"b": [[0, 1], [0, 2], [1, 1]]},
        }
        first = dict(share=[1, 2], sha256=expected["sha256"], ran=[["program", ["a"]], ["empty", []]], histories={})
        last = dict(share=[2, 2], sha256=expected["sha256"], ran=[["program", ["b"]]], histories={"b": [[0, 1], [1, 1], [0, 2]]})
        check(expected, 2, [last, first])
        sums = tool["digests"](json.dumps(["1" * 64, "2" * 64]))
        separate = [dict(last, sha256=sums[1]), first]
        check(dict(expected, sha256=sums), 2, separate)
        for wrong in (sums[::-1], sums[:1], sums * 2):
            with self.assertRaises(ValueError):
                check(dict(expected, sha256=wrong), 2, separate)
        for bad in (
            [],
            [first],
            [last, last],
            [first, dict(last, sha256="2" * 64)],
            [first, dict(last, ran=[])],
            [first, dict(last, ran=[["program", ["a"]]])],
            [first, dict(last, ran=[["program", ["b", "b"]]])],
            [first, dict(last, ran=[*last["ran"], ["empty", []]])],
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
        self.tree, self.root, self.file = self.at / "antt", self.at / "root", self.at / "programs.tar.zst"
        self.tree.mkdir()
        self.git("init", "--quiet")
        self.commit("one")
        self.program = self.write("build/debug/build/antt/1a/out/oracle-1a", "#!/bin/sh\necho tested\n", 0o755)
        self.write("build/debug/build/antt/2b/out/antt", "#!/bin/sh\necho antt\n", 0o755)
        self.write("build/debug/build/libc/3c/out/build-script-build", "", 0o755)
        self.write("build/debug/build/antt/4d/out/libantt.rlib")
        self.write("test-programs.json", json.dumps([{"program": str(self.program)}]))
        (self.root / "build/tmp").mkdir()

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
            self.tool["pack"](self.root, self.file, self.tree)
        self.root.rename(self.at / "of the builder")
        return self.tool["sha256"](self.file)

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
        self.assertFalse(self.root.exists())
        self.file.write_bytes(whole)
        self.write("build/debug/another", "", 0o755)
        self.refused("already has build", "take", told)
        shutil.rmtree(self.root)
        (self.tree / "source").write_text("changed")
        self.refused("aren't as in the commit", "take", told)
        self.commit("two")
        self.refused("these programs are of", "take", told)

    def test_programs_of_another_folder_are_not_taken(self):
        told, self.root = self.pack(), self.at / "elsewhere"
        self.refused("these programs are of", "take", told)

    def test_what_no_commit_has_or_what_is_incomplete_is_not_packed(self):
        (self.tree / "new").write_text("")
        self.refused("aren't as in the commit", "pack")
        (self.tree / "new").unlink()
        self.program.chmod(0o644)
        self.refused("is no program in", "pack")
        self.write("test-programs.json", "[]")
        self.refused("names no program", "pack")
        self.assertFalse(self.file.exists())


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
            program.write_text(f'#!/bin/sh\necho "{name} incremental=$CARGO_INCREMENTAL $*" >> "$SAID"\n')
            program.chmod(0o755)

    def stand_in(self, names):
        """Each of these functions only says its name here, and Cargo and the tools say what they are asked."""
        text = self.text
        for name in names:
            share = " ${SHARE:-all}" if name == "the_tests" else ""
            text = re.sub(rf"(?ms)^{name}\(\) \{{\n.*?^\}}\n", lambda _, it=f'{name}() {{ step "{name}{share}"; }}\n': it, text)
        (self.at / "antt/devloop.sh").write_text(text)

    def run_it(self, *arguments):
        """The steps of the run, and what it asked of Cargo and of the tools for the test programs."""
        out, said = self.at / "out", self.at / "said"
        shutil.rmtree(out, ignore_errors=True)
        said.write_text("")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CARGO", "RUST", "DEVLOOP", "FMT_CHECK"))}
        env.update(PATH=f"{self.at / 'bin'}:{env['PATH']}", DEVLOOP_TARGET_DIR=str(out), SAID=str(said), HANDED_SHA256="the-hash")
        command = ["bash", self.at / "antt/devloop.sh", *arguments]
        done = subprocess.run(command, cwd=self.at, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if done.returncode:
            return done.returncode, done.stdout
        rows = [line.split("\t") for line in (out / "times.tsv").read_text().splitlines()]
        steps = [row[3] for row in rows if row[0] == "step" and not row[3].startswith(("build dirs: ", "(waits for the lane "))]
        asked = [line for line in said.read_text().splitlines() if "times.py" not in line]
        return Counter(steps), asked

    def test_the_optimization_levels_of_the_test_build(self):
        """At level 3 even a library can change which stack limits the elaborator meets on ARM64."""
        libraries = ["appendvec", "bytes", "formats", "matches", "terms", "text", "tree", "values"]
        crates = ['"*"', *(f"antt-{name}" for name in libraries)]
        options = "".join(f" --config profile.dev.package.{name}.opt-level=3" for name in crates)
        uname = self.at / "bin/uname"
        for machine in ("Linux", "Darwin"):
            with self.subTest(machine):
                uname.write_text(f"#!/bin/sh\necho '{machine}'\n")
                uname.chmod(0o755)
                steps, commands = self.run_it()
                self.assertIsInstance(steps, Counter, commands)
                want = "--workspace" + (options if machine == "Linux" else "")
                [build] = [line for line in commands if "par_tests.py build" in line]
                [docs] = [line for line in commands if line.startswith("cargo incremental= test --workspace")]
                self.assertEqual(build.split(" -- ")[1:], [want])
                self.assertEqual(docs, f"cargo incremental= test {want} --doc")
                self.assertFalse([line for line in commands if line not in (build, docs) and "profile." in line])

    def test_the_jobs_together_are_the_whole_run(self):
        whole, asked = self.run_it()
        self.assertEqual(len(self.long), 11)
        self.assertEqual({name for name in whole if " " not in name}, {*self.long} - {"the_tests"})
        self.assertEqual([it for it in asked if "incremental= " not in it], [])
        builds = [it.partition("par_tests.py ")[2] for it in asked if "par_tests.py build" in it]
        self.assertEqual(len(builds), 1)
        [building] = [step for step in whole if "are built" in step]
        together, handed = Counter(), []
        for job in ("programs", "checks-1", "checks-2", "tests-1/3", "tests-2/3", "tests-3/3"):
            steps, asked = self.run_it(f"--job={job}", *(["--handed=file"] if job[0] != "c" else []))
            self.assertEqual([it for it in asked if "incremental=0 " not in it], [])
            self.assertEqual(building in steps, job == "programs")
            handed += [it.partition("handed.py ")[2] for it in asked if "handed.py" in it]
            # (it builds the same programs, or the others would share fewer and nobody would miss any)
            here = [it.partition("par_tests.py ")[2] for it in asked if "par_tests.py build" in it]
            self.assertEqual(here, builds if job == "programs" else [])
            together += steps
        out = self.at / "out"
        self.assertEqual(handed, [f"pack {out} {self.at}/file"] + 3 * [f"take {out} {self.at}/file the-hash"])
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
        (self.at / "antt/crates").symlink_to(ANTT / "crates")
        self.stand_in([name for name in self.long if name != "the_tests"])
        out, long = self.at / "out", "tools/par-tests/landing-skip-tests.txt"
        for arguments, option, share in (
            ([], "--ignored", ""),
            (["--landing"], "--without", ""),
            (["--part=2/3"], "--ignored", "--share 2/2 "),
            (["--job=tests-9/25", "--handed=file"], "--ignored", "--share 9/25 "),
            (["--job=tests-25/25", "--handed=file"], "--ignored", "--share 25/25 "),
            *([[f"--job=tests-{part}/3", "--handed=file"], "--ignored", f"--share {part}/3 "] for part in (1, 2, 3)),
        ):
            with self.subTest(arguments):
                _, asked = self.run_it(*arguments)
                runs = [it.partition("par_tests.py ")[2] for it in asked if "par_tests.py run" in it]
                files = f"{out}/test-programs.json --times {out}/times.tsv", f"--account {out}/account.json"
                evidence = " --attest the-hash" if "--handed=file" in arguments else ""
                self.assertEqual(runs, [f"run {files[0]} {option} {long} {share}{files[1]}{evidence}"])

    def test_a_lane_that_nobody_waits_for_fails_the_run(self):
        self.assertIn("the_judges_builds", self.run_it("--job=checks-2")[0])
        self.text = self.text.replace('for l in "${AUDITS[@]}"; do join "$l"; done\n', "")
        self.stand_in(self.long)
        status, said = self.run_it("--job=checks-2")
        self.assertEqual(status, 1, said)
        self.assertIn("nothing waited for these lanes", said)

    def test_a_job_that_there_is_not_does_not_start(self):
        for arguments in (
            ["--job=checks-3"],
            ["--job=programs"],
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
