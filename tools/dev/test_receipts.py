# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What a job's receipts say, what in Bazel's folder doesn't fit them, and how the reports of several jobs are compared.

These hold for each kind of job. test_shares.py, test_shared_library.py and test_arm64_shares.py have what one kind asks besides.
check_kept.py looks at real receipts.
"""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from receipts_for_tests import leave, receipts, row, say, sha, write

KEY, OTHER, STEP, TYPING = "a" * 64, "b" * 64, "library/core/core.theorem", "library/std/std.typing"
LOGIC = "bazel/checked_logic.logic"
BIN = "bazel-out/k8-opt/bin"


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        self.rattle = Path("rattle")
        (self.rattle / receipts.BEGUN).mkdir(parents=True)
        (self.rattle / BIN).mkdir(parents=True)


class Receipts(Case):
    def receipt(self, it, what):
        return self.rattle / receipts.BEGUN / f"{it.id}.{what}"

    def began(self):
        return [it.id for it in receipts.read(self.rattle)[0] if it.what == "began"]

    def faults(self, *expected, **how):
        """Each of these words is in a fault of its own, and there is no other. The step has its receipts."""
        steps, errors = receipts.read(self.rattle)
        errors += receipts.faults(self.rattle, steps, **how)
        self.assertEqual(len(errors), len(expected), errors)
        for words in expected:
            self.assertTrue(any(words in it for it in errors), (words, errors))
        return steps

    def test_what_a_receipt_says(self):
        files = {STEP: b"one", "library/core/core.rti": b"two"}
        it = leave(self.rattle, "made", STEP, KEY, b"packed", files=files)
        self.assertEqual(
            self.receipt(it, "made").read_text(),
            f"{BIN}\n{STEP}\n{KEY}\n{sha(b'packed')}\n{sha(b'one')}  {STEP}\n{sha(b'two')}  library/core/core.rti\n",
        )
        self.assertEqual(self.receipt(it, "began").read_text(), f"{BIN}\n{STEP}\n{KEY}\n-\n-  {STEP}\n-  library/core/core.rti\n")
        self.assertEqual(receipts.read(self.rattle), ([it], []))
        self.assertEqual((it.archive, it.outputs), (sha(b"packed"), {path: sha(data) for path, data in files.items()}))
        taken = leave(self.rattle, "taken", STEP, KEY, b"packed", files=files)
        self.assertEqual(self.receipt(taken, "taken").read_text(), self.receipt(it, "made").read_text())

    def test_what_is_no_receipt(self):
        """Each of these could hide that two files differ, or that a step didn't end."""
        it = leave(self.rattle, "made", STEP, KEY)
        folder, good = self.rattle / receipts.BEGUN, self.receipt(it, "made").read_text()
        lines = good.splitlines()
        cases = {
            "cut": good[:-1],
            "empty": "",
            "no outputs": "\n".join(lines[:4]) + "\n",
            "another step first": good.replace(f"  {STEP}", "  library/core/other.theorem"),
            "no configuration": good.replace(BIN, "bazel-bin"),
            "a path in place of the configuration": good.replace(BIN, f"{BIN}/library"),
            "one file twice": good + lines[-1] + "\n",
            "a path that leaves": good + f"{KEY}  ../x\n",
            "a whole path": good + f"{KEY}  /x\n",
            "no path": good + f"{KEY}\n",
            "no hash": good.replace(lines[4][:64], "-"),
            "a short hash": good.replace(lines[4][:64], "abc"),
            "a key and no archive": good.replace(lines[3] + "\n", "-\n", 1),
            "an archive and no key": good.replace(KEY, "-", 1),
            "an empty key": good.replace(KEY, "", 1).replace(lines[3], "-", 1),
        }
        for why, text in cases.items():
            with self.subTest(why):
                (folder / "another1.made").write_text(text)
                found, [error] = receipts.read(self.rattle)
                self.assertEqual(found, [it], "it hides no other")
                self.assertIn("unreadable receipt another1.made", error)
        (folder / "another1.made").unlink()
        for name in ("another1", "another1.ended", "short.made", "much_longer.made", f"{KEY}.12345678", ".made"):
            (folder / name).write_text(good)
            self.assertIn(f"unreadable receipt {name}", receipts.read(self.rattle)[1][0])
            (folder / name).unlink()
        (folder / "another1.taken").write_text(good.replace(f"{sha(b'proof')}  ", "-  "))  # nobody could compare its output
        self.assertEqual(len(receipts.read(self.rattle)[1]), 1)
        (folder / "another1.taken").unlink()
        (folder / "another1.made").symlink_to(self.receipt(it, "made").name)
        self.assertEqual(len(receipts.read(self.rattle)[1]), 1)

    def test_a_step_that_was_stopped_before_it_had_written_one(self):
        (self.rattle / receipts.BEGUN / "new.12345678").write_text("half")
        self.assertEqual(receipts.read(self.rattle), ([], []))

    def test_each_execution_has_an_end_of_its_own(self):
        """Another one that came to its end, or that was taken, makes up for none."""
        first = leave(self.rattle, "began", STEP, KEY)
        leave(self.rattle, "made", STEP, KEY)
        leave(self.rattle, "taken", STEP, KEY)
        self.assertEqual(self.began(), [first.id])
        write(self.rattle, row("made", STEP, KEY)._replace(id=first.id))
        self.assertEqual(self.began(), [])

    def test_an_end_counts_only_for_the_step_that_began(self):
        """With only the id, another step's end made a theorem that was refused disappear. So all that began has to be the same."""
        good = row("made", STEP, KEY)
        other = {
            "another step": row("made", TYPING, KEY),
            "another key": row("made", STEP, OTHER),
            "no key": row("made", STEP),
            "another configuration": row("made", STEP, KEY, configuration="k8-fastbuild"),
            "another output more": row("made", STEP, KEY, files={STEP: b"", TYPING: b""}),
        }
        for why, made in {"all the same": good, **other}.items():
            with self.subTest(why):
                began = leave(self.rattle, "began", STEP, KEY)
                write(self.rattle, made._replace(id=began.id))
                steps, errors = receipts.read(self.rattle)
                self.assertEqual([it.what for it in steps].count("began"), why != "all the same")
                self.assertEqual([it.what for it in steps].count("made"), 1, "and it is still compared")
                self.assertEqual(bool(errors), why != "all the same")
                shutil.rmtree(self.rattle / receipts.BEGUN)

    def test_an_end_without_a_beginning_and_an_id_that_two_steps_have(self):
        first = leave(self.rattle, "made", STEP, KEY)
        write(self.rattle, first._replace(id="another1"))
        self.faults("but no receipt says that another1 began it")
        write(self.rattle, first._replace(id="another1"), "began")
        self.faults()
        second = leave(self.rattle, "taken", TYPING, KEY)
        self.faults()
        self.receipt(second, "taken").rename(self.receipt(first, "taken"))
        self.faults(f"the receipts {first.id} are of more than one step: {STEP} made, {TYPING} taken")
        self.receipt(first, "made").unlink()
        self.receipt(first, "began").unlink()
        write(self.rattle, row("began", "a/a.typing")._replace(id=first.id))
        self.faults("are of more than one step", "a/a.typing began with no key and didn't end")

    def test_a_step_that_made_two_files(self):
        for data in (b"one", b"two", b"one"):
            leave(self.rattle, "made", STEP, data=data)
        self.assertEqual({it.outputs[STEP] for it in receipts.read(self.rattle)[0]}, {sha(b"one"), sha(b"two")})

    def test_a_record_in_any_of_bazels_folders_needs_a_receipt(self):
        for name in (f"{BIN}/{STEP}.record", "bazel-out/other/bin/external/up+/a.theorem.compiler-record"):
            folder = self.rattle / name
            folder.mkdir(parents=True)
            (folder / f"{KEY}.tar").write_bytes(b"proof")
            self.faults(f"{name.rpartition('.')[0]} has a record that no receipt speaks of: {folder.name}/{KEY}.tar")
            (folder / f"{KEY}.tar").unlink()
            self.faults(f"no receipt speaks of: {folder.name}/")
            folder.rmdir()
        # A receipt of another configuration, step or kind is none of its own.
        for what, name, configuration in (("made", STEP, "k8"), ("made", "a/a.theorem", "k8-opt"), ("taken", STEP, "k8-opt")):
            leave(self.rattle, what, name, KEY, configuration=configuration)
        self.faults()
        record = self.rattle / BIN / f"{STEP}.record"
        (record / f"{KEY}.taken").unlink()
        (record / f"{KEY}.tar").write_bytes(b"proof")
        self.faults(f"no receipt speaks of: core.theorem.record/{KEY}.tar", f"the record {KEY}.taken of {BIN}/{STEP} is gone")

    def test_a_record_has_one_whole_file(self):
        for what, good, wrong in (("made", b"proof", b""), ("taken", b"", b"partial")):
            it = leave(self.rattle, what, STEP, KEY)
            [file] = (self.rattle / it.place(f"{STEP}.record")).iterdir()
            file.write_bytes(wrong)
            self.faults(f"{BIN}/{STEP} has a damaged record core.theorem.record/{file.name}")
            file.write_bytes(good)
            file.with_name(f"{OTHER}.tar").write_bytes(b"other")
            self.faults("no receipt speaks of")
            file.with_name(f"{OTHER}.tar").unlink()
            file.rename("moved")
            file.symlink_to(Path("moved").resolve())
            self.faults("no receipt speaks of")
            file.unlink()
            Path("moved").rename(file)
            self.faults()
            file.parent.rename("record")
            file.parent.symlink_to(Path("record").resolve())
            self.faults("has a link in the place of its record core.theorem.record", "is gone")
            file.parent.unlink()
            Path("record").rename(file.parent)
            self.receipt(it, what).unlink()
            self.receipt(it, "began").unlink(missing_ok=True)

    def test_each_file_that_a_receipt_names_is_there_as_what_it_was(self):
        """With a key or without, made or taken. The record alone says nothing of the files that the next steps read."""
        extra = "library/core/core.rti"
        for what, key in (("made", ""), ("made", KEY), ("taken", KEY)):
            for path in (STEP, extra):
                with self.subTest(what=what, key=key, path=path):
                    it = leave(self.rattle, what, STEP, key, files={STEP: b"one", extra: b"two"})
                    file, other = self.rattle / BIN / path, Path("moved").resolve()
                    self.faults()
                    file.rename(other)
                    gone = f"{BIN}/{path} was {what} and is gone"
                    self.faults(gone)
                    file.symlink_to(other)
                    self.faults(gone)
                    file.unlink()
                    file.symlink_to("nowhere")
                    self.faults(gone)
                    file.unlink()
                    file.mkdir()
                    self.faults(gone)
                    file.rmdir()
                    for name in ("began", what):
                        self.receipt(it, name).unlink(missing_ok=True)

    def test_a_checked_logic_needs_a_receipt_and_its_receipt_the_folder(self):
        """It is a folder, whose files have other names than a proof. Without its receipts nobody would compare it. The compiler's
        crates and a target have more of them than the two that ship, and a later one counts as soon as the rule makes it."""
        for name in (LOGIC, "compiler/front_logic.logic", "compiler/front_threads_logic.logic", "targets/a/b/with_x86.logic"):
            it = leave(self.rattle, "made", name)
            self.faults()
            package = (self.rattle / name).parent
            package.mkdir(parents=True, exist_ok=True)
            (package / "BUILD.bazel").touch()
            self.faults()
            shutil.rmtree(self.rattle / BIN / name)
            self.faults(f"{BIN}/{name} was made and is gone")
            (self.rattle / BIN / name).touch()
            self.faults(f"{BIN}/{name} was made and is gone")
            (self.rattle / BIN / name).unlink()
            (self.rattle / BIN / name / "x").mkdir(parents=True)
            for what in ("began", "made"):
                self.receipt(it, what).unlink()
            self.faults(f"{BIN}/{name} has no receipt")
            shutil.rmtree(self.rattle / BIN / name)
        # The release's folder has copies, and is no package. And a package can have the name of a logic.
        (self.rattle / BIN / "bazel/release/checked_logic.logic").mkdir(parents=True)
        (self.rattle / BIN / "compiler/logic").mkdir(parents=True)
        self.faults()

    def test_two_checked_logics_that_differ(self):
        """A job whose receipt of one got lost once hid that, and was green."""
        for name in (LOGIC, "compiler/front_logic.logic"):
            job = [row("made", name, data=data) for data in (b"one", b"two")]
            self.assertRaisesRegex(
                ValueError,
                f"part 2 made {BIN}/{name}, but part 1 made another file",
                receipts.compare,
                {part: {"steps": [it], "offered": [], "shared": True} for part, it in enumerate(job, 1)},
            )

    def test_each_file_of_a_package_needs_a_receipt(self):
        file = self.rattle / BIN / STEP
        file.parent.mkdir(parents=True)
        file.write_bytes(b"proof")
        (self.rattle / "library/core").mkdir(parents=True)
        (self.rattle / "library/core/BUILD.bazel").touch()
        self.faults(f"{BIN}/{STEP} has no receipt")
        leave(self.rattle, "made", STEP)
        self.faults()

    def test_a_link_in_the_place_of_the_receipts(self):
        leave(self.rattle, "made", STEP)
        folder = self.rattle / receipts.BEGUN
        folder.rename("moved")
        folder.symlink_to(Path("moved").resolve())
        self.assertIn("is a link", str(receipts.read(self.rattle)[1]))

    def test_a_record_whose_size_cannot_be_read_hides_no_other(self):
        for name in (STEP, TYPING, "a/a.theorem"):
            leave(self.rattle, "made", name, KEY)
        (self.rattle / BIN / f"{TYPING}.record/{KEY}.tar").write_bytes(b"")
        real = os.path.getsize

        def getsize(path):
            if f"{STEP}.record" in path:
                raise OSError("the disk is broken")
            return real(path)

        with mock.patch.object(os.path, "getsize", side_effect=getsize):
            self.faults("unreadable folder. OSError('the disk is broken')", f"{TYPING} has a damaged record")

    def test_a_folder_that_cannot_be_read_is_a_fault(self):
        """That of a configuration too. All else is still looked at."""
        leave(self.rattle, "made", STEP, KEY)
        leave(self.rattle, "made", TYPING, OTHER)
        (self.rattle / BIN / f"{TYPING}.record" / f"{OTHER}.tar").write_bytes(b"")
        readers = {name: getattr(os, name) for name in ("scandir", "listdir")}
        for name in ("bazel-out", "bazel-out/k8-fastbuild", "bazel-out/k8-fastbuild/bin", f"{BIN}/library/x", f"{BIN}/a.record"):
            folder = self.rattle / name
            folder.mkdir(parents=True, exist_ok=True)

            def refuse(reader, path, folder=folder):
                if Path(path) == folder:
                    raise PermissionError(13, "no right", str(path))
                return readers[reader](path)

            with (
                self.subTest(name),
                mock.patch.object(os, "scandir", side_effect=lambda path: refuse("scandir", path)),
                mock.patch.object(os, "listdir", side_effect=lambda path: refuse("listdir", path)),
            ):
                errors = receipts.faults(self.rattle, receipts.read(self.rattle)[0])
                self.assertIn("no right", str(errors))
                self.assertIn("is gone" if name == "bazel-out" else "damaged record", str(errors))
            if name != "bazel-out":
                folder.rmdir()
        shutil.rmtree(self.rattle / "bazel-out")
        self.assertIn("unreadable folder", str(receipts.faults(self.rattle, [])))

    def test_a_green_job_made_some_proof(self):
        """An empty folder for receipts is there before any step runs. So that it can be read says nothing."""
        for tested, steps, whole in (
            ("success", [], False),
            ("success", [row("taken", STEP, KEY)], False),
            ("success", [row("made", STEP)], True),
            ("failure", [row("made", STEP)], False),
        ):
            errors = []
            receipts.report("steps-1.json", 1, tested, steps, errors)
            self.assertEqual(errors, [] if whole or tested == "failure" else ["no receipt says that this job made a proof"])
            self.assertEqual(json.loads(Path("steps-1.json").read_text())["whole"], whole)


class Compare(Case):
    """Jobs 1 and 2 made the step with the same bytes, and job 3 took it."""

    def setUp(self):
        super().setUp()
        self.small = row("made", "library/access/access.typing", data=b"small")  # which has no key
        self.made, self.taken = row("made", STEP, KEY), row("taken", STEP, KEY)
        for part in (1, 2, 3):
            self.say(part, self.taken if part == 3 else self.made)

    def say(self, name, *steps, small=True, **other):
        say(f"steps-{name}.json", name, *([self.small] if small else []), *steps, **other)

    def compare(self, by_path=True):
        reports, errors = receipts.reports(".", "steps")
        return receipts.compare(reports, by_path), errors

    def differ(self, words, **how):
        with self.assertRaisesRegex(ValueError, f"^{words}. Run all jobs again from scratch$"):
            self.compare(**how)
        notice = Path(f"{receipts.STOP}.txt")
        self.assertRegex(notice.read_text(), f"^{words}\n$")
        notice.unlink()

    def unread(self, words):
        """It is a fault, and no notice."""
        _, errors = self.compare()
        self.assertRegex("\n".join(errors), words)
        self.assertFalse(Path(f"{receipts.STOP}.txt").exists())

    def test_equal_files_pass(self):
        self.assertEqual(self.compare(), ({self.small.place(next(iter(self.small.outputs))), self.made.place()}, []))
        self.assertEqual(self.compare(by_path=False), (set(), []))

    def test_different_archives_with_one_key(self):
        same, later = f"another file with the same key {KEY}", "from an earlier run"
        for which in (STEP, "compiler/resolve/resolve.theorem"):
            for first, second, shared, words in (
                ("made", "made", True, f"part 2 made {which}, but part 1 made {same}"),
                ("made", "taken", True, f"part 2 took {which}, but part 1 made {same}"),
                ("taken", "taken", True, f"part 2 took {which}, but part 1 took {same}"),
                ("made", "taken", False, f"part 2 took {which} {later}, but part 1 made {same}"),
                ("taken", "taken", False, f"part 2 took {which} {later}, but part 1 took another file {later} with .* key {KEY}"),
            ):
                with self.subTest(which=which, first=first, second=second, shared=shared):
                    self.say(1, row(first, which, KEY), shared=shared)
                    self.say(2, row(second, which, KEY, b"other"), shared=shared, whole=False, errors=["a test failed"])
                    self.differ(words)
                    self.differ(words, by_path=False)
            # Another key is another question, whoever else has it. But these jobs ask the same at one path.
            self.say(2, row("taken", which, OTHER, b"other", files={which: b"proof"}))
            self.assertEqual(self.compare()[1], [])
            self.say(2, row("taken", which, OTHER, b"other"), shared=False)
            self.assertEqual(self.compare(by_path=False)[1], [])
            self.differ(f"part 2 took {BIN}/{which} from an earlier run, but part 1 took another file from an earlier run")

    def test_different_files_at_one_path(self):
        """Most steps have no key. These jobs have the same commit, compiler and options."""
        [path], other = self.small.outputs, self.small._replace(outputs=dict.fromkeys(self.small.outputs, sha(b"other")))
        self.say(3, other, small=False)
        self.differ(f"part 3 made {BIN}/{path}, but part 1 made another file")
        self.assertEqual(self.compare(by_path=False)[1], [], "the two ARM64 jobs of a system differ in an option")
        self.say(3, other._replace(configuration="bazel-out/k8-fastbuild/bin"), small=False)
        self.assertEqual(self.compare()[1], [])

    def test_what_was_taken_is_compared_at_its_path(self):
        """With one that was made without a key, with one of another key, or with one of its own archive, which was damaged as it
        was unpacked. A take never counts for a second maker."""
        good, other = {STEP: b"proof"}, {STEP: b"other"}
        self.say(2, small=False)
        for who, first, second in (
            ("made", row("made", STEP), row("taken", STEP, KEY, b"packed", files=other)),
            ("took", row("taken", STEP, OTHER, b"another", files=good), row("taken", STEP, KEY, b"packed", files=other)),
            ("made", row("made", STEP, KEY, b"packed", files=good), row("taken", STEP, KEY, b"packed", files=other)),
        ):
            with self.subTest(first=first, second=second):
                self.say(1, first)
                self.say(3, second)
                self.differ(f"part 3 took {BIN}/{STEP}, but part 1 {who} another file")
                self.say(3, second._replace(outputs=first.outputs))
                self.assertEqual(self.compare()[0], {self.small.place()})

    def test_jobs_that_differ_in_an_option_are_compared_by_path_each_alone(self):
        """The two ARM64 jobs of a system. One of them still has one question at each path."""
        made = row("made", STEP)
        self.say(3, made, row("made", STEP, data=b"other"))
        self.differ(f"part 3 made {BIN}/{STEP}, but part 3 made another file", by_path=False)
        self.say(3, made, row("taken", STEP, OTHER, b"other"), shared=False)
        self.differ(f"part 3 took {BIN}/{STEP} from an earlier run, but part 3 made another file", by_path=False)
        self.say(3, made, row("began", STEP, OTHER), whole=False)
        self.differ(f"part 3 began {BIN}/{STEP} and didn't end it, but part 3 made it", by_path=False)
        self.say(3, made)
        self.say(1, row("began", STEP), whole=False)
        self.assertEqual(self.compare(by_path=False), (set(), ["steps-1.json: part 1 has no whole report"]))

    def test_one_job_that_made_two_different_files(self):
        """Should a step have run twice, or in two configurations, its second file must not take the place of the first."""
        self.say(3, self.made, self.made._replace(configuration="bazel-out/k8-fastbuild/bin", archive=sha(b"other")))
        self.differ(f"part 3 made {STEP}, but part 1 made another file with the same key {KEY}")
        self.say(1, self.small._replace(outputs={TYPING: sha(b"x"), **self.small.outputs}))
        self.say(3, self.small, self.small._replace(outputs=dict.fromkeys(self.small.outputs, sha(b"other"))), small=False)
        self.differ(f"part 3 made {self.small.place()}, but part 1 made another file")

    def test_a_step_that_one_job_proved_and_another_did_not_end(self):
        """It was refused, died or was stopped. Who took it knows that somebody had proved it."""
        began = row("began", STEP, KEY)
        made, same = f"part 1 began {STEP} and didn't end it, but part 2", f"with the same key {KEY}"
        self.say(1, began, whole=False)
        self.differ(f"{made} made it {same}")
        self.say(2, self.taken, shared=False)
        self.differ(f"{made} took it from an earlier run {same}")
        self.say(2)
        self.differ(f"part 1 began {STEP} and didn't end it, but part 3 took it {same}", by_path=False)
        self.say(3, offered=[[STEP, KEY, sha(b"proof")]])
        self.differ(f"part 1 began {STEP} and didn't end it, but part 3 was offered it {same}")
        for key in (OTHER, KEY):  # nobody has proved this, or nobody at all
            self.say(1, row("began", STEP, key), whole=False)
            self.say(3)
            self.unread("^steps-1.json: part 1 has no whole report$")

    def test_a_step_without_a_key_that_another_job_made_or_took(self):
        """One job takes the library and another one makes it without a key. If that one is refused, only the path tells."""
        other = ("made", ""), ("made", KEY), ("taken", KEY)
        for what, key in other:
            self.say(1, row("began", STEP), whole=False)
            self.say(2)
            self.say(3, row(what, STEP, key), shared=False)
            took = "made it" if what == "made" else "took it from an earlier run"
            self.differ(f"part 1 began {BIN}/{STEP} and didn't end it, but part 3 {took}")
            self.unread_without_paths()

    def unread_without_paths(self):
        self.assertEqual(self.compare(by_path=False)[1], ["steps-1.json: part 1 has no whole report"])

    def test_a_job_that_proved_it_only_at_a_second_attempt(self):
        self.say(1, row("began", STEP, KEY), self.made, whole=False)
        self.say(2)
        self.say(3)
        self.differ(f"part 1 began {STEP} and didn't end it, but part 1 made it with the same key {KEY}")

    def test_each_step_that_did_not_end_is_looked_at(self):
        """One that nobody proved comes first, and with it another key. Otherwise a proof that the commit breaks could hide it."""
        steps = [row("began", *it) for it in (("a/a.theorem", OTHER), (STEP, OTHER), (STEP, KEY), (STEP, "c" * 64))]
        self.say(1, *steps, whole=False)
        self.differ(f"part 1 began {STEP} and didn't end it, but part 2 made it with the same key {KEY}", by_path=False)
        # These jobs ask the same at one path. So if the keys differ, such as by the compressor, the answers still may not.
        self.differ(f"part 1 began {BIN}/{STEP} and didn't end it, but part 2 made it")

    def test_what_a_job_was_offered_counts_though_its_maker_left_no_report(self):
        Path("steps-1.json").unlink()
        self.say(2)
        self.say(3, self.taken, offered=[[STEP, KEY, sha(b"other")]])
        self.differ(f"part 3 took {STEP}, but part 3 was offered another file with the same key {KEY}")

    def test_the_notice_keeps_what_another_comparison_wrote(self):
        Path(f"{receipts.STOP}.txt").write_text("the library's\n")
        self.say(1, row("made", STEP, KEY, b"other"))
        with self.assertRaises(ValueError):
            self.compare()
        self.assertRegex(Path(f"{receipts.STOP}.txt").read_text(), "^the library's\npart 2 made .*\n$")

    def test_a_report_lacks_no_field_and_hides_no_difference_if_it_does(self):
        """Without the list of its archives a report once passed that had shown two different ones."""
        self.say(2, self.made, row("began", TYPING, OTHER))
        self.unread("^steps-2.json: part 2 has no whole report$")  # though it says so, and nobody else has proved it
        self.say(2, self.made, self.made)
        self.unread("^steps-2.json: two of its steps have one id$")
        for name in receipts.FIELDS:
            for wrong in (None, {"x": 1}):
                with self.subTest(name=name, wrong=wrong):
                    self.say(1, self.made)
                    self.say(2, self.made, **{name: wrong})
                    self.unread(f"steps-2.json: (no `{name}`|KeyError.*{name}|.*another part's report)")
                    self.say(1, row("made", STEP, KEY, b"other"))
                    which = "part 3 took" if name in ("part", "steps") else "part 2 made"  # whatever of the report is there
                    self.differ(f"{which} {STEP}, but part 1 made another file with the same key {KEY}")

    def test_a_step_that_nobody_can_read_hides_no_other(self):
        good = self.made
        wrong = [
            None,
            "text",
            {"id": 1},
            [*good][:-2],
            [*good][:-1],
            [*good, 1],
            dict(enumerate(good)),
            good._replace(id="x"),
            good._replace(what="refused"),
            good._replace(configuration="bazel-bin"),
            good._replace(step=1),
            good._replace(step=[STEP]),
            good._replace(key=None),
            good._replace(key="x"),
            good._replace(archive=""),
            good._replace(outputs=[STEP]),
            good._replace(outputs={STEP: None}),
            good._replace(outputs={STEP: "x"}),
            good._replace(outputs={STEP: ""}),
            good._replace(outputs={"/" + STEP: KEY}),
            good._replace(outputs={TYPING: KEY}),
            good._replace(early=1),
            good._replace(what="taken", outputs={STEP: ""}),
            good._replace(what="began"),
        ]
        for it in wrong:
            with self.subTest(it=it):
                self.say(2, it, self.made)
                self.unread("^steps-2.json: unreadable step .*$")
        self.say(2, *wrong, row("made", STEP, KEY, b"other"))
        self.differ(f"part 2 made {STEP}, but part 1 made another file with the same key {KEY}")
        for it in (None, STEP, [STEP, KEY], [STEP, KEY, None], [STEP, "x", KEY], [1, KEY, KEY]):
            self.say(2, offered=[it, [STEP, KEY, sha(b"other")]])
            self.differ(f"part 2 was offered {STEP}, but part 1 made another file with the same key {KEY}")
            self.say(2, offered=[it])
            self.unread("^steps-2.json: unreadable offer .*$")

    def test_a_report_that_is_no_report(self):
        for text in ("", "{", "null", "[]", "1"):
            Path("steps-2.json").write_text(text)
            self.unread("^steps-2.json: .*Error")
        self.say(2, self.made, errors=["a proof has no receipt"])  # and yet it says that it's whole
        self.unread("^steps-2.json: part 2 has no whole report$")
        self.say(2)
        Path("steps-2.json").rename("steps-more.json")
        self.unread("^steps-more.json: .*another part's report")
        self.say(1, row("made", STEP, KEY, b"other"))
        self.differ(f"part 3 took {STEP}, but part 1 made another file with the same key {KEY}")

    def test_a_report_without_a_proof_is_none(self):
        """Every job makes some. Without this it could leave everything out, and say that it's whole."""
        for steps in ([], [self.taken], [row("began", TYPING, OTHER)]):
            self.say(3, *steps, small=False)
            self.unread("^steps-3.json: it made no proof")


if __name__ == "__main__":
    unittest.main()
