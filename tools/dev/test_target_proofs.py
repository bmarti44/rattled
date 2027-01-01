# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What cross builds and x86-64 test parts may share, what must run again, and when a difference stops sharing."""

import contextlib
import gzip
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
import zlib
from pathlib import Path
from unittest import mock

from receipts_for_tests import leave, row, sha, write

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import earlier  # noqa: E402
import kept_proofs  # noqa: E402
import shared_library as library  # noqa: E402
import target_proofs as proofs  # noqa: E402

T = "aarch64-macos", "plain"
ME = "-".join(T)
RUN = {"id": 8, "repository_id": 1, "head_repository_id": 1, "head_sha": "b" * 40, "head_branch": "work"}
GOOD = dict(RUN, event="workflow_dispatch", path=".github/workflows/tests.yml", conclusion="success", run_attempt=1, run_number=49)
ITEM = {"id": 77, "created_at": "2026-12-01T04:00:00Z", "workflow_run": RUN, "size_in_bytes": 1, "digest": "sha256:" + "b" * 64}


def archive(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


class TargetProofs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        self.root = Path("rattle")
        self.copies = self.root / "build/checked"
        self.notice = Path("disagreement-aarch64-macos-plain.txt")
        self.output = Path("outputs")
        for patch in (
            mock.patch.object(proofs, "RATTLE", self.root),
            mock.patch.object(library, "RATTLE", self.root),
            mock.patch.object(proofs.shutil, "which", return_value="zstd"),
            mock.patch.dict(
                os.environ,
                GITHUB_REPOSITORY="bmarti44/rattled",
                GITHUB_OUTPUT=str(self.output),
                GITHUB_SHA="a" * 40,
                GITHUB_RUN_NUMBER="50",
                GITHUB_STEP_SUMMARY="",
                FOUND="",
            ),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            patch.__enter__()
            self.addCleanup(patch.__exit__, None, None, None)
        for file in ("build/rattle", "bazel/checked.sh"):
            (self.root / file).parent.mkdir(parents=True)
            (self.root / file).write_text(file)
        (self.root / kept_proofs.BEGUN).mkdir()  # tests.py makes it before the build
        (self.root / "bazel-out").mkdir()
        Path("zstd").write_bytes(b"one version")
        self.entries = {f"{i:064x}.tar": str(i).encode() for i in range(27)}

    def find(self, info=GOOD, commit=True, notices=None):
        key = proofs.name(*T)
        artifacts = {key: [ITEM], **(notices or {})}
        with (
            mock.patch.object(earlier, "artifacts", side_effect=lambda name, **_: artifacts.get(name, [])),
            mock.patch.object(
                earlier,
                "get",
                side_effect=[
                    json.dumps(info),
                    json.dumps({"total_count": 1, "jobs": [{"id": 1, "name": "all tests", "conclusion": "success"}]}),
                ],
            ),
            mock.patch.object(library, "in_main", return_value=commit),
        ):
            return proofs.find(key)

    def test_only_recent_green_full_runs_now_in_main(self):
        self.assertEqual(self.find(), ITEM)
        self.assertEqual(self.find({**GOOD, "run_number": 50 - proofs.WINDOW}), ITEM)
        for bad in ({"run_attempt": 2}, {"conclusion": "failure"}, {"run_number": 50}, {"run_number": 50 - proofs.WINDOW - 1}):
            self.assertIsNone(self.find({**GOOD, **bad}))
        self.assertIsNone(self.find(commit=False))
        self.assertNotEqual(proofs.name(*T), proofs.name(T[0], "ordered"))
        self.assertNotEqual(proofs.name(*T), proofs.name("aarch64-linux", T[1]))

    def test_stop_notices_cover_all_jobs_and_the_library(self):
        self.assertIn(self.notice.stem, library.STOPS)
        for key in library.STOPS:
            self.assertIsNone(self.find(notices={key: [{"created_at": ITEM["created_at"]}]}))
            self.assertEqual(ITEM, self.find(notices={key: [{"created_at": "2026-11-29T00:00:00Z"}]}))

    def offered(self, *, expired=False, origin=RUN, conclusion="success", stop=None, size=1):
        """Which of the library, ARM64 and compiler jobs would download this producer's archive?"""
        names = [library.name(), proofs.name(*T), proofs.name(*proofs.COMPILER)]
        item = {**ITEM, "workflow_run": origin, "expired": expired, "size_in_bytes": size}
        copies = {name: [item] for name in names}
        if stop:
            later = {**RUN, "id": 9, "head_sha": os.environ["GITHUB_SHA"]}
            copies[stop.stem] = [{"id": 78, "workflow_run": later, "expired": False, "created_at": "2026-12-01T04:00:01Z"}]
        replies = {
            f"runs/{RUN['id']}": GOOD,
            f"runs/{RUN['id']}/jobs?per_page=100": {
                "total_count": 1,
                "jobs": [{"id": 1, "name": "all tests", "conclusion": conclusion}],
            },
        }
        for name in names + library.STOPS:
            entries = copies.get(name, [])
            replies[f"artifacts?name={name}&per_page=100"] = {"total_count": len(entries), "artifacts": entries}
        self.output.unlink(missing_ok=True)
        with (
            mock.patch.object(earlier, "get", side_effect=lambda path: json.dumps(replies[path])),
            mock.patch.object(
                library.subprocess, "check_output", return_value=json.dumps({"merge_base_commit": {"sha": RUN["head_sha"]}})
            ),
            tempfile.TemporaryDirectory() as stage,
            mock.patch.dict(os.environ, PART="12", PROOF_STAGE=stage),
            mock.patch.object(proofs, "download", side_effect=OSError("offline")) as download,
        ):
            library.find()
            offered = [self.output.exists()]
            if offered[0]:
                expected = {"id": item["id"], "digest": item["digest"], "run": origin["id"]}
                (record,) = self.output.read_text().splitlines()
                name, separator, payload = record.partition("=")
                self.assertEqual((name, separator), ("library", "="))
                self.assertEqual(json.loads(payload), expected)
            # Let get choose the size limit for each target. Stop before transferring any bytes.
            for pair in (T, proofs.COMPILER):
                download.reset_mock()
                proofs.get(*pair)
                offered.append(download.called)
            return offered

    def test_each_lookup_enforces_its_own_archive_size_limit(self):
        self.assertEqual(self.offered(size=library.kept_proofs.MOST_BYTES), [True] * 3)
        self.assertEqual(self.offered(size=library.kept_proofs.MOST_BYTES + 1), [False, True, True])
        self.assertEqual(self.offered(size=proofs.THEOREM_BYTES), [False, True, True])
        self.assertEqual(self.offered(size=proofs.THEOREM_BYTES + 1), [False, True, False])
        self.assertEqual(self.offered(size=proofs.LIMIT), [False, True, False])
        self.assertEqual(self.offered(size=proofs.LIMIT + 1), [False] * 3)

    def test_a_green_trial_a_fork_and_an_expired_upload_cannot_supply_a_full_run(self):
        self.assertEqual(self.offered(), [True] * 3)
        self.assertEqual(self.offered(conclusion="skipped"), [False] * 3)
        self.assertEqual(self.offered(origin={**RUN, "head_repository_id": 2}), [False] * 3)
        self.assertEqual(self.offered(expired=True), [False] * 3)

    def test_one_wrong_output_stops_the_next_library_arm_and_compiler_lookups(self):
        # The zip itself has the expected digest. One of its entries disagrees with a fresh result.
        good, key = sorted(self.entries)[16:18]  # Both due in run 50.
        self.get(archive({**self.entries, key: b"wrong output"}))
        self.step(next(self.copies.glob("*.tar")).name)
        self.step(good, self.entries[good])
        self.step(key, self.entries[key])
        with self.assertRaisesRegex(ValueError, "was offered another file with the same key"):
            proofs.compare(*T, "success")
        self.assertTrue(self.notice.is_file())
        self.assertIn(key[:-4], self.notice.read_text())
        self.assertFalse(self.output.exists())
        self.assertEqual(self.offered(), [True] * 3)
        self.assertEqual(self.offered(stop=self.notice), [False] * 3)

    def test_a_refused_entry_made_again_outside_the_sample_is_also_compared(self):
        self.ready()
        key = next(self.copies.glob("*.tar")).name
        self.step(key, b"fresh output")  # The step refused the copy, so it writes a fresh record instead of a marker.
        with self.assertRaisesRegex(ValueError, "was offered another file with the same key"):
            proofs.compare(*T, "success")
        self.assertIn(key[:-4], self.notice.read_text())
        self.assertFalse(self.output.exists())

    def test_a_change_to_the_compressor_rules_out_the_whole_archive(self):
        name = proofs.name(*T)
        Path("zstd").write_bytes(b"another version")
        self.assertNotEqual(proofs.name(*T), name)

    def test_try_older_runs_until_the_window_is_exhausted(self):
        key = proofs.name(*T)
        copies = [{**ITEM, "size_in_bytes": 0}] * 33 + [{**ITEM, "size_in_bytes": True}, {**ITEM, "id": None}, {}, ITEM]
        with (
            mock.patch.object(earlier, "artifacts", side_effect=lambda name, **_: copies if name == key else []),
            mock.patch.object(library, "complete") as check,
        ):
            self.assertEqual(proofs.find(key), ITEM)
            self.assertEqual(check.call_count, 1)
            copies[:] = [ITEM] * (proofs.WINDOW + 1)
            check.reset_mock()
            check.side_effect = [OSError("gone"), *([False] * 10), True]
            self.assertEqual(proofs.find(key), ITEM)
            self.assertEqual(check.call_count, 12)
            check.reset_mock()
            check.side_effect = None
            check.return_value = False
            self.assertIsNone(proofs.find(key))
            self.assertEqual(check.call_count, proofs.WINDOW)

    def get(self, data, *, prepared=None, pair=T):
        item = {**ITEM, "size_in_bytes": len(data), "digest": "sha256:" + hashlib.sha256(data).hexdigest()}

        def write_zip(args, *, stdout, check, timeout):
            self.assertEqual(args[:3], ["prlimit", f"--fsize={len(data)}", "--"])
            self.assertEqual(args[3:], ["gh", "api", "repos/bmarti44/rattled/actions/artifacts/77/zip"])
            self.assertTrue(check)
            self.assertEqual(timeout, proofs.DOWNLOAD_SECONDS)
            stdout.write(data if prepared is None else prepared)

        with (
            mock.patch.object(proofs, "find", return_value=item),
            mock.patch.object(proofs.subprocess, "run", side_effect=write_zip),
        ):
            proofs.get(*pair)
        # The workflow hands this on to each comparison. Each step has an output file of its own.
        said = self.output.read_text() if self.output.exists() else ""
        sample = library.destination(self.root, proofs.location(*pair)) / "sample.json"
        os.environ["FOUND"] = found = said.replace("checked=compiler\n", "").removeprefix("found=").strip()
        self.assertRegex(found, "^[0-9a-f]{64}$" if sample.exists() else "^$")
        if pair != proofs.COMPILER:  # a job that found nothing shares with another one instead
            self.output.unlink(missing_ok=True)

    def test_only_the_watchdog_can_publish_a_staged_target_lookup(self):
        with tempfile.TemporaryDirectory(dir=self.copies.parent) as stage, mock.patch.dict(os.environ, PROOF_STAGE=stage):
            self.get(archive(self.entries))
            self.assertFalse(self.copies.exists())
            pending = Path(stage) / "checked"
            self.assertEqual(len(list(pending.glob("*.tar"))), 24)
            self.assertEqual(len(json.loads((pending / "sample.json").read_text())), 3)

    def step(self, name, data=None, *, compiler=False, crate="crate", again=False, theorem=None, configuration="k8-fastbuild"):
        """A step that was made or taken, in place of what it did before. Or it ran again, and the first receipts stay."""
        if not again:
            self.forget(name)
        what, kind = "taken" if data is None else "made", "compiler-record" if compiler else "record"
        data = self.entries.get(name, b"") if data is None else data
        files = theorem and {self.named(name, crate): theorem}  # if it isn't what the archive holds
        it = leave(self.root, what, self.named(name, crate), name[:-4], data, files=files, configuration=configuration, kind=kind)
        [file] = (self.root / it.place(f"{it.step}.{kind}")).iterdir()
        return file

    @staticmethod
    def named(name, crate="crate"):
        return f"compiler/{name[:-4]}/{crate}.theorem"

    def begin(self, name, *, ended=None):
        """The receipts of checked.sh alone, where `ended` is what it made. The step can have several, one for each attempt."""
        it = row("began" if ended is None else "made", self.named(name), name[:-4], ended or b"", configuration="k8-fastbuild")
        write(self.root, it, "began")
        if ended is not None:
            write(self.root, it)

    def forget(self, name):
        """As if the step had never run."""
        for file in (self.root / kept_proofs.BEGUN).iterdir():
            if f"/{name[:-4]}/" in file.read_text():
                file.unlink()
        shutil.rmtree(self.root / "bazel-out/k8-fastbuild/bin/compiler" / name[:-4], ignore_errors=True)

    def lost(self, name):
        """It began and didn't end. Then Bazel leaves the folder that it had made for the record."""
        self.forget(name)
        (self.root / f"bazel-out/k8-fastbuild/bin/{self.named(name)}.record").mkdir(parents=True)
        self.begin(name)

    def ready(self):
        self.get(archive(self.entries))
        expected = json.loads((self.copies / "sample.json").read_text())
        self.assertEqual(len(expected), 3)
        self.assertEqual({p.name for p in self.copies.glob("*.tar")}, self.entries.keys() - expected.keys())
        for name, data in self.entries.items():
            if name in expected:
                self.assertEqual(expected[name], hashlib.sha256(data).hexdigest())
                self.step(name, data)
            else:
                self.assertEqual((self.copies / name).read_bytes(), data)
                self.step(name)
        return expected

    def test_the_compiler_and_library_stay_separate_and_check_a_fresh_sample(self):
        self.assertNotEqual(proofs.name(*proofs.COMPILER), proofs.name(*T))
        self.assertIn("disagreement-x86_64-compiler", library.STOPS)
        self.copies.mkdir()
        (self.copies / "sample.json").write_text("invalid")
        leave(self.root, "taken", "library/core/core.theorem", "9" * 64)  # which nobody has in the compiler's folder
        with mock.patch.dict(os.environ, PART="12"):
            self.get(archive(self.entries), pair=proofs.COMPILER)
            where = self.root / proofs.THEOREMS
            expected = json.loads((where / "sample.json").read_text())
            self.assertEqual(len(expected), 3)
            self.assertRegex(self.output.read_text(), "^found=.*\nchecked=compiler\n$")
            self.output.unlink()
            for key, data in self.entries.items():
                self.assertEqual((where / key).exists(), key not in expected)
                self.step(key, data if key in expected else None, compiler=True)
            proofs.compare(*proofs.COMPILER, "success")
            self.assertFalse(self.output.exists())
            self.assertFalse((self.root / proofs.FOLDER).exists())
            self.step(next(iter(expected)), b"wrong", compiler=True)
            with self.assertRaisesRegex(ValueError, "was offered another file with the same key"):
                proofs.compare(*proofs.COMPILER, "failure")
            self.assertTrue(Path("disagreement-x86_64-compiler.txt").exists())

    def missed_sample(self):
        with mock.patch.dict(os.environ, PART="12"):
            self.get(archive(self.entries), pair=proofs.COMPILER)
            found = os.environ["FOUND"]
        self.output.unlink()
        os.environ["FOUND"] = found
        where = self.root / proofs.THEOREMS
        key = next(where.glob("*.tar")).name
        return key, self.step(key, compiler=True)

    def test_check_one_actual_hit_when_the_sample_missed_every_theorem_in_this_part(self):
        key, _ = self.missed_sample()
        other = self.step("f" * 64 + ".tar", b"fresh", compiler=True)

        def build(command, *, cwd):
            self.assertEqual(cwd, self.root)
            self.assertEqual(command[:5], ["timeout", "--kill-after=1m", "15m", "bazelisk", "build"])
            self.assertIn("--define=checked=compiler+share", command)
            self.assertIn("--output_groups=crate_theorem", command)
            self.assertNotIn("--define=proof_times=on", command)
            self.assertEqual([it for it in command if it.startswith("//")], [f"//compiler/{key[:-4]}:crate"])
            self.assertFalse(any(it.startswith("--target_pattern_file") for it in command))
            where = self.root / proofs.THEOREMS
            self.assertFalse((where / key).exists())
            self.step(key, self.entries[key], compiler=True, again=True)
            return subprocess.CompletedProcess(command, 0)

        with mock.patch.object(proofs.subprocess, "run", side_effect=build) as run:
            proofs.compare(*proofs.COMPILER, "failure", "compiler+share")
            run.assert_not_called()
            proofs.compare(*proofs.COMPILER, "success", "compiler+share")
            self.assertEqual(run.call_count, 1)
        self.assertEqual(other.read_bytes(), b"fresh")
        self.assertFalse(self.output.exists())

    def test_the_record_must_identify_one_compiler_rule(self):
        key, _ = self.missed_sample()
        for name in ["all", "all-targets", "wrong:rule", "..."]:
            with self.subTest(name=name), mock.patch.object(proofs.subprocess, "run") as build:
                self.step(key, compiler=True, crate=name)
                with self.assertRaisesRegex(ValueError, "which target"):
                    proofs.compare(*proofs.COMPILER, "success", "compiler")
                build.assert_not_called()
                self.assertTrue((self.root / proofs.THEOREMS / key).exists())

    def test_a_second_build_must_make_the_proof_it_was_asked_for(self):
        key, _ = self.missed_sample()

        def wrong(command, *, cwd):
            self.assertIn("--define=checked=compiler", command)
            other = next(k for k in json.loads((self.root / proofs.THEOREMS / "sample.json").read_text()) if k != key)
            self.step(other, self.entries[other], compiler=True)
            return subprocess.CompletedProcess(command, 0)

        with (
            mock.patch.object(proofs.subprocess, "run", side_effect=wrong),
            self.assertRaisesRegex(ValueError, "requested theorem"),
        ):
            proofs.compare(*proofs.COMPILER, "success", "compiler")
        self.assertFalse(self.output.exists())

    def test_a_different_answer_in_the_second_build_also_stops_sharing(self):
        key, _ = self.missed_sample()

        def wrong(command, *, cwd):
            self.step(key, b"different", compiler=True, again=True)
            return subprocess.CompletedProcess(command, 1)

        with mock.patch.object(proofs.subprocess, "run", side_effect=wrong), self.assertRaisesRegex(ValueError, "another file"):
            proofs.compare(*proofs.COMPILER, "success", "compiler")
        self.assertIn(key[:-4], Path("disagreement-x86_64-compiler.txt").read_text())
        self.assertFalse(self.output.exists())

    def test_the_second_build_has_to_make_what_was_taken_and_not_what_lies_there_now(self):
        """Something replaced the archive after the step had taken it. What the second build has to make is the same as before. Or
        the archive was good, and something damaged the theorem as the step unpacked it. Then only the files differ."""
        for made, taken, equal in (("as before", None, True), ("replaced", None, False), ("as before", b"damaged", False)):
            with self.subTest(made=made, taken=taken):
                shutil.rmtree(self.root / proofs.THEOREMS, ignore_errors=True)
                key, _ = self.missed_sample()
                self.step(key, compiler=True, theorem=taken)
                (self.root / proofs.THEOREMS / key).write_bytes(b"replaced")

                def build(command, *, cwd, key=key, made=made):
                    data = self.entries[key] if made == "as before" else b"replaced"
                    self.step(key, data, compiler=True, again=True)
                    return subprocess.CompletedProcess(command, 0)

                with (
                    mock.patch.object(proofs.subprocess, "run", side_effect=build),
                    contextlib.nullcontext()
                    if equal
                    else self.assertRaisesRegex(ValueError, f"another file( from an earlier run)? with the same key {key[:-4]}"),
                ):
                    proofs.compare(*proofs.COMPILER, "success", "compiler")
                self.assertEqual(Path("disagreement-x86_64-compiler.txt").exists(), not equal)
                Path("disagreement-x86_64-compiler.txt").unlink(missing_ok=True)
                self.assertFalse(self.output.exists())

    def test_the_second_build_is_compared_with_all_that_was_taken_even_if_its_receipt_is_gone(self):
        """The receipt gets lost during the second build, or says by then what that one makes. Either is a fault by itself."""
        notice, differs = Path("disagreement-x86_64-compiler.txt"), "another file( from an earlier run)? with the same key"
        for taken, receipt, words in (
            (b"good", "as it was", None),
            (b"good", "gone", "^1 bad .* which this job took, is gone or says something else by now"),
            (b"damaged", "as it was", differs),
            (b"damaged", "gone", f"^2 bad .*{differs}"),
            (b"damaged", "another", f"^2 bad .*{differs}"),
        ):
            with self.subTest(taken=taken, receipt=receipt):
                shutil.rmtree(self.root / proofs.THEOREMS, ignore_errors=True)
                key, _ = self.missed_sample()
                self.step(key, compiler=True, theorem=taken)

                def build(command, *, cwd, key=key, receipt=receipt):
                    self.step(key, self.entries[key], compiler=True, again=True, theorem=b"good")
                    [file] = (self.root / kept_proofs.BEGUN).glob("*.taken")
                    if receipt == "gone":
                        file.unlink()
                    if receipt == "another":
                        file.write_text(file.read_text().replace(sha(b"damaged"), sha(b"good")))
                    return subprocess.CompletedProcess(command, 0)

                with (
                    mock.patch.object(proofs.subprocess, "run", side_effect=build),
                    self.assertRaisesRegex(ValueError, words) if words else contextlib.nullcontext(),
                ):
                    proofs.compare(*proofs.COMPILER, "success", "compiler")
                self.assertEqual(notice.exists(), taken == b"damaged")
                notice.unlink(missing_ok=True)

    def test_the_second_build_leaves_another_configuration_as_it_was(self):
        """Bazel makes the theorem again in one of them. What the other one took is still there, and is still compared."""
        notice, place = Path("disagreement-x86_64-compiler.txt"), "k8-opt"
        for says, lost, other in ((None, False, None), ("took another file", False, b"damaged"), ("^1 bad .* is gone", True, None)):
            with self.subTest(says=says):
                shutil.rmtree(self.root / proofs.THEOREMS, ignore_errors=True)
                key, _ = self.missed_sample()
                record = self.step(key, compiler=True, again=True, configuration=place)

                def build(command, *, cwd, key=key, lost=lost, other=other, record=record):
                    self.step(key, self.entries[key], compiler=True, again=True, theorem=other)
                    if lost:
                        record.parent.with_suffix("").unlink()
                    return subprocess.CompletedProcess(command, 0)

                with (
                    mock.patch.object(proofs.subprocess, "run", side_effect=build),
                    self.assertRaisesRegex(ValueError, says) if says else contextlib.nullcontext(),
                ):
                    proofs.compare(*proofs.COMPILER, "success", "compiler")
                self.assertEqual(notice.exists(), other is not None)
                notice.unlink(missing_ok=True)
                shutil.rmtree(self.root / f"bazel-out/{place}")

    def test_what_was_taken_is_still_compared_if_the_lookups_files_get_lost_during_the_second_build(self):
        where, notice = self.root / proofs.THEOREMS, Path("disagreement-x86_64-compiler.txt")
        for lost, data, count in (
            (where / "sample.json", b"different", 2),
            (where / "sample.json", None, 1),
            (where, b"different", 3),  # then the list is lost too
            (where, None, 2),
        ):
            with self.subTest(lost=lost, data=data):
                shutil.rmtree(where, ignore_errors=True)
                key, _ = self.missed_sample()

                def build(command, *, cwd, key=key, lost=lost, data=data):
                    lost.rename(self.root / "moved")
                    self.step(key, data or self.entries[key], compiler=True, again=True)
                    return subprocess.CompletedProcess(command, 0)

                with (
                    mock.patch.object(proofs.subprocess, "run", side_effect=build),
                    self.assertRaisesRegex(ValueError, f"^{count} bad .*{'another file' if data else ''}"),
                ):
                    proofs.compare(*proofs.COMPILER, "success", "compiler")
                self.assertEqual(notice.exists(), bool(data))
                notice.unlink(missing_ok=True)
                shutil.rmtree(self.root / "moved") if lost == where else (self.root / "moved").unlink()

    def test_a_second_build_that_does_not_end_also_stops_sharing(self):
        """It is refused or runs into the 15 minutes. If something before it failed, that is no answer about this theorem."""
        for began in (False, True):
            with self.subTest(began=began):
                shutil.rmtree(self.root / proofs.THEOREMS, ignore_errors=True)
                key, taken = self.missed_sample()
                theorem = taken.parent.with_suffix("")

                def stopped(command, *, cwd, key=key, taken=taken, began=began, theorem=theorem):
                    marks = str((self.root / kept_proofs.BEGUN).resolve())
                    self.assertLessEqual({f"--define=begun={marks}", f"--sandbox_writable_path={marks}"}, {*command})
                    if began:  # just before that Bazel removes what the step left the first time
                        shutil.rmtree(taken.parent)
                        theorem.unlink()
                        taken.parent.mkdir()
                        self.begin(key)
                    return subprocess.CompletedProcess(command, 124)

                with (
                    mock.patch.object(proofs.subprocess, "run", side_effect=stopped),
                    # That it began is one fault, and the disagreement another. The empty record beside the receipt is none.
                    self.assertRaisesRegex(ValueError, "^2 bad proof records. .* began .* and didn't end it, but .* offered it")
                    if began
                    else self.assertRaises(subprocess.CalledProcessError),
                ):
                    proofs.compare(*proofs.COMPILER, "success", "compiler")
                self.assertEqual(Path("disagreement-x86_64-compiler.txt").exists(), began)

    def test_an_unsuccessful_rebuild_cannot_validate_the_initial_run(self):
        key, _ = self.missed_sample()

        def unsuccessful(command, *, cwd):
            self.step(key, self.entries[key], compiler=True, again=True)
            return subprocess.CompletedProcess(command, 1)

        with (
            mock.patch.object(proofs.subprocess, "run", side_effect=unsuccessful),
            self.assertRaises(subprocess.CalledProcessError),
        ):
            proofs.compare(*proofs.COMPILER, "success", "compiler")

    def test_only_the_full_compiler_can_save_the_selected_theorems(self):
        with mock.patch.object(proofs, "find", return_value=None):
            with mock.patch.dict(os.environ, PART="3"):
                proofs.get(*proofs.COMPILER)
                self.assertFalse(self.output.exists())
                self.assertFalse((self.root / proofs.THEOREMS).exists())
            with mock.patch.dict(os.environ, PART="2"):
                proofs.get(*proofs.COMPILER)
                self.assertEqual(self.output.read_text(), "checked=compiler\n")
        self.output.unlink()
        paths, steps = [], {}
        for i, (size, cpu) in enumerate([(4, 9), (3, 8), (1, 1), (2, 0), (1, None)]):
            entry = self.step(f"{i:064x}.tar", bytes(size), compiler=True)
            paths.append(entry)
            if cpu is not None:
                steps[entry.parent.relative_to(self.root).as_posix().removesuffix(".compiler-record")] = cpu
        with mock.patch.dict(os.environ, PART="2"), mock.patch.object(proofs, "THEOREM_BYTES", proofs.ZIP_RESERVE + 4):
            proofs.compare(*proofs.COMPILER, "success")
            self.assertFalse(self.output.exists())  # missing profile
            profile = Path("proofs-2.json.gz")
            profile.write_bytes(b"bad")
            proofs.compare(*proofs.COMPILER, "success")
            self.assertFalse(self.output.exists())
            profile.write_bytes(gzip.compress(json.dumps({"steps": steps}).encode()))
            proofs.compare(*proofs.COMPILER, "failure")
            self.assertFalse(self.output.exists())
            with mock.patch.dict(os.environ, PART="9"), self.assertRaisesRegex(ValueError, "only the full compiler"):
                proofs.compare(*proofs.COMPILER, "success")
            proofs.compare(*proofs.COMPILER, "success")
            self.assertEqual(self.output.read_text().strip(), f"name={proofs.name(*proofs.COMPILER)}")
            self.assertEqual({file.name for file in (self.root / proofs.FOLDER).iterdir()}, {paths[1].name, paths[2].name})

    def test_only_unambiguous_positive_times_and_nonempty_steps_can_enter_the_selection(self):
        made, steps = {}, {}
        for i, cost in enumerate((2.5, True, "3", 0, None, -1, float("inf"), float("nan"), 13, 7)):
            key = f"{i:064x}.tar"
            entry = self.step(key, b"proof" if i != 8 else b"", compiler=True)
            made[key] = entry, "its SHA-256"
            path = entry.parent.relative_to(self.root).as_posix().removesuffix(".compiler-record")
            steps[path] = cost
            if i == 9:
                steps[path.replace("k8-fastbuild", "other")] = 12
        Path("proofs-2.json.gz").write_bytes(gzip.compress(json.dumps({"steps": steps}).encode()))
        first = next(iter(made))
        self.assertEqual(proofs.select_theorems(made), {first: made[first]})

    def test_compiler_lookup_stays_in_its_stage_and_enforces_its_own_limit(self):
        size = sum(map(len, self.entries.values()))
        with tempfile.TemporaryDirectory(dir=self.root) as stage, mock.patch.dict(os.environ, PART="3", PROOF_STAGE=stage):
            pending = Path(stage) / "compiler-theorems"
            with mock.patch.object(proofs, "THEOREM_BYTES", size - 1):
                self.get(archive(self.entries), pair=proofs.COMPILER)
                self.assertFalse(pending.exists())
                self.assertFalse(self.output.exists())
            self.get(archive(self.entries), pair=proofs.COMPILER)
            self.assertFalse((self.root / proofs.THEOREMS).exists())
            self.assertFalse((Path(stage) / "checked").exists())
            self.assertEqual(len(list(pending.glob("*.tar"))), 24)
            self.assertEqual(len(json.loads((pending / "sample.json").read_text())), 3)
            self.assertRegex(self.output.read_text(), "^found=.*\nchecked=compiler\n$")

    def test_a_partial_compiler_download_cannot_enable_reuse_in_a_reader(self):
        with mock.patch.dict(os.environ, PART="1"):
            self.get(archive(self.entries), prepared=b"short", pair=proofs.COMPILER)
            self.assertFalse(self.output.exists())
            self.assertFalse((self.root / proofs.THEOREMS).exists())
            with self.assertRaisesRegex(ValueError, "missing compiler proof folder"):
                proofs.compare(*proofs.COMPILER, "success")

    def test_pack_only_the_steps_this_job_itself_made(self):
        with mock.patch.object(proofs, "find", return_value=None):
            proofs.get(*T)
        for name, data in self.entries.items():
            self.step(name, data)
        proofs.compare(*T, "success")
        self.assertEqual(self.output.read_text().strip(), "name=" + proofs.name(*T))
        staged = self.root / proofs.FOLDER
        self.assertEqual(self.entries, {p.name: p.read_bytes() for p in staged.iterdir()})

    def test_what_changed_after_its_step_is_never_packed(self):
        for name, data in self.entries.items():
            file = self.step(name, data)
        file.write_bytes(b"another")
        with self.assertRaisesRegex(ValueError, "isn't what its step made"):
            proofs.compare(*T, "success")
        self.assertFalse(self.output.exists())
        self.assertFalse((self.root / proofs.FOLDER).exists())

    def test_a_job_using_earlier_proofs_cannot_publish_any(self):
        self.ready()
        proofs.compare(*T, "success")
        self.assertFalse(self.output.exists())
        self.assertFalse((self.root / proofs.FOLDER).exists())
        self.assertFalse(self.notice.exists())

    def test_no_success_without_records_even_on_a_cache_hit(self):
        self.get(archive(self.entries))
        with self.assertRaisesRegex(ValueError, "no fresh proofs"):
            proofs.compare(*T, "success")
        self.assertFalse(self.output.exists())

    def test_differing_fresh_records_are_not_published(self):
        key = next(iter(self.entries))
        self.step(key, b"fresh")
        self.step(key, b"different", crate="another", again=True)
        with self.assertRaisesRegex(ValueError, "two fresh copies"):
            proofs.compare(*T, "success")
        self.assertIn(key[:-4], self.notice.read_text())
        self.assertFalse(self.output.exists())

    def test_a_taken_record_has_to_be_empty(self):
        expected = self.ready()
        name = next(iter(self.entries.keys() - expected.keys()))
        self.step(name).write_bytes(b"partial")
        with self.assertRaisesRegex(ValueError, f"has a damaged record crate.theorem.record/{name[:-4]}.taken"):
            proofs.compare(*T, "success")
        self.assertFalse(self.output.exists())

    def test_a_stored_proof_must_be_a_regular_nonempty_file(self):
        expected = self.ready()
        name = next(iter(self.entries.keys() - expected.keys()))
        source = self.copies / name
        another = source.with_suffix(".copy")
        source.rename(another)
        source.symlink_to(another.name)
        with self.assertRaisesRegex(ValueError, "invalid earlier proof"):
            proofs.compare(*T, "success")
        source.unlink()
        source.touch()
        with self.assertRaisesRegex(ValueError, "invalid earlier proof"):
            proofs.compare(*T, "success")
        self.assertFalse(self.output.exists())

    def test_what_was_set_aside_goes_before_an_archive_that_should_not_be_there(self):
        name = next(iter(self.ready()))
        (self.copies / name).write_bytes(b"other")
        self.step(name, b"other")
        with self.assertRaisesRegex(ValueError, "was offered another file with the same key"):
            proofs.compare(*T, "success")
        self.assertIn(name[:-4], self.notice.read_text())

    def test_no_fault_of_the_lookups_files_hides_a_difference_or_passes(self):
        """What the lookup said, its list and the place of the proof that it set aside. Each fault turns the job red, and nothing is
        packed. If the proof came out differently too, that leaves the notice as long as anything says what it was before. An
        equal one leaves it too if the list names another hash, for this proof or for any other. If that is by chance the one of
        what came out here, nothing is left to say that the proof differs, and only the list shows it."""
        expected = self.ready()
        name, other = sorted(expected)[:2]
        for it in self.entries:
            self.step(it, self.entries[it])  # so that nothing was taken, and the job looks like one that found nothing
        sample, entry, whole = self.copies / "sample.json", self.copies / name, json.dumps(expected)
        said, moved = os.environ["FOUND"], ("1" if name[0] == "0" else "0") + name[1:]
        changed, none = "isn't what the lookup wrote", "nothing says which earlier proofs were set aside"
        nothing, place = "the lookup found no earlier proof, but there is", "invalid earlier proof"
        (copy := self.root / "copy.json").write_text(whole)
        for fault, says, notice in (
            ({}, None, True),
            *(({"list": text}, none, False) for text in (None, "", whole[:-9], "[]", "null")),
            ({"list": "{}"}, changed, False),
            ({"list": json.dumps({"../x": "a" * 64})}, changed, False),
            ({"list": json.dumps({key: it for key, it in expected.items() if key != name})}, changed, False),
            ({"list": json.dumps({moved if key == name else key: it for key, it in expected.items()})}, changed, False),
            ({"list": json.dumps(expected | {name: "short"})}, changed, False),
            ({"list": json.dumps({key: it for key, it in expected.items() if key != other})}, changed, True),
            ({"list": json.dumps(expected | {other: "short"})}, changed, True),
            ({"list": json.dumps(expected | {other: 1})}, changed, True),
            *(({"list": json.dumps(expected | {it: "a" * 64})}, changed, "always") for it in (name, other)),
            ({"list": json.dumps(expected | {name: sha(b"different")})}, changed, "if equal"),
            ({"found": ""}, nothing, True),
            ({"found": "", "list": ""}, nothing, False),
            ({"found": "", "list": None, "entry": lambda: entry.write_bytes(self.entries[name])}, nothing, True),
            ({"found": "yes"}, changed, True),
            ({"entry": entry.touch}, place, True),
            ({"entry": entry.mkdir}, place, True),
            ({"entry": lambda: entry.symlink_to("nowhere")}, place, True),
            ({"entry": lambda: entry.symlink_to(sample.name)}, place, True),
            # Neither of these changes what is known of the earlier proof.
            ({"entry": lambda: entry.write_bytes(b"anything")}, None, True),
            ({"list": None, "entry": lambda: sample.symlink_to(copy.resolve())}, None, True),
        ):
            for differs in (False, True):
                with self.subTest(fault=fault, differs=differs), mock.patch.dict(os.environ, FOUND=fault.get("found", said)):
                    sample.unlink(missing_ok=True)
                    if (text := fault.get("list", whole)) is not None:
                        sample.write_text(text)
                    fault.get("entry", lambda: None)()
                    self.step(name, b"different" if differs else self.entries[name])
                    left = {"always": True, "if equal": not differs}.get(notice, differs and notice)
                    words = "was offered another file with the same key" if left else says
                    with self.assertRaisesRegex(ValueError, words) if words else contextlib.nullcontext():
                        proofs.compare(*T, "success")
                    self.assertEqual(self.notice.exists(), left)
                    self.assertFalse(self.output.exists())
                    self.assertFalse((self.root / proofs.FOLDER).exists())
                    self.notice.unlink(missing_ok=True)
                    entry.rmdir() if entry.is_dir() else entry.unlink(missing_ok=True)
        self.step(name, self.entries[name])
        del os.environ["FOUND"]  # the workflow lacks the line
        with self.assertRaisesRegex(ValueError, changed):
            proofs.compare(*T, "success")

    def test_a_list_that_was_damaged_as_it_was_written_is_not_what_the_lookup_says(self):
        """One digit of a key is another one from the start, so nothing says what that proof was before."""
        real = Path.write_bytes

        def write_bytes(path, data):
            if path.name == "sample.json":
                name = min(json.loads(data)).encode()
                data = data.replace(name, (b"1" if name[:1] == b"0" else b"0") + name[1:])
            return real(path, data)

        with mock.patch.object(Path, "write_bytes", write_bytes):
            self.get(archive(self.entries))
        listed = json.loads((self.copies / "sample.json").read_text())
        for it, data in self.entries.items():
            if (self.copies / it).exists():
                self.step(it)
            else:
                self.step(it, data if it in listed else b"different")
        with self.assertRaisesRegex(ValueError, "^1 bad .* isn't what the lookup wrote"):
            proofs.compare(*T, "success")
        self.assertFalse(self.output.exists())

    def test_what_nobody_can_read_hides_no_other(self):
        """The list, or the size of a record. All else is still compared, and nothing is packed."""
        self.ready()
        refused = min(self.copies.glob("*.tar"))
        self.step(refused.name, b"fresh")
        sample, real = self.copies / "sample.json", os.path.getsize
        whole, other = sample.read_text(), self.named(max(self.entries.keys() - json.loads(sample.read_text()).keys()))

        def getsize(path):
            if f"{other}.record" in str(path):
                raise OSError("the disk is broken")
            return real(path)

        for text, broken, count in ((whole[:-9], real, 2), (whole, getsize, 2), ("", getsize, 3)):
            sample.write_text(text)
            with (
                self.subTest(text=text, broken=broken),
                mock.patch.object(os.path, "getsize", side_effect=broken),
                self.assertRaisesRegex(ValueError, f"^{count} bad proof records. .* was offered another file with the same key"),
            ):
                proofs.compare(*T, "success")
            self.assertIn(refused.stem, self.notice.read_text())
            self.notice.unlink()
            self.assertFalse(self.output.exists())

    def test_a_different_commit_changes_the_sample(self):
        sample = self.ready()
        other = Path("other")
        other.mkdir()
        path = Path("copy.zip")
        path.write_bytes(archive(dict(reversed(list(self.entries.items())))))
        proofs.unpack(path, other, os.environ["GITHUB_SHA"])
        self.assertEqual(sample, json.loads((other / "sample.json").read_text()))
        another = Path("another")
        another.mkdir()
        proofs.unpack(path, another, "f" * 40)
        self.assertNotEqual(sample, json.loads((another / "sample.json").read_text()))

    def test_a_tenth_rotates_even_when_the_commit_stays_the_same_or_trials_alternate(self):
        # The large cases are the sizes of the selected x86-64 and four ARM64 archives in BUILD_TIMES.md.
        for count in (1, 9, 10, 11, 13, 27, 80, 205, 217, 296, 322):
            names = [f"{i:064x}.tar" for i in range(count)]
            for stride in (1, 2):
                seen = set()
                for i in range(11 if stride == 1 else 16):
                    number = 50 + i * stride
                    commit = "a" * 40 if stride == 1 else f"{i:040x}"
                    sample = proofs.sampled(names, commit, number)
                    self.assertEqual(len(sample), (count + 9) // 10)
                    seen.update(sample)
                    names.reverse()
                self.assertEqual(seen, set(names))

    def test_each_key_is_due_three_times_before_expiry_even_if_some_other_runs_are_trials(self):
        for count in (1, 5, 31, 32, 33, 80, 322):
            names = [f"{i:064x}.tar" for i in range(count)]
            # Assign each visit its run, independently of the commit's extra choices.
            visits = [[] for _ in range(32)]
            for i, key in enumerate(names * 3, start=1):
                visits[(32 * i - 1) // (3 * count)].append(key)
            for start in (1, 32, 173):
                for number in range(start, start + 32):
                    sample = proofs.sampled(names, f"{number:040x}", number)
                    self.assertTrue(set(visits[(number - 1) % 32]) <= sample, (count, number))

    def test_the_rotation_withholds_each_key_from_the_actual_archive(self):
        path = Path("copy.zip")
        path.write_bytes(archive(self.entries))
        seen = set()
        for number in range(50, 61):
            folder = Path(str(number))
            folder.mkdir()
            with mock.patch.dict(os.environ, GITHUB_RUN_NUMBER=str(number)):
                told = proofs.unpack(path, folder, os.environ["GITHUB_SHA"])
            self.assertEqual(told, (27, 3, library.digest(folder / "sample.json")))
            sample = json.loads((folder / "sample.json").read_text())
            self.assertEqual(set(sample), self.entries.keys() - {p.name for p in folder.glob("*.tar")})
            for key, digest in sample.items():
                self.assertEqual(digest, hashlib.sha256(self.entries[key]).hexdigest())
            seen.update(sample)
        self.assertEqual(seen, self.entries.keys())

    def test_a_taken_record_cannot_replace_a_proof_that_is_due(self):
        self.ready()
        key = sorted(self.entries)[16]  # The first key due in run 50 of a 27-entry archive.
        (self.copies / key).write_bytes(self.entries[key])
        self.step(key)
        with self.assertRaisesRegex(ValueError, "no matching source"):
            proofs.compare(*T, "success")
        self.assertFalse(self.output.exists())

    def test_report_disagreements_even_after_an_error_in_another_step(self):
        """Such as a record that nobody knows, or an earlier proof that can't be read and comes first."""
        sample = self.ready()
        name = next(iter(sample))
        self.step(name, b"different")
        unknown = self.root / "bazel-out/k8-fastbuild/bin/compiler/a/a.theorem.record"
        unknown.mkdir(parents=True)
        (unknown / ("0" * 63 + "z.tar")).write_bytes(b"incomplete")
        refused = min(self.copies.glob("*.tar"))
        self.step(refused.name, b"fresh")  # It refused its copy, and nobody can say now what that was.
        real = library.digest

        def digest(file):
            if file == refused:
                raise OSError("the disk is broken")
            return real(file)

        with mock.patch.object(library, "digest", side_effect=digest), self.assertRaisesRegex(ValueError, "^3 bad .* another file"):
            proofs.compare(*T, "failure")
        same = f"was offered another file with the same key {name[:-4]}"
        self.assertRegex(self.notice.read_text(), f"^part {ME} made {self.named(name)}, but part {ME} {same}\n$")
        self.assertFalse(self.output.exists())

    def unended(self, name, *, result="failure", notice=True, count=2):
        # That it began is one fault, and the disagreement another. An empty record beside the receipt is none of its own.
        end = f"{self.named(name)} began with the key {name[:-4]} and didn't end"
        if notice:
            end = f"part {ME} began {self.named(name)} and didn't end it, but part {ME} .* it with the same key {name[:-4]}"
        with self.assertRaisesRegex(ValueError, f"^{count} bad proof records. {end}"):
            proofs.compare(*T, result)
        self.assertEqual(self.notice.exists(), notice)
        self.assertFalse(self.output.exists())

    def test_a_step_of_the_tenth_that_did_not_end_stops_the_next_lookups(self):
        """Its checker says no now, or it died, or it was stopped at a limit. The mark is the same, also if Bazel died with it."""
        first, *_ = self.ready()
        self.lost(first)
        # An older version of it was refused as well. That one has no earlier answer, and doesn't hide this one.
        self.begin("0" * 60 + "beef.tar")
        self.unended(first, count=3)
        self.assertRegex(self.notice.read_text(), f"^part {ME} began {self.named(first)} and didn't end it, .* was offered it")
        self.assertEqual(self.offered(), [True] * 3)
        self.assertEqual(self.offered(stop=self.notice), [False] * 3)

    def test_a_second_attempt_does_not_make_up_for_the_first(self):
        first, *_ = self.ready()
        self.begin(first)
        self.unended(first, result="success")

    def test_a_second_attempt_proves_what_no_earlier_run_did(self):
        self.ready()
        name = "f" * 64 + ".tar"
        self.begin(name)
        self.step(name, b"fresh", again=True)
        self.unended(name, result="success")
        self.assertIn(f"{ME} made it", self.notice.read_text())

    def test_a_step_of_the_tenth_whose_record_got_lost_is_no_answer_either(self):
        """But what it made is known, and counts if it is another file than before."""
        first, *_ = self.ready()
        self.forget(first)
        self.begin(first, ended=self.entries[first])
        for result in ("failure", "success"):
            with self.assertRaisesRegex(ValueError, f"^2 bad proof records. .*/{first[:-4]}/crate.theorem was made and is gone"):
                proofs.compare(*T, result)
        self.assertFalse(self.notice.exists())
        self.assertFalse(self.output.exists())
        self.forget(first)
        self.begin(first, ended=b"another")
        with self.assertRaisesRegex(ValueError, f"was offered another file with the same key {first[:-4]}"):
            proofs.compare(*T, "failure")
        self.assertIn(first[:-4], self.notice.read_text())

    def test_a_step_that_refused_its_copy_and_did_not_end_leaves_the_notice(self):
        self.ready()
        name = next(self.copies.glob("*.tar")).name  # outside the tenth
        self.lost(name)
        self.unended(name)

    def test_a_step_that_no_earlier_run_proved_leaves_no_notice(self):
        """So a proof that this commit breaks doesn't stop other runs. It has a key of its own."""
        self.ready()
        name = "f" * 64 + ".tar"
        self.lost(name)
        self.unended(name, notice=False, count=1)
        for file in (self.root / kept_proofs.BEGUN).glob("*.began"):
            if name[:-4] in file.read_text():
                file.unlink()
        with self.assertRaisesRegex(ValueError, "^1 bad proof records. .*crate.theorem has a record that no receipt speaks of"):
            proofs.compare(*T, "failure")
        self.assertFalse(self.notice.exists())

    def test_a_step_of_the_tenth_that_never_began_leaves_no_notice(self):
        """Something before it failed, and that turns the job red. Or no target needs it any more, and all is well."""
        first, *_ = self.ready()
        self.forget(first)
        for result in ("failure", "success"):
            proofs.compare(*T, result)
        self.assertFalse(self.notice.exists())

    def test_without_marks_nobody_can_say_what_began(self):
        self.ready()
        (self.root / kept_proofs.BEGUN).rename("moved")
        for result in ("failure", "success"):
            with self.assertRaisesRegex(ValueError, "nothing says which steps began"):
                proofs.compare(*T, result)
        Path("moved").rename(self.root / kept_proofs.BEGUN)
        (self.root / kept_proofs.BEGUN / "new.12345678").touch()  # a step was stopped before its command began
        proofs.compare(*T, "failure")
        (self.root / kept_proofs.BEGUN / "other").touch()
        with self.assertRaisesRegex(ValueError, "unreadable receipt other"):
            proofs.compare(*T, "failure")
        self.assertFalse(self.notice.exists())

    def test_no_reuse_without_any_fresh_comparison(self):
        for key in self.ready():
            self.forget(key)
        with self.assertRaisesRegex(ValueError, "no fresh proof"):
            proofs.compare(*T, "success")
        # If the build failed before it reached the sample, leave the original proof error to explain why.
        proofs.compare(*T, "failure")
        self.assertFalse(self.notice.exists())
        self.assertFalse(self.output.exists())

    def test_failed_transfer_or_incomplete_archive_means_a_cold_build(self):
        good = archive(self.entries)
        for data, actual in (
            (good, good[:40]),
            (good, b"!" * len(good)),
            (b"empty", None),
            (archive({}), None),
            (archive({**self.entries, "packing": b"partial"}), None),
        ):
            self.get(data, prepared=actual)
            self.assertEqual(list(self.copies.iterdir()), [])
            self.copies.rmdir()

    def test_transfer_stops_at_each_entry_limit(self):
        copied = io.BytesIO()
        with self.assertRaisesRegex(ValueError, "oversized"):
            proofs.transfer(io.BytesIO(b"excess"), copied.write, 5)
        self.assertLessEqual(copied.tell(), 5)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            proofs.transfer(io.BytesIO(b"short"), copied.write, 6)

    def test_broken_deflate_stream_leaves_no_proofs(self):
        commit = os.environ["GITHUB_SHA"]
        ordered = sorted(self.entries, key=lambda k: hashlib.sha256((commit + k).encode()).digest())
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for key in ordered:
                z.writestr(key, self.entries[key])
        # Damage only the last stream. The header, archive length and all preceding proofs are intact.
        with zipfile.ZipFile(buf) as z:
            last = z.getinfo(ordered[-1])
        data = bytearray(buf.getvalue())
        data[last.header_offset + 30 + len(last.filename) + len(last.extra)] = 7  # invalid deflate block type
        path = Path("broken.zip")
        path.write_bytes(data)
        partial = Path("partial")
        partial.mkdir()
        with self.assertRaises(zlib.error):
            proofs.unpack(path, partial, commit)
        self.assertTrue(any(partial.glob("*.tar")))
        self.get(data)
        self.assertEqual(list(self.copies.iterdir()), [])

    def test_a_stalled_transfer_is_abandoned_and_the_job_starts_empty(self):
        def stalled(command, *, stdout, timeout, **kwargs):
            stdout.write(b"partial")
            self.assertTrue(0 < timeout <= 600)
            raise proofs.subprocess.TimeoutExpired(command, timeout)

        with (
            mock.patch.object(proofs, "find", return_value=ITEM),
            mock.patch.object(proofs.subprocess, "run", side_effect=stalled),
        ):
            proofs.get(*T)
        self.assertEqual(list(self.copies.iterdir()), [])
        self.assertEqual(
            set(self.copies.parent.iterdir()), {self.copies, self.copies.parent / "rattle", self.root / kept_proofs.BEGUN}
        )

    def test_cannot_publish_if_the_compressor_has_gone_away(self):
        for key, data in self.entries.items():
            self.step(key, data)
        with mock.patch.object(proofs.shutil, "which", return_value=None):
            proofs.compare(*T, "success")
        self.assertFalse(self.output.exists())
        self.assertFalse((self.root / proofs.FOLDER).exists())

    def test_oversized_archive_and_partial_build_are_not_published(self):
        size = sum(map(len, self.entries.values()))
        with mock.patch.object(proofs, "LIMIT", size - 1):
            self.get(archive(self.entries))
            self.assertEqual(list(self.copies.iterdir()), [])
        for name, data in self.entries.items():
            self.step(name, data)
        with mock.patch.object(proofs, "LIMIT", size + proofs.ZIP_RESERVE - 1):
            proofs.compare(*T, "success")
        proofs.compare(*T, "failure")
        self.assertFalse(self.output.exists())
        with mock.patch.object(proofs, "LIMIT", size + proofs.ZIP_RESERVE):
            proofs.compare(*T, "success")
        self.assertEqual(self.output.read_text().strip(), "name=" + proofs.name(*T))

    def test_only_four_numbered_parts_try_compiler_theorems_and_compare_them(self):
        workflow = (ROOT / ".github/workflows/tests.yml").read_text()
        parts = workflow.split("\n  test:\n", 1)[1].split("\n  antt:\n", 1)[0]
        lookup, test = parts.split("      - name: Test\n", 1)
        lookup = lookup.split("id: theorems", 1)[1]
        self.assertIn("!inputs.machine && github.run_attempt == 1 && github.ref_type == 'branch'", lookup)
        self.assertIn("github.ref_name != 'main' && contains(fromJSON('[1,2,3,13]'), matrix.part)", lookup)
        self.assertIn("tools/ci/proof-lookup 7m python3 tools/ci/target_proofs.py get x86_64 compiler", lookup)
        self.assertIn("steps.theorems.outcome == 'success' && steps.theorems.outputs.checked", test)
        self.assertIn('if [ "$THEOREMS" = compiler ]; then', test)
        self.assertIn('if [ "$CHECKED" = share ]; then CHECKED=compiler+share; else CHECKED=compiler; fi', test)
        self.assertIn("options+=(--cache_test_results=no)", test)
        comparing, keeping = test.split("      - name: Pack a copy", 1)
        self.assertIn(
            "!cancelled() && steps.theorems.outcome == 'success' && steps.theorems.outputs.checked == 'compiler'", comparing
        )
        self.assertIn('echo "mode=$CHECKED" >> "$GITHUB_OUTPUT"', test)
        self.assertIn("MODE: ${{ steps.tested.outputs.mode }}", comparing)
        self.assertIn("\n          FOUND: ${{ steps.theorems.outputs.found }}\n", comparing)
        self.assertIn('target_proofs.py compare x86_64 compiler "$TESTED" "$MODE"', comparing)
        self.assertNotIn("continue-on-error", comparing)
        self.assertIn("name: disagreement-x86_64-compiler-${{ matrix.part }}", comparing)
        self.assertIn("path: disagreement-x86_64-compiler.txt", comparing)
        self.assertIn("matrix.part == 2 && steps.compared.outcome == 'success' && steps.compared.outputs.name", keeping)
        self.assertIn("path: rattle/build/target-proofs/*.tar", keeping)

    BOTH_WAYS = "${{ steps.both.outcome == 'success' && 'library-disagreement' || 'disagreement-of-this-run-alone' }}"

    def test_a_lookup_reads_each_notice_that_a_job_can_leave(self):
        """The parts and builds come from the workflow, so one that begins to take proofs can't be forgotten in the list."""
        workflow = (ROOT / ".github/workflows/tests.yml").read_text()
        lookup = workflow.split("id: theorems\n", 1)[1].split("      - name:", 1)[0]
        [parts] = re.findall(r"contains\(fromJSON\('(\[[0-9,]+\])'\), matrix\.part\)", lookup)
        builds = re.findall(r"          - target: (\S+)\n            loads: (\S+)\n", workflow.split("\n  arm64:\n", 1)[1])
        self.assertEqual(len(builds), 4)
        leaves = {
            "library-disagreement": ["library-disagreement"],
            "disagreement-x86_64-compiler-${{ matrix.part }}": [
                f"disagreement-x86_64-compiler-{part}" for part in json.loads(parts)
            ],
            "disagreement-${{ matrix.target }}-${{ matrix.loads }}": [f"disagreement-{target}-{loads}" for target, loads in builds],
        }
        uploads = re.findall(r"uses: actions/upload-artifact@.*\n        with:\n          name: (.*disagreement.*)\n", workflow)
        # A run that asks AnTT both ways has a last job of its own. If a step wasn't compared there, no other run hears of it.
        self.assertEqual(sorted(uploads), sorted([*leaves, self.BOTH_WAYS]))
        self.assertNotIn("disagreement-of-this-run-alone", library.STOPS)
        for upload, names in leaves.items():
            for name in names:
                self.assertIn(name, library.STOPS, upload)
        # The notices of parts that looked before stay for 14 days, and a branch with the older workflow can still leave one.
        self.assertLessEqual({9, 11, 12}, {*library.COMPILER_PARTS})

    def test_each_comparison_that_fails_uploads_its_notice(self):
        """A later run and a second attempt know of a disagreement only by these uploads."""
        workflow = (ROOT / ".github/workflows/tests.yml").read_text()
        compared = "steps.compared.outcome == 'failure'"
        both, final = (
            " || ".join(f"steps.{step}.outcome == 'failure'" for step in steps)
            for steps in (("shares", "loads"), ("comparison", "shares", "loads"))
        )
        for name, file, *when in (
            ("disagreement-x86_64-compiler-${{ matrix.part }}", "disagreement-x86_64-compiler", compared),
            (
                "disagreement-${{ matrix.target }}-${{ matrix.loads }}",
                "disagreement-${{ matrix.target }}-${{ matrix.loads }}",
                compared,
            ),
            (library.STOP, library.STOP, f"({final})"),
            (self.BOTH_WAYS, library.STOP, f"({both})"),
        ):
            with self.subTest(name=name):
                steps = [it for it in workflow.split("\n      - ") if f"\n          name: {name}\n" in it]
                asked = [re.findall(r"\n        if: (.*)", step) for step in steps]
                self.assertEqual(asked, [[f"${{{{ failure() && {it} }}}}"] for it in when])
                for step in steps:
                    self.assertEqual(re.findall(r"\n          path: (.*)", step), [f"{file}.txt"])
                    self.assertIn("\n          retention-days: 14\n", step)
                    self.assertNotIn("continue-on-error", step)

    def test_only_the_cross_proof_jobs_can_consume_target_archives(self):
        workflow = (ROOT / ".github/workflows/tests.yml").read_text()
        first, _, jobs = workflow.partition("\n  arm64:\n")
        targets, _, last = jobs.partition("\n  all-tests:\n")
        outside = first.split("\n  test:\n")[0] + first.split("\n  antt:\n")[1] + last
        self.assertNotIn("target_proofs.py", outside)
        self.assertEqual(first.count("target_proofs.py"), 2)
        self.assertNotIn("checked=compiler", outside + targets)
        self.assertNotIn("checked=targets", first + last)
        self.assertIn("actions: read", targets)
        lookup, proving = targets.split("      - name: Prove\n", 1)
        lookup = lookup.split("id: earlier", 1)[1].split("      - name:", 1)[0]
        first_time = "github.run_attempt == 1 && github.ref_type == 'branch' && github.ref_name != 'main'"
        self.assertIn(f"if: ${{{{ {first_time} && !inputs.both_ways }}}}", lookup)
        self.assertIn("continue-on-error: true", lookup)
        self.assertIn("command -v zstd\n          tools/ci/proof-lookup 15m python3 tools/ci/target_proofs.py get", lookup)
        self.assertIn("EARLIER: ${{ steps.earlier.outcome }}", proving)
        self.assertIn('if [ "$EARLIER" = success ]; then\n            options+=(--define=checked=targets', proving)
        # Nothing else in the job leads there. After a lookup that failed it has checked=run, which reads no archive
        # (check_kept.py), or checked=off. test_arm64_shares.py runs these lines with each answer.
        self.assertEqual(targets.count("checked=targets "), 1)
        self.assertEqual(proving.split("      - name:", 1)[0].count("checked=targets"), 1)
        self.assertIn("options+=(--define=checked=off)", proving.split("else", 1)[1].split("fi\n", 1)[0])
        self.assertNotIn("continue-on-error:", proving.split("      - name: Stop reusing", 1)[0])
        compare = proving.split("id: compared", 1)[1].split("      - name:", 1)[0]
        # A job that shares found no archive to compare with, and arm64_shares.py packs its proofs.
        self.assertIn("if: ${{ !cancelled() && steps.earlier.outcome == 'success' && !steps.sharing.outputs.share }}", compare)
        self.assertIn("target_proofs.py compare", compare)
        self.assertIn("\n          FOUND: ${{ steps.earlier.outputs.found }}\n", compare)
        self.assertIn("name: disagreement-${{ matrix.target }}-${{ matrix.loads }}", targets)
        self.assertIn("--define=checked=targets --cache_test_results=no", targets)
        for file in ("rattle/verdict.sh", "tools/ci/recheck", ".github/workflows/release.yml"):
            self.assertNotIn("checked=targets", (ROOT / file).read_text())
        for file in (ROOT / ".github/workflows").glob("*.y*ml"):
            if file.name != "tests.yml":
                self.assertNotIn("target_proofs.py", file.read_text(), file.name)
                self.assertNotIn("checked=targets", file.read_text(), file.name)
