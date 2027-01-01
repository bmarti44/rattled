# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""A library shared between ordinary x86-64 jobs still needs an independent check of all steps taken."""

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from on_github import tests as upstream
from receipts_for_tests import forget, leave, sha

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import earlier  # noqa: E402
import kept_proofs  # noqa: E402
import shared_library as library  # noqa: E402

KEY = "4" * 64
RUN = {"id": 13, "head_branch": "main", "head_sha": "4" * 40, "head_repository_id": 9, "repository_id": 9}
GOOD = {**RUN, "path": ".github/workflows/tests.yml", "event": "workflow_dispatch", "run_attempt": 1, "conclusion": "success"}
JOB = {"name": "all tests", "conclusion": "success"}
NO_OTHER_NOTICES = [[] for _ in library.STOPS[1:]]


class SharedLibrary(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(work.name)
        self.rattle = Path("rattle")
        self.output = Path("outputs")
        for patch in (
            mock.patch.object(library, "RATTLE", self.rattle),
            mock.patch.dict(
                os.environ, GITHUB_OUTPUT=str(self.output), GITHUB_RUN_ATTEMPT="2", GITHUB_REPOSITORY="bmarti44/rattled"
            ),
            mock.patch.object(earlier, "tell"),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        for name in ("build/rattle", "bazel/checked.sh"):
            file = self.rattle / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b"first")
        (self.rattle / kept_proofs.BEGUN).mkdir()  # tests.py makes it before the build
        self.step = "library/core/core.theorem.record"
        self.folder = self.rattle / "bazel-out/k8-fastbuild/bin" / self.step
        self.folder.mkdir(parents=True)

    def leave(self, what, key=KEY, data=b"proof", step="", configuration="k8-fastbuild"):
        """What a step of the library leaves: its record and its receipt. What it takes is in build/checked."""
        step = step or self.step.removesuffix(".record")
        folder = self.rattle / "bazel-out" / configuration / "bin" / f"{step}.record"
        folder.mkdir(parents=True, exist_ok=True)
        if what != "began":
            (folder / f"{key}.{'taken' if what == 'taken' else 'tar'}").write_bytes(b"" if what == "taken" else data)
        return leave(self.rattle, what, step, key, data, configuration=configuration)

    def small(self, data=b"small", name="memo"):
        """A crate without a key, which every part makes itself."""
        step = f"compiler/base/{name}/{name}.theorem"
        file = self.rattle / "bazel-out/k8-fastbuild/bin" / step
        file.parent.mkdir(parents=True)
        file.write_bytes(data)
        leave(self.rattle, "made", step, data=data, configuration="k8-fastbuild")
        return str(file.relative_to(self.rattle))

    def clear(self):
        """As another part's machine finds it."""
        forget(self.rattle)
        for folder in (self.rattle / "bazel-out").iterdir():
            shutil.rmtree(folder)
        shutil.rmtree(self.rattle / "build/checked", ignore_errors=True)

    def test_only_a_successful_full_run_on_main_counts(self):
        def complete(origin=RUN, info=GOOD, jobs=(JOB,), ancestor=True):
            with (
                mock.patch.object(
                    earlier,
                    "get",
                    side_effect=[
                        json.dumps(info),
                        json.dumps({"jobs": [dict(job, id=i) for i, job in enumerate(jobs)], "total_count": len(jobs)}),
                    ],
                ),
                mock.patch.object(library, "in_main", return_value=ancestor),
            ):
                return library.complete(origin)

        self.assertTrue(complete())
        self.assertTrue(complete(info={**GOOD, "path": GOOD["path"] + "@refs/heads/main"}))
        self.assertFalse(complete(ancestor=False))
        self.assertTrue(complete(origin={**RUN, "head_branch": "work"}, info={**GOOD, "head_branch": "work"}))
        for change in ({"head_branch": "work"}, {"head_repository_id": 1}):
            self.assertFalse(complete(origin={**RUN, **change}))
        for change in (
            {"path": ".github/workflows/release.yml"},
            {"path": None},
            {"head_branch": "work"},
            {"head_sha": "e" * 40},
            {"event": "pull_request"},
            {"run_attempt": 2},
            {"conclusion": None},
            {"conclusion": "failure"},
        ):
            self.assertFalse(complete(info={**GOOD, **change}))
        for jobs in ([], [JOB, JOB], [{**JOB, "name": "trial"}], [{**JOB, "conclusion": "skipped"}]):
            self.assertFalse(complete(jobs=jobs))

    def test_a_later_page_can_rule_out_a_run_or_supply_a_stop_notice(self):
        jobs = [{"id": index, "name": "other"} for index in range(100)]
        jobs[0].update(JOB)
        later = dict(JOB, id=100, conclusion="failure")
        first = json.dumps({"total_count": 101, "jobs": jobs})
        second = json.dumps({"total_count": 101, "jobs": [later]})
        with mock.patch.object(earlier, "get", side_effect=[json.dumps(GOOD), first, second]) as get:
            self.assertFalse(library.complete(RUN))
            get.assert_called_with("runs/13/jobs?per_page=100&page=2")
        ignored = [{"id": index, "expired": True} for index in range(100)]
        stop = {"id": 100, "expired": False, "workflow_run": RUN, "created_at": "2026-12-30T00:00:00Z"}
        first = json.dumps({"total_count": 101, "artifacts": ignored})
        second = json.dumps({"total_count": 101, "artifacts": [stop]})
        with mock.patch.object(library, "STOPS", ["notice"]), mock.patch.object(earlier, "get", side_effect=[first, second]) as get:
            self.assertEqual(library.last_disagreement(), stop["created_at"])
            get.assert_called_with("artifacts?name=notice&per_page=100&page=2")
        for count, page in [(101, []), (102, [stop]), (101, [ignored[0]]), (101, {"id": stop}), (101.0, [stop])]:
            second = json.dumps({"total_count": count, "artifacts": page})
            with (
                self.subTest(count=repr(count), page=page),
                mock.patch.object(library, "STOPS", ["notice"]),
                mock.patch.object(earlier, "get", side_effect=[first, second]),
                self.assertRaises(ValueError),
            ):
                library.last_disagreement()

    def test_main_must_contain_the_exact_commit_even_for_a_branch_called_main(self):
        with mock.patch.object(
            library.subprocess, "check_output", return_value=json.dumps({"merge_base_commit": {"sha": RUN["head_sha"]}})
        ) as api:
            self.assertTrue(library.in_main(RUN["head_sha"]))
            api.assert_called_once_with(["gh", "api", f"repos/bmarti44/rattled/compare/{RUN['head_sha']}...main?per_page=1"])
            self.assertFalse(library.in_main("1" * 40))
            self.assertFalse(library.in_main("main"))
            self.assertEqual(api.call_count, 2)

    def test_a_disagreement_excludes_every_earlier_copy(self):
        item = {"id": 17, "digest": "sha256:" + KEY, "size_in_bytes": 8, "workflow_run": RUN, "created_at": "2026-12-01T04:00:00Z"}
        stopped = {"created_at": "2026-12-01T05:00:00Z"}
        new = {**item, "id": 18, "created_at": "2026-12-01T05:00:01Z"}
        with (
            mock.patch.object(
                earlier, "artifacts", side_effect=[[item], [stopped], *NO_OTHER_NOTICES, [item, new], [stopped], *NO_OTHER_NOTICES]
            ),
            mock.patch.object(library, "complete", return_value=True) as complete,
        ):
            library.find()
            complete.assert_not_called()
            self.assertFalse(self.output.exists())
            library.find()
            complete.assert_called_once_with(RUN)
            self.assertEqual(json.loads(self.output.read_text().removeprefix("library="))["id"], 18)

    def test_one_zip_member_only_and_no_partial_copy(self):
        for names in (["different"], ["checked.tar.zst", "other"], ["checked.tar.zst"]):
            archive = io.BytesIO()
            with zipfile.ZipFile(archive, "w") as files:
                for name in names:
                    files.writestr(name, b"damaged")
            data = archive.getvalue()
            wanted = {"id": 2, "digest": "sha256:" + hashlib.sha256(data).hexdigest(), "run": 13}
            with mock.patch.dict(os.environ, LIBRARY=json.dumps(wanted)), mock.patch.object(earlier, "get", return_value=data):
                library.get()
            self.assertFalse((self.rattle / "build/checked").exists())
            self.assertFalse(self.output.exists())

    @unittest.skipUnless(shutil.which("zstd"), "GitHub's machines have it")
    def test_main_packs_and_a_branch_takes_the_same_library(self):
        with mock.patch.dict(os.environ, GITHUB_RUN_ATTEMPT="1"):
            self.leave("made", data=b"one proof")
            library.collect("4")
            self.assertTrue(Path("library-4.json").exists())
            self.assertFalse(self.output.exists())
            library.pack()
        name = library.name()
        self.assertEqual(self.output.read_text().strip(), "name=" + name)
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.write(self.rattle / library.FOLDER / "checked.tar.zst", "checked.tar.zst")
        data = archive.getvalue()
        item = {
            "created_at": "2026-12-30T05:00:00Z",
            "id": 1,
            "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
            "size_in_bytes": len(data),
            "workflow_run": RUN,
        }
        self.output.write_text("")
        with (
            mock.patch.object(earlier, "artifacts", side_effect=[[item], [], *NO_OTHER_NOTICES]) as kept,
            mock.patch.object(library, "complete", return_value=True),
        ):
            library.find()
            self.assertEqual(kept.call_args_list, [mock.call(name), *(mock.call(stop, complete=True) for stop in library.STOPS)])
        picked = self.output.read_text().strip().removeprefix("library=")
        self.assertEqual(json.loads(picked), {"id": 1, "digest": item["digest"], "run": 13})
        self.output.write_text("")
        folder = self.rattle / "build/checked"
        with mock.patch.dict(os.environ, LIBRARY=picked):
            with mock.patch.object(earlier, "get", return_value=data + b"x"):
                library.get()
                self.assertFalse(folder.exists())
                self.assertEqual(self.output.read_text(), "")
            with mock.patch.object(earlier, "get", return_value=data):
                with mock.patch.object(Path, "rename", side_effect=OSError("full")):
                    library.get()
                self.assertFalse(folder.exists())
                self.assertEqual(self.output.read_text(), "")
                with tempfile.TemporaryDirectory(dir=folder.parent) as stage, mock.patch.dict(os.environ, PROOF_STAGE=stage):
                    library.get()
                    self.assertFalse(folder.exists())
                    self.assertEqual((Path(stage) / "checked" / f"{KEY}.tar").read_bytes(), b"one proof")
                    self.assertEqual(self.output.read_text().strip(), "checked=share")
                    self.output.write_text("")
                library.get()
        self.assertEqual(self.output.read_text().strip(), "checked=share")
        self.assertEqual((folder / f"{KEY}.tar").read_bytes(), b"one proof")
        self.assertEqual(len(list(folder.iterdir())), 1)

    def test_unavailable_or_oversize_library_is_a_clean_build(self):
        with mock.patch.object(earlier, "artifacts", side_effect=OSError("offline")):
            library.find()
        with mock.patch.object(
            earlier,
            "artifacts",
            side_effect=[[{"created_at": "2026-12-30T05:00:00Z", "size_in_bytes": 2**31}], [], *NO_OTHER_NOTICES],
        ):
            library.find()
        self.assertFalse(self.output.exists())
        self.assertFalse((self.rattle / "build/checked").exists())

    def test_every_step_taken_must_match_one_fresh_step_in_the_same_run(self):
        self.leave("made", data=b"fresh")
        for part in range(1, 5):
            Path(f"results-{part}-of-4.json").write_text("{}")
            library.collect(str(part))
        self.assertFalse(self.output.exists())  # A second attempt never publishes a library.
        library.compare(".")
        self.clear()
        self.leave("taken", data=b"fresh")
        self.small()
        with self.assertRaisesRegex(ValueError, "used a stored proof"):
            library.collect("4")
        Path("library-4-partial.json").unlink()
        library.collect("1")
        steps = {self.step: [KEY, sha(b"fresh")]}
        self.assertLessEqual(steps.items(), json.loads(Path("library-1.json").read_text()).items())
        self.assertLessEqual(steps.items(), json.loads(Path("library-4.json").read_text()).items())
        library.compare(".")
        self.clear()
        self.leave("taken", data=b"different")
        library.collect("1")
        with self.assertRaisesRegex(ValueError, "no fresh step matches"):
            library.compare(".")
        self.clear()
        self.leave("taken", "7" * 64, b"fresh")
        library.collect("1")
        with self.assertRaisesRegex(ValueError, "no fresh step matches"):
            library.compare(".")
        notice = Path(library.STOP + ".txt")
        self.assertIn(self.step, notice.read_text())
        notice.unlink()
        Path("library-2.json").unlink()
        with self.assertRaisesRegex(ValueError, "no fresh step matches"):
            library.compare(".")  # Even when another part failed.
        self.assertIn(self.step, notice.read_text())
        notice.unlink()
        Path("library-1.json").write_text(json.dumps({"files": {"bazel-out/k8-opt/bin/a/a.typing": [KEY]}, "open": []}))
        with self.assertRaisesRegex(ValueError, "missing library report"):
            library.compare(".")
        Path("results-2-of-4.json").unlink()
        with self.assertRaisesRegex(ValueError, "missing results"):
            library.compare(".")

        self.assertFalse(notice.exists())  # A missing report fails the run without claiming a disagreement.

    def test_what_a_part_made_although_it_could_take_it_is_compared_too(self):
        """Its copy was refused, or it made the step in another configuration. Each key and file counts."""
        self.leave("made", data=b"fresh")
        for part in range(1, 5):
            Path(f"results-{part}-of-4.json").write_text("{}")
            library.collect(str(part))
        self.clear()
        self.leave("taken", data=b"fresh")
        self.leave("made", data=b"other", configuration="k8-opt")
        library.collect("2")
        with self.assertRaisesRegex(ValueError, f"part 1 and part 2 had different files for {self.step} with the key {KEY}"):
            library.compare(".")
        self.assertIn(self.step, Path(library.STOP + ".txt").read_text())
        for wrong in (1, {self.step: [KEY]}, {self.step: {KEY: "x"}}, {self.step: {"x": [KEY]}}, {self.step: {KEY: []}}):
            Path("library-2.json").write_text(json.dumps(json.loads(Path("library-3.json").read_text()) | {"copies": wrong}))
            with self.assertRaisesRegex(ValueError, "unreadable list copies in library-2.json"):
                library.compare(".")

    def test_the_files_of_steps_without_a_key_are_compared_too(self):
        """Most parts of a run that takes the library make the compiler's crates, each without a key."""
        for part, data in ((1, b"small"), (2, b"small"), (3, b"other"), (4, b"small")):
            self.clear()
            self.leave("made", data=b"fresh")
            path = self.small(data)
            library.collect(str(part))
            Path(f"results-{part}-of-4.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, f"parts 1 and 3 made different files for {path}"):
            library.compare(".")
        self.assertIn(path, Path(library.STOP + ".txt").read_text())
        whole = json.loads(Path("library-2.json").read_text())
        Path("library-3.json").write_text(json.dumps(whole | {"files": {}}))
        with self.assertRaisesRegex(ValueError, "part 3 has no whole list of the files that it made"):
            library.compare(".")
        Path("library-3.json").write_text(json.dumps(whole | {"files": {f"{path}.other": [KEY]}, "open": [path]}))
        with self.assertRaisesRegex(ValueError, f"part 3 began {path} and didn't end it, but part 1 made it"):
            library.compare(".")

    def test_a_compiler_theorem_that_one_part_proved_and_another_did_not_end(self):
        """Two parts that prove a whole compiler each make these. One has a key for it, and the other may have none."""
        step = "compiler/resolve/resolve.theorem"
        for key in ("", KEY):
            for part, what in ((1, "began"), (2, "made")):
                self.clear()
                self.small()
                if what == "began" or key:
                    self.leave(what, key or KEY, step=step)
                else:
                    self.small(name="resolve")
                    leave(self.rattle, "made", step, configuration="k8-fastbuild")
                    (self.rattle / "bazel-out/k8-fastbuild/bin" / step).parent.mkdir(parents=True)
                    (self.rattle / "bazel-out/k8-fastbuild/bin" / step).touch()
                with self.assertRaisesRegex(ValueError, "didn't end") if what == "began" else contextlib.nullcontext():
                    library.collect(str(part), "failure" if what == "began" else "success")
            path = f"bazel-out/k8-fastbuild/bin/{step}"
            with self.assertRaisesRegex(ValueError, f"part 1 began {path} and didn't end it, but part 2 made it"):
                library.compare(".")
            self.assertIn(path, Path(library.STOP + ".txt").read_text())
            Path(library.STOP + ".txt").unlink()

    def collected(self, part, *, made=None, taken=None, began=None, stored=None):
        """The report of a part that made this step, took it, or began it and didn't end it, with this key. Without any of
        these something before the step failed."""
        self.clear()
        for what, key in (("made", made), ("taken", taken), ("began", began)):
            if key:
                self.leave(what, key)
        if stored:
            (self.rattle / "build/checked").mkdir()
            (self.rattle / "build/checked" / f"{stored}.tar").write_bytes(b"proof")
        if made or taken:
            library.collect(part)
        else:
            why = f"part {part}: library/core/core.theorem began with the key {began}" if began else "did not"
            with self.assertRaisesRegex(ValueError, why):
                library.collect(part, "failure")
        Path(f"results-{part}-of-4.json").write_text("{}")

    def test_a_step_that_one_part_proved_and_another_began_and_did_not_end(self):
        """It was refused, died or was stopped. Part 4 makes all steps, and the others take them or make what they lack."""
        other = "7" * 64
        for case, first, last, notice in (
            ("part 4 refuses what part 1 took", {"taken": KEY}, {"began": KEY}, True),
            ("part 4 refuses what part 1 proved", {"made": KEY}, {"began": KEY}, True),
            ("part 1 refuses what part 4 proved", {"began": KEY}, {"made": KEY}, True),
            ("part 1 refuses its copy, and then the step", {"began": KEY, "stored": KEY}, None, True),
            ("both refuse it", {"began": KEY}, {"began": KEY}, False),
            ("part 4 refuses another version", {"taken": KEY}, {"began": other}, False),
            ("it never began in part 1", {}, {"made": KEY}, False),
        ):
            with self.subTest(case):
                for file in [*Path().glob("library-*"), *Path().glob("results-*")]:
                    file.unlink()
                for part, what in (("1", first), ("4", last)):
                    if what is not None:
                        self.collected(part, **what)
                with self.assertRaisesRegex(ValueError, "didn't end it, but .* has a proof with its key" if notice else "."):
                    library.compare(".")
                self.assertEqual(Path(f"{library.STOP}.txt").exists(), notice)
                if notice:
                    said = Path(f"{library.STOP}.txt").read_text()
                    self.assertRegex(said, f"began library/core/core.theorem.record and didn't end it, but .* its key {KEY}\n")

    def test_each_step_that_did_not_end_is_looked_at(self):
        """One that nobody proved comes first, and with it another key. Otherwise a proof that the commit breaks could hide it."""
        other = "1" * 64  # so that it comes first
        marks = [("library/a/a.theorem", other), *((self.step[:-7], key) for key in (other, KEY, "f" * 64))]
        for step, key in marks:
            self.leave("began", key, step=step)
        with self.assertRaisesRegex(ValueError, "part 1: library/a/a.theorem began with the key 1"):
            library.collect("1", "failure")
        Path("library-4.json").write_text(json.dumps({self.step: [KEY, KEY]}))
        with self.assertRaisesRegex(ValueError, f"part 1 began {self.step} and didn't end it, but part 4 has a proof"):
            library.compare(".")
        self.assertTrue(Path(f"{library.STOP}.txt").exists())

    def test_a_record_without_a_receipt_is_a_fault(self):
        for part in ("1", "4"):
            self.clear()
            self.leave("made")
            forget(self.rattle)
            with self.assertRaisesRegex(ValueError, f"core.theorem.record/{KEY}.tar has no receipt"):
                library.collect(part)
            (self.folder / f"{KEY}.tar").unlink()
            with self.assertRaisesRegex(ValueError, "expected one file in .*library/core/core.theorem.record, not 0"):
                library.collect(part)

    def test_a_list_that_nobody_can_read_hides_no_other(self):
        self.collected("1", began=KEY, stored=KEY)
        for unreadable in ("text", {self.step: 1}, {self.step: [{}]}, ["x"]):
            Path("library-2-partial.json").write_text(json.dumps({library.UNENDED: unreadable}))
            with self.assertRaisesRegex(ValueError, "didn't end it, but part 1 has a proof with its key"):
                library.compare(".")
        Path("library-1-partial.json").unlink()
        Path("library-4.json").write_text(json.dumps({self.step: [KEY, KEY]}))
        Path("library-2-partial.json").rename("library-2.json")
        with self.assertRaisesRegex(ValueError, "unreadable list unended in library-2.json"):
            library.compare(".")

    def test_every_part_needs_the_receipts(self):
        """Also one that takes nothing. What it makes without a key is compared as well."""
        self.leave("made")
        shutil.rmtree(self.rattle / kept_proofs.BEGUN)
        for part in ("4", "1"):
            with self.assertRaisesRegex(ValueError, "nothing says which steps began"):
                library.collect(part)
        shutil.rmtree(self.folder)
        with self.assertRaisesRegex(ValueError, "nothing says which steps began"):
            library.collect("1")

    def test_a_failed_part_still_reports_the_steps_it_took(self):
        self.leave("taken", data=b"from main")
        self.folder.with_name("a.record").mkdir()  # Another step failed before leaving an entry.
        with self.assertRaises(ValueError):
            library.collect("1")
        self.assertEqual(json.loads(Path("library-1-partial.json").read_text())[self.step], [KEY, sha(b"from main")])

    def test_incomplete_fresh_build_can_show_a_disagreement_but_cannot_supply_a_library(self):
        self.leave("made", data=b"fresh")
        with self.assertRaisesRegex(ValueError, "did not finish"):
            library.collect("4", "failure")
        with self.assertRaises(FileNotFoundError):
            library.pack()
        self.assertFalse(self.output.exists())
        reader = Path("library-1.json")
        reader.write_text(json.dumps({"absent": [KEY, KEY]}))
        with self.assertRaisesRegex(ValueError, "partial library report for part 4"):
            library.compare(".")
        notice = Path(library.STOP + ".txt")
        self.assertFalse(notice.exists())
        reader.write_text(json.dumps({self.step: [KEY, KEY]}))
        with self.assertRaisesRegex(ValueError, "no fresh step matches"):
            library.compare(".")
        self.assertIn(self.step, notice.read_text())

    def test_a_duplicate_cannot_hide_the_complete_fresh_report(self):
        standard = {"example": [KEY, KEY]}
        Path("library-4-partial.json").write_text(json.dumps(standard))
        Path("library-4.json").write_text(json.dumps(standard))
        Path("library-1.json").write_text(json.dumps(standard))
        with self.assertRaisesRegex(ValueError, "more than one library report"):
            library.compare(".")
        self.assertFalse(Path(library.STOP + ".txt").exists())
        Path("library-1.json").write_text(json.dumps({"example": [KEY, "b" * 64]}))
        Path("library-4-partial.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "part 1 took example"):
            library.compare(".")
        self.assertTrue(Path(library.STOP + ".txt").exists())

    def test_a_complete_report_still_establishes_a_missing_step_despite_a_partial_duplicate(self):
        Path("library-4.json").write_text(json.dumps({"core": [KEY, KEY]}))
        Path("library-4-partial.json").write_text("{}")
        Path("library-1.json").write_text(json.dumps({"std": [KEY, KEY]}))
        with self.assertRaisesRegex(ValueError, "part 1 took std"):
            library.compare(".")
        self.assertIn("part 1 took std", Path(library.STOP + ".txt").read_text())

    def test_both_a_missing_fresh_report_and_a_bad_reader_are_reported(self):
        Path("library-2.json").write_text("null")
        with self.assertRaisesRegex(ValueError, "no fresh library.*expected steps by name in library-2"):
            library.compare(".")

    def test_describe_the_complete_report_first_if_neither_can_be_read(self):
        Path("library-4.json").write_text("null")
        Path("library-4-partial.json").write_text("{")
        with self.assertRaisesRegex(ValueError, "couldn't read library-4[.]json"):
            library.compare(".")

    def test_describe_an_unreadable_fresh_report(self):
        for name in ("library-4.json", "library-4-partial.json"):
            for contents in ("{", "null"):
                with self.subTest(name=name, contents=contents):
                    Path(name).write_text(contents)
                    with self.assertRaisesRegex(ValueError, f"couldn't read {name}"):
                        library.compare(".")
                    Path(name).unlink()

    def test_a_readable_partial_report_keeps_the_name_of_the_failed_complete_one(self):
        Path("library-4.json").write_text("{")
        Path("library-4-partial.json").write_text(json.dumps({"core": [KEY, KEY]}))
        with self.assertRaisesRegex(ValueError, "couldn't read library-4[.]json"):
            library.compare(".")

    def test_a_malformed_fresh_report_cannot_establish_a_missing_step(self):
        Path("library-4.json").write_text(json.dumps({"broken": None}))
        Path("library-2.json").write_text(json.dumps({"std": [KEY, KEY]}))
        with self.assertRaisesRegex(ValueError, "invalid hashes"):
            library.compare(".")
        self.assertFalse(Path(library.STOP + ".txt").exists())
        Path("library-4.json").write_text(json.dumps({"core": [KEY, KEY]}))
        with self.assertRaisesRegex(ValueError, "part 2 took std"):
            library.compare(".")
        self.assertTrue(Path(library.STOP + ".txt").exists())

    def test_an_unreadable_report_cannot_hide_a_disagreement(self):
        Path("library-1.json").write_text("{")
        Path("library-2.json").write_text(json.dumps({"core": [KEY, "e" * 64]}))
        Path("library-4.json").write_text(json.dumps({"core": [KEY, KEY]}))
        notice = Path(library.STOP + ".txt")
        with self.assertRaisesRegex(ValueError, "part 2 took core"):
            library.compare(".")
        self.assertIn("part 2 took core", notice.read_text())
        notice.unlink()
        Path("library-2.json").write_text(Path("library-4.json").read_text())
        with self.assertRaises(json.JSONDecodeError):
            library.compare(".")
        self.assertFalse(notice.exists())

    def test_bad_hash_pairs_do_not_count_as_evidence(self):
        good = [KEY, KEY]
        for part in (1, 4):
            for pair in (None, [KEY], [KEY, 4], ["invalid", KEY]):
                with self.subTest(part=part, pair=pair):
                    for which in (1, 4):
                        Path(f"library-{which}.json").write_text(json.dumps({"core": pair if which == part else good}))
                    with self.assertRaisesRegex(ValueError, f"invalid hashes for core in library-{part}"):
                        library.compare(".")
                    self.assertFalse(Path(library.STOP + ".txt").exists())
        Path("library-1.json").write_text(json.dumps({"core": None, "std": good}))
        Path("library-4.json").write_text(json.dumps({"core": good, "std": [KEY, "b" * 64]}))
        with self.assertRaisesRegex(ValueError, "part 1 took std"):
            library.compare(".")
        self.assertTrue(Path(library.STOP + ".txt").exists())

    def test_malformed_older_metadata_cannot_hide_a_usable_new_copy(self):
        item = {"id": 17, "digest": "sha256:" + KEY, "size_in_bytes": 8, "workflow_run": RUN, "created_at": "2026-12-01T04:00:00Z"}
        copies = [item] * 8 + [{**item, "workflow_run": {"id": 9}}]
        with (
            mock.patch.object(earlier, "artifacts", side_effect=[copies, [], *NO_OTHER_NOTICES]),
            mock.patch.object(library, "complete", return_value=True),
        ):
            library.find()
        self.assertEqual(json.loads(self.output.read_text().removeprefix("library="))["id"], 17)

    def test_a_forced_timeout_discards_the_download_and_its_step_output(self):
        helper = ROOT / "tools/ci/proof-lookup"
        watch = Path("timeout")
        watch.write_text(
            """#!/bin/bash
set -eu
test "$1 $2 $3" = "--signal=INT --kill-after=30s 5m"
echo partial > "$PROOF_STAGE/download.zip"
mkdir "$PROOF_STAGE/checked"
echo ready > "$PROOF_STAGE/checked/record"
echo checked=share >> "$GITHUB_OUTPUT"
exit "$4"
"""
        )
        watch.chmod(0o755)
        env = {**os.environ, "PATH": str(Path.cwd()) + os.pathsep + os.environ["PATH"]}
        copies = self.rattle / "build/checked"
        for status, expected in ((124, 124), (137, 124), (1, 1), (0, 0)):
            with self.subTest(status=status):
                process = subprocess.run(["bash", helper, "5m", str(status)], env=env, capture_output=True, text=True)
                self.assertEqual(process.returncode, expected, process.stderr)
                self.assertEqual(list((self.rattle / "build").glob("lookup.*")), [])
                if status:
                    self.assertFalse(self.output.exists())
                    self.assertFalse(copies.exists())
                else:
                    self.assertEqual(self.output.read_text(), "checked=share\n")
                    self.assertEqual((copies / "record").read_text(), "ready\n")
        self.output.unlink()
        (copies / "record").write_text("original")
        process = subprocess.run(["bash", helper, "5m", "0"], env=env, capture_output=True, text=True)
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("Expected a clean proof job", process.stderr)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(copies.iterdir()), [copies / "record"])
        self.assertEqual((copies / "record").read_text(), "original")

        # A second lookup can publish just compiler theorems without disturbing the first one.
        watch.write_text(
            watch.read_text()
            .replace("PROOF_STAGE/checked", "PROOF_STAGE/compiler-theorems")
            .replace("checked=share", "checked=compiler")
        )
        other = self.rattle / "build/compiler-theorems"
        for status, expected in ((137, 124), (0, 0)):
            process = subprocess.run(["bash", helper, "5m", str(status)], env=env, capture_output=True, text=True)
            self.assertEqual(process.returncode, expected, process.stderr)
            self.assertEqual((copies / "record").read_text(), "original")
            self.assertEqual(other.exists(), status == 0)
            self.assertEqual(self.output.exists(), status == 0)
        self.assertEqual((other / "record").read_text(), "ready\n")
        self.assertEqual(self.output.read_text(), "checked=compiler\n")

    def test_check_other_copies_when_a_lookup_fails(self):
        main = {"id": 99, "digest": "sha256:" + KEY, "size_in_bytes": 8, "workflow_run": RUN, "created_at": "2026-12-01T04:00:00Z"}
        work = {**main, "id": 1, "workflow_run": {**RUN, "head_branch": "work"}}
        with (
            mock.patch.object(earlier, "artifacts", side_effect=[[work] * 12 + [main, {**main, "id": 100}], [], *NO_OTHER_NOTICES]),
            mock.patch.object(library, "complete", side_effect=[OSError("unavailable")] + [False] * 7 + [True]) as complete,
        ):
            library.find()
        self.assertEqual(complete.call_count, 9)
        self.assertEqual(json.loads(self.output.read_text().removeprefix("library="))["id"], 99)

    def test_a_failure_to_stage_a_copy_leaves_the_build_alone(self):
        with (
            mock.patch.dict(os.environ, LIBRARY='{"id":2}'),
            mock.patch.object(library.tempfile, "TemporaryDirectory", side_effect=OSError("full")),
        ):
            library.get()
        self.assertFalse(self.output.exists())
        self.assertFalse((self.rattle / "build/checked").exists())

    def test_incomplete_artifact_metadata_leaves_the_build_alone(self):
        for data in ({"created_at": "2026-12-01T04:00:00Z"}, {"created_at": None}):
            with self.subTest(data=data), mock.patch.object(earlier, "artifacts", side_effect=[[data], [], *NO_OTHER_NOTICES]):
                library.find()
            self.assertFalse(self.output.exists())

    def test_look_past_an_unusable_artifact(self):
        item = {"id": 17, "digest": "sha256:" + KEY, "size_in_bytes": 8, "workflow_run": RUN, "created_at": "2026-12-01T04:00:00Z"}
        copies = [
            {**item, "digest": None},
            *({**item, key: value} for key in ("size_in_bytes", "id") for value in (None, 0, -1, True, 1.5, "1")),
            item,
        ]
        with (
            mock.patch.object(earlier, "artifacts", side_effect=[copies, [], *NO_OTHER_NOTICES]),
            mock.patch.object(library, "complete", return_value=True),
        ):
            library.find()
        self.assertEqual(json.loads(self.output.read_text().removeprefix("library="))["id"], 17)

    def test_collect_requires_regular_proofs(self):
        self.leave("made")
        proof = self.folder / f"{KEY}.tar"
        proof.rename(self.rattle / "another")
        proof.symlink_to((self.rattle / "another").resolve())
        with self.assertRaisesRegex(ValueError, "unknown record"):
            library.collect("4")
        proof.unlink()
        with self.assertRaisesRegex(ValueError, f"the record {KEY}.tar of .* is gone"):
            library.collect("4")
        self.assertEqual([file.name for file in Path().glob("library-*.json")], ["library-4-partial.json"])

    def test_only_what_the_steps_made_is_packed(self):
        """Another file under the same name would be another run's answer."""
        self.leave("made")
        library.collect("4")
        (self.folder / f"{KEY}.tar").write_bytes(b"another")
        with self.assertRaisesRegex(ValueError, "isn't what its step made"):
            library.pack()
        self.assertFalse(self.output.exists())

    def test_no_fresh_library_cannot_certify_a_result(self):
        with self.assertRaisesRegex(ValueError, "no fresh library"):
            library.compare(".")
        with self.assertRaises(ValueError):
            library.collect("4")  # empty record
        self.folder.rmdir()
        with self.assertRaisesRegex(ValueError, "did not record"):
            library.collect("4")

    def test_a_second_configuration_cannot_hide_a_step(self):
        self.leave("made", data=b"fresh")
        self.leave("made", data=b"fresh", configuration="other")
        with self.assertRaisesRegex(ValueError, "more than one configuration"):
            library.collect("4")
        with self.assertRaisesRegex(ValueError, "no whole|partial library report"):
            library.compare(".")
        self.assertFalse(Path(f"{library.STOP}.txt").exists(), "the files are equal")
        self.clear()
        self.leave("made", data=b"fresh")
        self.leave("made", data=b"different", configuration="other")
        with self.assertRaisesRegex(ValueError, "more than one configuration"):
            library.collect("4")
        self.assertEqual([file.name for file in Path().glob("library-*.json")], ["library-4-partial.json"])
        with self.assertRaisesRegex(ValueError, f"part 4 had different files for {self.step}"):
            library.compare(".")
        self.assertTrue(Path(f"{library.STOP}.txt").exists())

    def test_a_missing_last_part_is_detected(self):
        made = {"files": {"bazel-out/k8-opt/bin/a/a.typing": [KEY]}, "open": []}
        for i in range(1, 5):
            Path(f"library-{i}.json").write_text(json.dumps({"core": [KEY, KEY]} | made))
            Path(f"results-{i}-of-5.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "missing results for part 5"):
            library.compare(".")
        Path("results-5-of-5.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "missing library report for part 5"):
            library.compare(".")

    def test_the_maker_and_the_other_parts_with_variants_skip_the_download(self):
        needed = {name: {name} for name in upstream.COMPILERS}
        every = {*upstream.COMPILERS, *upstream.LONG, *upstream.NEED_MODULES}
        labels = dict(enumerate(upstream.groups(every, needed, 17, sharing=False), 1))
        self.assertEqual(labels[library.MAKER], [upstream.VARIANTS])
        self.assertEqual(library.MAKER, 4)
        self.assertCountEqual(labels[7], [upstream.OTHER_MODULE, upstream.NAMES, upstream.VARIANTS])
        self.assertEqual([n for n, group in labels.items() if upstream.VARIANTS in group], [4, 7, 9, 10])
        workflow = (ROOT / ".github/workflows/tests.yml").read_text()
        self.assertIn(f"!contains(fromJSON('{list(upstream.VARIANTS_PARTS)}'), matrix.part)".replace(", ", ",", 3), workflow)

    def test_explicit_module_consumers_skip_both_downloads(self):
        kept = library.kept_proofs
        for label in sorted(upstream.NEED_MODULES):
            with (
                self.subTest(label=label),
                tempfile.TemporaryDirectory() as work,
                mock.patch.dict(os.environ, CHECKED_BY="", TARGETS=f"--define=checked=keep //compiler/... @{label}"),
                mock.patch.object(kept, "name", return_value="checked-trial"),
                mock.patch.object(kept, "fetch") as fetch,
            ):
                kept.get(Path(work))
                fetch.assert_not_called()
                self.assertEqual(json.loads(Path(work, kept.MAKERS).read_text()), {})

    def test_main_can_use_the_library_when_it_leaves_out_shell_tests(self):
        kept = library.kept_proofs
        with (
            mock.patch.dict(os.environ, CHECKED_BY="main", TARGETS=f"//compiler/resolve:resolve {upstream.NAMES}"),
            mock.patch.object(kept, "fetch", return_value={}) as fetch,
        ):
            kept.get(self.rattle)
            key = kept.name(self.rattle)
            self.assertEqual([call.args[1] for call in fetch.call_args_list], [key, key + "-compiler"])

    def test_module_consumers_cannot_use_an_archive_without_modules(self):
        (self.rattle / "build/checked").mkdir()
        settings = dict(RATTLE=self.rattle, features=set, compilers_below=lambda _: [])
        for name in ("//tests/verdict:names_test", "//tests/programs:variants_test", "//other:other_test"):
            rules = {name: {"name": name, "ruleClass": "sh_test", "attribute": []}}
            for requested in ("", "record", "share", "keep", "take", "targets"):
                with (
                    self.subTest(name=name, requested=requested),
                    mock.patch.multiple(upstream, **settings, all_targets=mock.Mock(return_value=rules)),
                    mock.patch.object(upstream.subprocess, "run", return_value=mock.Mock(returncode=0)) as run,
                    mock.patch.object(upstream.proof_costs, "Watch", side_effect=RuntimeError("unused")),
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    options = [f"--define=checked={requested}"] if requested else []
                    upstream.main(1, 1, *options, name)
                    choices = [arg.split("=")[-1] for arg in run.call_args.args[0] if arg.startswith("--define=checked=")]
                    if name == "//other:other_test":
                        self.assertEqual(choices[-1], requested or "keep")
                    elif requested == "record":
                        self.assertEqual(choices, ["record"])
                    else:
                        self.assertFalse({"share", "keep", "take", "targets"}.intersection(choices))

    def test_compiler_theorems_only_in_a_numbered_part_without_module_consumers(self):
        normal = "//compiler/cli/rattle:rattle"
        rules = {
            name: {"name": name, "ruleClass": "sh_test", "attribute": []}
            for name in {*upstream.COMPILERS, *upstream.LONG, *upstream.NEED_MODULES}
        }
        for requested in ("compiler", "compiler+share"):
            flag = "--define=checked=" + requested
            for args in [(1, 1, flag), ("first", 17, flag), (1, 1, flag, normal), ("rest", 1, flag, normal)]:
                self.assertIn("numbered part", upstream.main(*args))
            for label in (*upstream.NEED_MODULES, normal):
                with (
                    self.subTest(label=label, flag=flag),
                    mock.patch.multiple(
                        upstream,
                        RATTLE=self.rattle,
                        features=set,
                        all_targets=lambda _: rules,
                        users=lambda _: {},
                        group_of=mock.Mock(return_value=[label]),
                    ),
                    mock.patch.object(upstream.subprocess, "run", return_value=mock.Mock(returncode=0)) as run,
                    mock.patch.object(upstream.proof_costs, "Watch", side_effect=RuntimeError("unused")),
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    upstream.main(2, 17, flag)
                    self.assertEqual(
                        [word for word in run.call_args.args[0] if word.startswith("--define=checked=")],
                        [flag] if label == normal else ["--define=checked=note"],  # other parts make the same files
                    )

    def test_restarting_a_job_replaces_its_own_outputs(self):
        workflow = (ROOT / ".github/workflows/tests.yml").read_text()
        for name in ("compiler", "part-1", "part-${{ matrix.part }}"):
            self.assertEqual(workflow.count(f"name: {name}\n          overwrite: true\n          path: |"), 1)

    def test_the_workflow_requires_the_comparison(self):
        workflow = (ROOT / ".github/workflows/tests.yml").read_text()
        trial, _, others = workflow.partition("\n  compiler:\n")
        self.assertNotIn("shared_library.py", trial)
        parts = others.partition("\n  test:\n")[2].partition("\n  antt:\n")[0]
        self.assertEqual(workflow.count("shared_library.py"), 6)
        self.assertIn(
            "!inputs.machine && github.run_attempt == 1 && github.ref_type == 'branch' && github.ref_name != 'main'", others
        )
        self.assertIn("library: ${{ steps.shared.outputs.library }}", others)
        self.assertIn(
            "needs.compiler.outputs.library && github.run_attempt == 1 && !contains(fromJSON('[4,7,9,10]'), matrix.part)", parts
        )
        self.assertIn("matrix.part == 4 && github.ref_type == 'branch'", parts)
        self.assertIn("&& 'record' || steps.shared.outputs.checked", parts)
        branch = "!inputs.machine && github.run_attempt == 1 && github.ref_type == 'branch' && github.ref_name != 'main'"
        for job, when, command in (
            (others.split("\n  test:\n", 1)[0], branch, "3m python3 tools/ci/shared_library.py find"),
            (parts, "&& github.run_attempt == 1 &&", "5m python3 tools/ci/shared_library.py get"),
        ):
            lookup = job.split("id: shared", 1)[1].split("      - name:", 1)[0]
            self.assertIn(when, lookup)
            self.assertNotIn("continue-on-error:", lookup)
            self.assertIn("tools/ci/proof-lookup " + command + ' || test "$?" = 124', lookup)
        collecting = parts.partition("      - name: Record which library steps")[2].partition("      - name: Pack a copy")[0]
        self.assertIn("steps.compiler.outcome == 'success'\n              && !env.SHARING }}", collecting)
        self.assertIn("TESTED: ${{ steps.tested.outcome }}", collecting)
        self.assertIn('collect "$PART" "$TESTED"', collecting)
        self.assertIn(
            "matrix.part == 4 && github.ref_type == 'branch' && github.run_attempt == 1 && steps.tested.outcome == 'success'", parts
        )
        self.assertIn("steps.packed.outcome == 'success' && steps.packed.outputs.name", parts)
        copying = parts.partition("      - name: Pack a copy")[2].partition("      - name: Keep the results")[0]
        self.assertEqual(copying.count("continue-on-error: true"), 2)
        self.assertNotIn("continue-on-error", parts.partition("      - name: Pack a copy")[0])
        self.assertLess(parts.index("shared_library.py collect"), parts.index("shared_library.py pack"))
        for name in ("library-${{ matrix.part }}.json", "library-${{ matrix.part }}-partial.json"):
            self.assertIn(f"            {name}\n", parts)
        final = others.partition("    name: all tests")[2]
        # A run whose jobs hand each other steps has the second comparison in place of the first. Each branch run has one.
        ready = "${{ !cancelled() && steps.checkout.outcome == 'success' && "
        compare = (
            f"if: >-\n          {ready}!inputs.machine && github.ref_type == 'branch'\n"
            "              && !needs.compiler.outputs.sharing }}\n"
            "        run: python3 tools/ci/shared_library.py compare found"
        )
        instead = f"if: {ready}needs.compiler.outputs.sharing }}}}\n        run: python3 tools/ci/shares.py compare found"
        self.assertLess(final.index(compare), final.index(instead))
        self.assertLess(final.index(instead), final.index("tools/ci/tests.py rest found"))
        gate = final.index("Fail unless each job that this one needs has passed")
        self.assertLess(gate, final.index(compare))
        when = "success() || (!inputs.machine && github.ref_type == 'branch' && needs.test.result != 'skipped')"
        self.assertEqual(final[gate : final.index(compare)].count(when), 1)
        self.assertIn("Get the commit\n        id: checkout", final)
        self.assertIn("Get the results\n        if: ${{ !cancelled() && steps.checkout.outcome == 'success' }}", final)
        self.assertLess(final.index(compare), final.index("tools/ci/tests.py rest found"))
        self.assertIn("path: " + library.STOP + ".txt", final)
        outcomes = " || ".join(f"steps.{step}.outcome == 'failure'" for step in ("comparison", "shares", "loads"))
        self.assertIn(f"if: ${{{{ failure() && ({outcomes}) }}}}", final)
        self.assertIn("name: " + library.STOP, final)
        self.assertNotIn("continue-on-error", final)


class Attempts(unittest.TestCase):
    """If only the failed jobs are started again, a disagreement of an earlier attempt still turns the run red."""

    def setUp(self):
        workflow = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        jobs = workflow.partition("\njobs:\n")[2]
        self.jobs = dict(re.findall(r"(?ms)^  ([a-z0-9-]+):\n(.*?)(?=^  (?:# .*\n  )*[a-z0-9-]+:\n|\Z)", jobs))
        [step] = [it for it in self.jobs["all-tests"].split("\n      - ") if "        id: settled\n" in it]
        self.condition = re.search(r"        if: \$\{\{ (.*?) \}\}\n", step)[1]
        self.assertIn('        run: python3 tools/ci/shared_library.py settled "$SINCE"\n', step)
        self.assertIn("          GH_TOKEN: ${{ github.token }}\n          SINCE: ${{ needs.compiler.outputs.attempt }}\n", step)
        self.assertRegex(self.jobs["all-tests"].partition("    steps:\n")[0], r"\n      actions: read( #.*)?\n")
        names = ("compiler", "part-1", "part-1", "steps-3", "library-" + KEY)
        self.kept = [{"name": name, "created_at": self.time(1, 10)} for name in names]
        self.said = io.StringIO()

    @staticmethod
    def time(attempt, minute=0):
        return f"2026-12-31T{attempt + 7:02}:{minute:02}:00Z"

    def listed(self, path):
        """As GitHub does it: all attempts' artifacts, two of one name as well, and expired ones too."""
        if attempt := re.fullmatch("runs/13/attempts/([1-9])", path):
            # The run itself has `created_at` too, which is the first attempt's in all of them.
            return json.dumps({"created_at": self.time(1), "run_started_at": self.time(int(attempt[1]))})
        self.assertEqual(path, "runs/13/artifacts?per_page=100")
        found = [{"id": number, "expired": True} | item for number, item in enumerate(self.kept)]
        return json.dumps({"total_count": len(found), "artifacts": found})

    def settled(self, since="1", get=None):
        with (
            mock.patch.object(earlier, "get", side_effect=get or self.listed),
            mock.patch.dict(os.environ, {"GITHUB_RUN_ID": "13", "GITHUB_STEP_SUMMARY": ""}),
            contextlib.redirect_stdout(self.said),
        ):
            library.settled(since)

    def runs(self, attempt):
        """GitHub's own rules for this condition."""
        known = {"steps.checkout.outcome": "success", "github.run_attempt": attempt}
        text = self.condition.replace("!cancelled()", "True").replace("&&", "and").replace("||", "or")
        return eval(re.sub(r"[a-z]+(?:\.[a-z_]+)+", lambda word: repr(known[word[0]]), text), {})

    def last(self, *attempts):
        """What this step does in the last attempt. A job that isn't started again keeps its output from when it ran."""
        compiler = 0
        for number, attempt in enumerate(attempts, 1):
            if attempt.startswith("all"):
                compiler = number
            if attempt.endswith("differ"):
                self.kept.append({"name": "disagreement-x86_64-compiler-2", "created_at": self.time(number, 30)})
        if not self.runs(len(attempts)):
            return "skipped"
        try:
            self.settled(str(compiler))
        except ValueError as why:
            self.assertIn("left disagreement-x86_64-compiler-2. Run all jobs again", str(why))
            return "red"
        return "green"

    def test_what_each_way_to_start_again_gives(self):
        for attempts, expected in (
            (["all"], "skipped"),
            (["all, one was flaky", "failed"], "green"),
            (["all, one was flaky", "failed, flaky too", "failed"], "green"),
            (["all, two differ", "failed"], "red"),
            (["all, two differ", "failed", "failed"], "red"),
            (["all", "failed, two differ", "failed"], "red"),
            # Every job began anew, so nothing is left of what an attempt before it took.
            (["all, two differ", "all"], "green"),
            (["all, two differ", "failed", "all"], "green"),
            (["all, two differ", "all, one was flaky", "failed"], "green"),
            # A notice of its own counts all the same. Later attempts once looked no further than at the first job's.
            (["all", "all, two differ", "failed"], "red"),
            (["all, two differ", "all, two differ", "failed"], "red"),
            (["all", "all, two differ", "failed", "failed"], "red"),
            (["all", "all", "failed, two differ", "failed"], "red"),
            (["all", "all, two differ", "failed", "all", "failed"], "green"),
        ):
            with self.subTest(attempts=attempts):
                kept = [*self.kept]
                self.assertEqual(self.last(*attempts), expected)
                self.kept = kept

    def test_an_unknown_attempt_of_the_first_job_counts_as_the_first(self):
        self.assertFalse(self.runs(1))
        self.kept.append({"name": library.STOP, "created_at": self.time(1)})
        self.settled("2")
        with self.assertRaisesRegex(ValueError, "Run all jobs again"):
            self.settled("")

    def test_each_notice_counts_and_nothing_else(self):
        self.settled()
        self.assertIn("No attempt of this run found a disagreement", self.said.getvalue())
        before = [*self.kept]
        for name in library.STOPS:
            self.kept = [*before, {"name": name, "created_at": self.time(1, 20)}]
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, f"left {name}. Run all"):
                self.settled()

    def test_no_whole_answer_is_no_pass(self):
        attempt, item = self.listed("runs/13/attempts/1"), {"id": 1, "name": library.STOP, "created_at": self.time(1)}
        for get, error in (
            (subprocess.CalledProcessError(1, "gh"), subprocess.CalledProcessError),
            (["{}"], KeyError),
            ([attempt, subprocess.CalledProcessError(1, "gh")], subprocess.CalledProcessError),
            ([attempt, json.dumps({"total_count": 2, "artifacts": [item | {"name": "compiler"}]})], ValueError),
            ([attempt, json.dumps({"total_count": 1, "artifacts": [{"id": 1, "name": library.STOP}]})], KeyError),
        ):
            with self.subTest(error=error), self.assertRaises(error):
                self.settled(get=get)

    def test_the_first_job_says_its_attempt_and_whoever_takes_proofs_needs_it(self):
        head, _, steps = self.jobs["compiler"].partition("    steps:\n")
        self.assertRegex(head, r"\n      attempt: \$\{\{ steps\.build\.outputs\.attempt \}\}( #.*)?\n")
        [build] = [it for it in steps.split("\n      - ") if "        id: build\n" in it]
        self.assertIn(' "attempt=$GITHUB_RUN_ATTEMPT" >> "$GITHUB_OUTPUT"\n', build)
        taking = r"target_proofs\.py get|shared_library\.py get|shares\.py take"
        takes = {name for name, job in self.jobs.items() if re.search(taking, job)}
        self.assertEqual(takes, {"test", "arm64"})
        for name in takes | {"all-tests"}:
            self.assertRegex(self.jobs[name], r"(?m)^    needs: \[compiler, ")
