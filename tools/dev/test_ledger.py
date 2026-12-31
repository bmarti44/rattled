# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Which step, test or program each second of the processors goes to, on a made-up machine."""

import contextlib
import gzip
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import ledger
import measure

SECOND = 100  # ticks
SCRATCH = "0a" * 16
OUT = "bazel-out/k8-fastbuild/bin"


class Machine:
    """A made-up /proc."""

    def __init__(self, folder):
        self.folder, self.busy, self.idle, self.all = Path(folder), 0, 0, {}
        self.tick(0, 0)
        for number, parent, comm, words in (
            (1, 0, "systemd", "/sbin/init"),
            (2, 0, "kthreadd", ""),
            (20, 2, "kswapd0", ""),
            (30, 1, "Runner.Listener", "/home/runner/Runner.Listener run"),
            (31, 30, "bash", "bash -e step.sh"),
            (40, 1, "cron", "cron -f"),
            (os.getpid(), 31, "python3", "python3 tools/ci/measure.py part-1 tools/ci/tests.py"),
        ):
            self.start(number, parent, comm, words)

    def tick(self, busy, idle):
        self.busy, self.idle = self.busy + busy, self.idle + idle
        (self.folder / "stat").write_text(f"cpu  {self.busy} 0 0 {self.idle} 3 0 0 5 0 0\ncpu0 1 1 1\n")

    def start(self, number, parent, comm, words="", variables=""):
        self.all[number] = [parent, comm, 0, 0]
        (self.folder / str(number)).mkdir()
        self.runs(number, comm, words, variables)

    def runs(self, number, comm, words="", variables=""):
        """The process goes on as this program."""
        self.all[number][1] = comm
        folder = self.folder / str(number)
        (folder / "cmdline").write_text("".join(f"{word}\0" for word in words.split()))
        (folder / "environ").write_text("".join(f"{it}\0" for it in ["SECRET=hidden", *variables.split()]))
        self.uses(number, 0)

    def uses(self, number, ticks, others=0):
        """`others` is what children used that no look saw."""
        process = self.all[number]
        process[2], process[3] = process[2] + ticks, process[3] + others
        said = ["S", str(process[0]), *["0"] * 9, str(process[2]), "0", str(process[3]), "0", *["0"] * 4, str(1000 + number)]
        (self.folder / str(number) / "stat").write_text(f"{number} ({process[1]}) {' '.join(said)}\n")

    def ends(self, number, more=0):
        """It used so much since the last look, and its parent asks for its status."""
        parent, _, own, waited = self.all.pop(number)
        shutil.rmtree(self.folder / str(number))
        self.uses(parent, 0, own + more + waited)


class LedgerTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / "proc").mkdir()
        self.machine = Machine(self.folder / "proc")
        sysconf = os.sysconf
        ticks = mock.patch.object(os, "sysconf", side_effect=lambda key: SECOND if key == "SC_CLK_TCK" else sysconf(key))
        ticks.start()
        self.addCleanup(ticks.stop)

    def begin(self):
        """Its thread doesn't run, so that a test says when it looks."""
        book = ledger.Ledger("part-1", self.folder / "proc")
        book.thread = mock.Mock(**{"is_alive.return_value": False})
        return book

    def finish(self, book):
        with contextlib.redirect_stdout(io.StringIO()) as said:
            book.finish(self.folder / "costs.json.gz")
        text = gzip.decompress((self.folder / "costs.json.gz").read_bytes()).decode()
        self.assertNotIn("hidden", text)
        self.assertIn("looks at what used the processors took", said.getvalue())
        return json.loads(text)

    def bazel(self):
        self.machine.start(100, 1, "java", "bazel(rattle) --output_base=/home/runner/x")

    def step(self, number, label, comm="rattle"):
        """The three processes of a step: Bazel's wrapper, the script and the compiler."""
        output = f"--output {OUT}/{label}"
        self.machine.start(number, 100, "process-wrapper", f"process-wrapper --timeout=0 bash rattle/bazel/checked.sh {output}")
        self.machine.start(number + 1, number, "bash", f"bash rattle/bazel/checked.sh {output}")
        self.machine.start(number + 2, number + 1, comm, f"build/rattle {label.rpartition('.')[2]} {output}")

    def test_steps_and_what_the_last_look_missed(self):
        self.bazel()
        self.machine.uses(100, 5000)  # before the command, so it doesn't count
        book = self.begin()
        self.step(200, "library/core/core.theorem")
        self.step(300, "library/std/std.linked-theorem")
        self.machine.uses(100, 40)
        self.machine.uses(202, 500)
        self.machine.uses(302, 100)
        book.look()
        self.machine.uses(202, 300)
        for number in (202, 201, 200):
            self.machine.ends(number, more=70 if number == 202 else 0)
        book.look()
        self.machine.uses(302, 50)
        self.machine.tick(1100, 200)
        kept = self.finish(book)
        self.assertEqual(
            kept["steps"],
            {
                "library/core/core.theorem": [1, 8.7, "RattleTheorem"],
                "library/std/std.linked-theorem": [1, 1.5, "RattleLinkedTheorem"],
            },
        )
        self.assertEqual(kept["others"], {"Bazel": 0.4})
        self.assertEqual((kept["busy"], kept["idle"]), (11, 2))
        self.assertEqual([busy for _, busy in kept["looks"]], [0, 0, 11])

    def test_steps_that_no_look_saw_do_not_count_for_one_that_ended_beside_them(self):
        for looks in (1, 2):
            with self.subTest(looks=looks):
                self.setUp()
                self.bazel()
                book = self.begin()
                self.step(200, "a/a.theorem")
                for _ in range(looks):
                    self.machine.uses(202, 200)
                    book.look()
                for number in (202, 201, 200):
                    self.machine.ends(number)
                self.machine.uses(100, 0, others=1000)
                kept = self.finish(book)
                # At most what it had used since the look before, and a second.
                self.assertEqual(kept["steps"]["a/a.theorem"], [1, 2 * looks + 2 + 1.01, "RattleTheorem"])
                self.assertEqual(kept["steps"]["steps too short to see"], [0, 6.99, ""])

    def test_names_hold_nothing_but_plain_paths(self):
        """What a job keeps is public, and a command can hold a secret."""
        for words, name in (
            (["bash", "-c", "cd /a/b && login hidden"], "bash"),
            (["bash", "-c", "x/y\nhidden"], "bash"),
            (["sudo", "KEY=a/hidden", "--key=/hidden", "/x/tool", "hidden"], "tool"),
            (["python3", "https://me:hidden@example.com/hidden", "tools/a.py"], "a.py"),
            (["/x/serve hidden", "hidden"], "serve"),
            (["a|b\n`c`"], "a?b??c?"),
            (["rustc", "--crate-name", "a\nhidden"], "rustc a"),
            (["curl", "--output", "/x/out/a hidden"], "curl"),
            (["tool", f"--out={OUT}/a/b.o?key=hidden"], "tool"),
            (["process-wrapper", f"--out={OUT}/a/b.o?key=hidden"], "a/b.o"),
            (["rattle", "theorem", "--output", f"{OUT}/a/b.theorem hidden"], "a/b.theorem"),
            (["rattle", "hidden=1", "--output", "/x/hidden:1"], "rattle"),
        ):
            with self.subTest(words=words):
                self.assertEqual(ledger.called(words, "comm")[0], name)
        self.assertEqual(ledger.called([], "kworker/0:1\n|")[0], "kworker/0:1??")

    def test_a_tests_own_bazel_counts_for_the_test(self):
        self.bazel()
        book = self.begin()
        label = "//tests/verdict:command_test"
        # A look can see Bazel's child before it runs the test's program.
        self.machine.start(200, 100, "java", "bazel(rattle)")
        self.machine.uses(200, 1)
        book.look()
        variables = f"TEST_TARGET={label} TEST_TMPDIR=_tmp/{SCRATCH}"
        self.machine.runs(200, "process-wrapper", "process-wrapper test-setup.sh", variables)
        self.machine.start(201, 200, "bash", "bash tests/verdict/command_test.sh", variables)
        self.machine.uses(201, 9)
        inner = f"bazel(inner) --output_user_root=/home/runner/execroot/_main/_tmp/{SCRATCH}/_bazel"
        self.machine.start(400, 1, "java", inner)
        self.machine.uses(400, 100)
        self.machine.start(401, 400, "process-wrapper", "process-wrapper x")
        self.machine.start(402, 401, "rattle", f"rattle contracts --output {OUT}/library/core/core.contracts")
        self.machine.uses(402, 700)
        self.machine.start(403, 201, "rattle", "rattle theorem --output /tmp/work/hello/out/core.theorem")
        self.machine.uses(403, 300)
        book.look()
        for number in (402, 401):
            self.machine.ends(number, more=5)
        book.look()
        kept = self.finish(book)
        self.assertEqual(kept["steps"], {})
        [[number, seconds, inside]] = [kept["tests"][label]]
        self.assertEqual((number, seconds), (1, 11.2))
        self.assertEqual((inside["library/core/core.contracts"], inside["hello: core.theorem"]), (7.1, 3))
        self.assertAlmostEqual(sum(inside.values()), seconds)

    def test_a_bazel_of_a_test_that_no_look_saw(self):
        self.bazel()
        book = self.begin()
        self.machine.start(400, 1, "java", f"bazel(inner) --output_base=/x/_tmp/{SCRATCH}/base")
        self.machine.uses(400, 100)
        self.assertEqual(self.finish(book)["tests"], {"a test in 0a0a0a0a": [1, 1, {"bazel(inner)": 1}]})

    def test_a_test_with_much_inside_names_the_most(self):
        self.bazel()
        book = self.begin()
        self.machine.start(200, 100, "bash", "bash a_test.sh", f"TEST_TARGET=//a:a_test TEST_TMPDIR=/x/_tmp/{SCRATCH}")
        for number in range(5):
            self.machine.start(300 + number, 200, f"p{number}", f"/bin/p{number}")
            self.machine.uses(300 + number, 100 * (number + 1))
        with mock.patch.object(ledger, "INSIDE", 2):
            kept = self.finish(book)
        self.assertEqual(kept["tests"], {"//a:a_test": [1, 15, {"p4": 5, "p3": 4, "4 others": 6}]})

    def test_programs_without_bazel(self):
        book = self.begin()
        self.machine.start(500, os.getpid(), "bash", "bash antt/devloop.sh")
        self.machine.uses(500, 10)
        book.look()
        for number, comm, words in (
            (501, "rustc", "/x/bin/rustc --crate-name antt_elab --edition=2024 --test"),
            (502, "clippy-driver", "clippy-driver rustc --crate-name=antt"),
            (503, "antt_elab-2dc32", "/x/deps/antt_elab-2dc3292e99bac47b --ignored"),
            (504, "antt_elab-2dc32", "/x/deps/antt_elab-2dc3292e99bac47b"),
            (505, "sudo", "sudo --preserve-env env PATH=/usr/bin:/bin bazelisk"),
        ):
            self.machine.start(number, 500, comm, words)
            self.machine.uses(number, 200)
        self.machine.uses(500, 0, others=30)
        for number, ticks in ((20, 70), (30, 60), (40, 50), (os.getpid(), 20)):
            self.machine.uses(number, ticks)
        self.machine.uses(1, 0, others=999)  # processes whose own parent had ended, which count where they were
        kept = self.finish(book)
        self.assertEqual(
            kept["programs"],
            {
                "devloop.sh": [1, 0.1],
                "rustc antt_elab --test": [1, 2],
                "clippy-driver antt": [1, 2],
                "antt_elab --ignored": [1, 2],
                "antt_elab": [1, 2],
                "sudo": [1, 2],
                "devloop.sh's, too short to see": [0, 0.3],
            },
        )
        self.assertEqual(kept["others"], {"the kernel": 0.7, "GitHub's agent": 0.6, "the system": 0.5, "measure.py": 0.2})

    def test_another_job_on_the_same_machine(self):
        owner = ledger.Ledger.owner
        with mock.patch.object(
            ledger.Ledger, "owner", staticmethod(lambda folder: 1234 if folder.name == "600" else owner(folder))
        ):
            book = self.begin()
            self.machine.start(600, 1, "java", "bazel(rattle)")
            self.machine.start(601, 600, "rattle", f"rattle theorem --output {OUT}/a.theorem")
            self.machine.uses(601, 100)
            kept = self.finish(book)
        self.assertEqual((kept["others"], kept["steps"]), ({"another job": 1}, {}))

    def test_a_number_that_another_process_gets(self):
        book = self.begin()
        self.machine.start(500, os.getpid(), "a", "/bin/a")
        self.machine.uses(500, 100)
        book.look()
        self.machine.ends(500)
        self.machine.start(500, os.getpid(), "b", "/bin/b")
        self.machine.uses(500, 30)
        stat = self.folder / "proc/500/stat"
        stat.write_text(stat.read_text().replace("1500", "9999"))
        self.assertEqual(self.finish(book)["programs"], {"a": [1, 1], "b": [1, 0.3]})

    def test_faults_change_nothing(self):
        with mock.patch.object(ledger, "EVERY", 0), contextlib.redirect_stdout(io.StringIO()) as said:
            book = ledger.Ledger("a", self.folder / "proc")
            with mock.patch.object(book, "all", side_effect=ValueError("planted")):
                book.thread.start()
                book.thread.join(timeout=60)  # it gives up by itself
                self.assertEqual(book.faults, ledger.FAULTS)
                book.finish(self.folder / "none")
            self.assertFalse((self.folder / "none").exists())
            book.finish(self.folder / "no/such/folder")
            for content in ("", "cpu 1 2\n", "intr 1"):
                (self.folder / "proc/stat").write_text(content)
                with self.assertRaises(ValueError):
                    ledger.Ledger("a", self.folder / "proc")
        self.assertIn("isn't kept: ValueError('planted')", said.getvalue())
        self.assertIn("isn't kept: FileNotFoundError", said.getvalue())

    def test_a_process_that_ends_while_it_is_read(self):
        book = self.begin()
        for number, file in ((500, "cmdline"), (501, "environ"), (502, "stat")):
            self.machine.start(number, os.getpid(), "a", "/bin/a")
            (self.folder / "proc" / str(number) / file).unlink()
        self.machine.start(503, os.getpid(), "b) (", "")
        (self.folder / "proc/504").mkdir()
        (self.folder / "proc/504/stat").write_text("504 (a")
        self.assertEqual(self.finish(book)["programs"], {"a": [2, 0], "b) (": [1, 0]})

    def test_measure_keeps_a_ledger_with_several_looks(self):
        warnings.simplefilter("ignore", ResourceWarning)  # measure.py leaves its pipe to the end of the program
        begin, here = ledger.begin, os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.folder)
        command = ["measure.py", "part-1", sys.executable, "-c", "import time; time.sleep(0.5); raise SystemExit(3)"]
        with (
            mock.patch.object(ledger, "EVERY", 0.01),
            mock.patch.object(ledger, "begin", lambda name: begin(name, self.folder / "proc")),
            mock.patch.object(measure, "fenced", lambda name, words: contextlib.nullcontext(words)),
            mock.patch.object(measure, "servers", return_value=[]),
            mock.patch.object(measure, "used_gib", return_value=1.0),
            mock.patch.object(measure, "processes", return_value=[]),
            mock.patch.object(sys, "argv", command),
            mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}),
        ):
            for works in (True, False):
                with (
                    self.subTest(works=works),
                    mock.patch.object(ledger, "Ledger", ledger.Ledger if works else mock.Mock(side_effect=OSError("planted"))),
                    mock.patch.object(measure, "processor", return_value="A B, 2 MHz"),
                    contextlib.redirect_stdout(io.StringIO()) as said,
                    self.assertRaises(SystemExit) as end,
                ):
                    measure.main()
                self.assertEqual(end.exception.code, 3)
                self.assertEqual(json.loads(Path("part-1.json").read_text())["processor"], "A B, 2 MHz")
                self.assertIn("\n\nThe first processor: A B, 2 MHz\n\n| Part |", said.getvalue())
                file = self.folder / "costs-part-1.json.gz"
                self.assertEqual(file.exists(), works)
                if works:
                    kept = json.loads(gzip.decompress(file.read_bytes()))
                    self.assertGreater(len(kept["looks"]), 2)  # one is the last, which needs no thread
                    self.assertEqual((kept["name"], kept["failed_looks"]), ("part-1", [0, ""]))
                    file.unlink()

    def test_measure_keeps_what_proof_steps_say_of_their_time(self):
        warnings.simplefilter("ignore", ResourceWarning)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.folder)
        rows = ["INFO: From Checking the theorem of //a:a:", "rattle-time-v1 a theorem.prove 5", "proof-family-v1 7 end"]
        file = self.folder / "times-part-1.log.gz"
        for said, kept in ((["b", *rows, "c -v1 d"], rows), (["b", rows[0]], None), (rows, "no room")):
            command = [sys.executable, "-c", f"print({chr(10).join(said)!r}); raise SystemExit(3)"]
            with (
                self.subTest(kept=kept),
                mock.patch.object(ledger, "begin", return_value=None),
                mock.patch.object(measure, "fenced", lambda name, words: contextlib.nullcontext(words)),
                mock.patch.object(measure, "servers", return_value=[]),
                mock.patch.object(measure, "used_gib", return_value=1.0),
                mock.patch.object(measure, "processes", return_value=[]),
                mock.patch.object(
                    measure.gzip, "open", mock.Mock(side_effect=OSError(28, kept)) if kept == "no room" else gzip.open
                ),
                mock.patch.object(sys, "argv", ["measure.py", "part-1", *command]),
                mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}),
                contextlib.redirect_stdout(io.StringIO()) as out,
                self.assertRaises(SystemExit) as end,
            ):
                measure.main()
            self.assertEqual(end.exception.code, 3)
            self.assertIn("\n".join(said) + "\n", out.getvalue())
            self.assertEqual("isn't kept: OSError(28, 'no room')" in out.getvalue(), kept == "no room")
            self.assertEqual(file.exists(), kept == rows)
            if file.exists():
                self.assertEqual(gzip.decompress(file.read_bytes()).decode().splitlines(), rows)
                file.unlink()

    def test_begin(self):
        with contextlib.redirect_stdout(io.StringIO()) as said, mock.patch.object(os.path, "exists", return_value=False):
            self.assertIsNone(ledger.begin("a"))
        self.assertEqual(said.getvalue(), "")
        with (
            contextlib.redirect_stdout(io.StringIO()) as said,
            mock.patch.object(os.path, "exists", return_value=True),
            mock.patch.object(ledger, "Ledger", side_effect=OSError("planted")),
        ):
            self.assertIsNone(ledger.begin("a"))
        self.assertIn("isn't kept: OSError('planted')", said.getvalue())


if __name__ == "__main__":
    unittest.main()
