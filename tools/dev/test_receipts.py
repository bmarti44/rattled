# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Which receipts of proof steps count, and what in Bazel's folder has none. check_kept.py looks at real ones."""

import os
import tempfile
import unittest
from pathlib import Path

from receipts_for_tests import leave, receipts, sha

KEY, STEP = "a" * 64, "library/core/core.theorem"


class Receipts(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.rattle = Path(folder.name)
        (self.rattle / receipts.BEGUN).mkdir(parents=True)

    def text(self, number, what):
        return (self.rattle / receipts.BEGUN / f"{number}.{what}").read_text()

    def test_what_a_receipt_says(self):
        files = {STEP: b"one", "library/core/core.rti": b"two"}
        number = leave(self.rattle, "made", STEP, KEY, b"packed", files=files)
        self.assertEqual(
            self.text(number, "made"),
            f"bazel-out/k8-opt/bin\n{STEP}\n{KEY}\n{sha(b'packed')}\n{sha(b'one')}  {STEP}\n{sha(b'two')}  library/core/core.rti\n",
        )
        ([began, made], errors) = receipts.read(self.rattle)
        self.assertEqual((began.what, began.id, began.key, began.archive, began.outputs), ("began", number, KEY, "", {STEP: ""}))
        self.assertEqual((made.what, made.id, made.step, made.archive), ("made", number, STEP, sha(b"packed")))
        self.assertEqual(made.outputs, {path: sha(data) for path, data in files.items()})
        self.assertEqual(errors, [])
        self.assertEqual(
            receipts.files_of([began, made]), {f"bazel-out/k8-opt/bin/{path}": [sha(data)] for path, data in files.items()}
        )

    def test_what_is_no_receipt(self):
        """Each of these could hide that two files differ, or that a step didn't end."""
        number = leave(self.rattle, "made", STEP, KEY)
        folder, good = self.rattle / receipts.BEGUN, self.text(number, "made")
        lines = good.splitlines()
        cases = {
            "cut": good[:-1],
            "empty": "",
            "no outputs": "\n".join(lines[:4]) + "\n",
            "another step first": good.replace(f"  {STEP}", "  library/core/other.theorem"),
            "no configuration": good.replace("bazel-out/k8-opt/bin", "bazel-bin"),
            "a path in place of the configuration": good.replace("k8-opt/bin", "k8-opt/bin/library"),
            "one file twice": good + lines[-1] + "\n",
            "a path that leaves": good + f"{KEY}  ../x\n",
            "a whole path": good + f"{KEY}  /x\n",
            "no path": good + f"{KEY}\n",
            "no hash": good.replace(lines[4][:64], "-"),
            "a short hash": good.replace(lines[4][:64], "abc"),
            "a key and no archive": good.replace(lines[3] + "\n", "-\n", 1),
            "an archive and no key": good.replace(KEY, "-", 1),
        }
        for why, text in cases.items():
            with self.subTest(why):
                (folder / "another1.made").write_text(text)
                found, [error] = receipts.read(self.rattle)
                self.assertEqual(len(found), 2, "it hides no other")
                self.assertIn("unreadable receipt another1.made", error)
        (folder / "another1.made").unlink()
        for name in ("another1", "another1.ended", "short.made", "much_longer.made", f"{KEY}.12345678", ".made"):
            (folder / name).write_text(good)
            self.assertIn(f"unreadable receipt {name}", receipts.read(self.rattle)[1][0])
            (folder / name).unlink()
        (folder / "another1.taken").write_text(good)  # which says what its outputs were
        self.assertEqual(len(receipts.read(self.rattle)[1]), 1)
        (folder / "another1.taken").unlink()
        (folder / "another1.made").symlink_to(folder / f"{number}.made")
        self.assertEqual(len(receipts.read(self.rattle)[1]), 1)

    def test_a_step_that_was_stopped_before_it_had_written_one(self):
        (self.rattle / receipts.BEGUN / "new.12345678").write_text("half")
        self.assertEqual(receipts.read(self.rattle), ([], []))

    def test_each_execution_has_an_end_of_its_own(self):
        """Another one that came to its end, or that was taken, makes up for none."""
        first = leave(self.rattle, "began", STEP, KEY)
        leave(self.rattle, "made", STEP, KEY)
        leave(self.rattle, "taken", STEP, KEY)
        self.assertEqual([it.id for it in receipts.unended(receipts.read(self.rattle)[0])], [first])
        leave(self.rattle, "made", STEP, KEY, number=first)
        self.assertEqual(receipts.unended(receipts.read(self.rattle)[0]), [])

    def test_a_step_that_made_two_files(self):
        for data in (b"one", b"two", b"one"):
            leave(self.rattle, "made", STEP, data=data)
        found, _ = receipts.read(self.rattle)
        self.assertEqual(receipts.files_of(found), {f"bazel-out/k8-opt/bin/{STEP}": [sha(b"one"), sha(b"two")]})

    def test_a_record_in_any_of_bazels_folders_needs_a_receipt(self):
        for name in ("k8-opt/bin/library/core/core.theorem.record", "other/bin/external/up+/a.theorem.compiler-record"):
            folder = self.rattle / "bazel-out" / name
            folder.mkdir(parents=True)
            (folder / f"{KEY}.tar").touch()
            self.assertEqual(receipts.astray(self.rattle, []), [f"{folder / f'{KEY}.tar'} has no receipt"])
            (folder / f"{KEY}.tar").unlink()
            folder.rmdir()
        # A receipt of another configuration, step or kind is none of its own.
        folder = self.rattle / "bazel-out/k8-opt/bin" / f"{STEP}.record"
        folder.mkdir()
        (folder / f"{KEY}.tar").touch()
        for what, step, configuration in (("made", STEP, "k8"), ("made", "a/a.theorem", "k8-opt"), ("taken", STEP, "k8-opt")):
            leave(self.rattle, what, step, KEY, configuration=configuration)
        errors = receipts.astray(self.rattle, receipts.read(self.rattle)[0])
        self.assertIn(f"{folder / f'{KEY}.tar'} has no receipt", errors)
        self.assertEqual(len(errors), 4, "and the three others are gone")

    def test_only_a_job_that_had_receipts_on_all_the_time_needs_one_for_each_file(self):
        file = self.rattle / "bazel-out/k8-opt/bin" / STEP
        file.parent.mkdir(parents=True)
        file.write_bytes(b"proof")
        package = self.rattle / "library/core"
        package.mkdir(parents=True)
        (package / "BUILD.bazel").touch()
        self.assertEqual(receipts.astray(self.rattle, []), [f"bazel-out/k8-opt/bin/{STEP} has no receipt"])
        self.assertEqual(receipts.astray(self.rattle, [], without_key=False), [])
        os.replace(file, file.with_name("moved"))
        leave(self.rattle, "made", STEP)
        found, _ = receipts.read(self.rattle)
        self.assertEqual(receipts.astray(self.rattle, found), [f"bazel-out/k8-opt/bin/{STEP} was made and is gone"])
        self.assertEqual(receipts.astray(self.rattle, found, without_key=False), [])


if __name__ == "__main__":
    unittest.main()
