# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What the jobs of a branch run hand each other, and which faults leave a step to be made again or turn the run red."""

import contextlib
import gzip
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

from receipts_for_tests import forget, leave, sha

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import arm64_shares  # noqa: E402
import earlier  # noqa: E402
import kept_proofs  # noqa: E402
import measure  # noqa: E402
import receipts  # noqa: E402
import shared_library as library  # noqa: E402
import shares  # noqa: E402
import target_proofs  # noqa: E402

CRATE = "//compiler/resolve:resolve"
STEP, OTHER_STEP = "compiler/resolve/resolve.theorem", "library/core/core.contracts"
UNLISTED = "bazel-out/k8-fastbuild/bin/library/access/access.theorem"  # a small crate that every part of run 52993165883 made
KEY, OTHER = "a" * 64, "b" * 64
REAL_TABLE = shares.table  # which most cases replace


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        self.rattle = Path("rattle")
        (self.rattle / kept_proofs.BEGUN).mkdir(parents=True)  # as `prove` leaves it
        self.said = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.said))
        environment = {"GITHUB_SHA": "c" * 40, "GITHUB_RUN_ID": "7", "GITHUB_OUTPUT": "outputs", "GITHUB_STEP_SUMMARY": ""}
        for patch in (
            mock.patch.object(shares, "RATTLE", self.rattle),
            mock.patch.object(shares, "table", return_value=[{CRATE: 100}]),
            mock.patch.object(shares.time, "sleep"),
            mock.patch.dict(os.environ, environment),
        ):
            self.enterContext(patch)

    def record(self, step=STEP, key=KEY, data=b"proof", taken=False, configuration="k8-opt"):
        """A step that this job made or took, with its receipt. Returns the receipt's number."""
        folder = self.rattle / "bazel-out" / configuration / "bin" / f"{step}.record"
        folder.mkdir(parents=True)
        (folder / f"{key}.{'taken' if taken else 'tar'}").write_bytes(b"" if taken else data)
        if taken and data is not None:
            entry = self.rattle / shares.TAKEN / step / f"{key}.tar"
            entry.parent.mkdir(parents=True, exist_ok=True)
            entry.write_bytes(data)
        return leave(self.rattle, "taken" if taken else "made", step, key, data, configuration=configuration)

    def begin(self, step=STEP, key=KEY):
        """A step that didn't end. Bazel makes the folder for its record before the step runs, and leaves it there if that fails."""
        (self.rattle / "bazel-out/k8-opt/bin" / f"{step}.record").mkdir(parents=True, exist_ok=True)
        leave(self.rattle, "began", step, key)


class Plan(unittest.TestCase):
    def test_two_parts_have_each_crate_but_those_that_prove_the_library_anyway_all_of_it(self):
        plan = shares.plan(shares.table(), 17)
        self.assertEqual(set(plan), set(range(1, 18)))
        # By name, since all else here goes by the table. Without one of them each part would make it again.
        library = {f"//library/{name}:{name}" for name in ("alloc", "core", "heap", "std")}
        self.assertEqual({label for label in shares.costs() if label.startswith("//library/")}, library)
        for label in shares.costs():
            makers = [part for part, labels in plan.items() if label in labels]
            if label.startswith("//library/"):
                self.assertEqual(makers, sorted(shares.ALONE), label)
            else:
                self.assertEqual(len(makers), 2, label)
        self.assertTrue(all(len(set(labels)) == len(labels) for labels in plan.values()))
        self.assertEqual([part for part, labels in plan.items() if not labels], [*shares.EARLY])
        # Part 7's own tests need these. It has them only by the order of the two groups. If the table moves them, turn that.
        for name in ("blocks", "deflate"):
            self.assertIn(f"//examples/zlib/{name}:{name}", plan[7])

    def test_makers_come_in_groups_so_that_few_archives_have_all(self):
        self.assertEqual(sum(map(len, shares.table())), len(shares.costs()), "a crate in two groups")
        for parts in (12, 17, 18, 40):
            groups = Counter(tuple(labels) for labels in shares.plan(shares.table(), parts).values() if labels)
            self.assertTrue(all(count >= 2 for count in groups.values()), groups)
            self.assertEqual(sum(groups.values()), parts - len(shares.EARLY))
            found = Counter(label for labels in groups for label in labels)
            self.assertEqual(found.keys(), shares.costs().keys())
            self.assertEqual({count for label, count in found.items() if not label.startswith("//library/")}, {1})

    def test_a_group_with_a_crate_of_the_library_goes_to_those_that_prove_it_all(self):
        groups = [{"//library/std:std": 5, "//d:d": 9}, {"//a:a": 8}, {"//library/core:core": 7, "//c:c": 2}, {"//b:b": 1}]
        found = {part: " ".join(label.rpartition(":")[2] for label in its) for part, its in shares.plan(groups, 17).items()}
        self.assertEqual([found[part] for part in shares.ALONE], ["c core std", "d core std"] * 2)
        others = [part for part in found if part not in shares.ALONE and part not in shares.EARLY]
        self.assertEqual([found[part] for part in others], ["a", "b"] * 6)
        self.assertEqual({part for part, its in shares.plan(groups[1:2], 17).items() if its}, set(others))

    def test_the_order_of_the_table_changes_nothing(self):
        groups = shares.table()
        for parts in (12, 17):
            turned = [dict(reversed(group.items())) for group in reversed(groups)]
            self.assertEqual(shares.plan(groups, parts), shares.plan(turned, parts))

    def test_the_parts_alone_are_those_whose_tests_need_module_files(self):
        """tests.py has the one list of them, and refuses to run such a test beside steps that came from another part."""
        self.assertIs(shares.ALONE, shares.tests.VARIANTS_PARTS)
        text = (ROOT / "tools/ci/tests.py").read_text(encoding="utf-8")
        self.assertIn('(RATTLE / "build/run-steps").exists()', text.partition("NEED_MODULES.isdisjoint(targets)")[2])

    def test_the_table_names_crates_that_exist(self):
        for label, seconds in shares.costs().items():
            package, _, name = label.removeprefix("//").partition(":")
            text = (ROOT / "rattle" / package / "BUILD.bazel").read_text(encoding="utf-8")
            self.assertIn(f'"{name.partition(".")[0]}"', text, label)
            self.assertGreater(seconds, 0)

    def test_no_part_has_much_more_than_its_share(self):
        """The contracts below a share count too, which the table doesn't say. So the theorems alone are less even."""
        costs = shares.costs()
        loads = [sum(costs[label] for label in labels) for labels in shares.plan(shares.table(), 17).values() if labels]
        self.assertLess(max(loads), max(1.3 * sum(loads) / len(loads), 1.01 * max(costs.values())))


class Allowed(Case):
    def output(self, **answer):
        with mock.patch.object(library, "last_disagreement", **answer):
            shares.allowed()
        return Path("outputs").read_text() if Path("outputs").exists() else ""

    def test_a_notice_or_no_answer_stops_sharing(self):
        self.assertEqual(self.output(return_value="2026-12-31T00:00:00Z"), "")
        self.assertEqual(self.output(side_effect=OSError("no list")), "")
        self.assertEqual(self.output(return_value=""), "sharing=yes\n")


class Prove(Case):
    def prove(self, status, found=(CRATE,), labels=(CRATE,)):
        with (
            mock.patch.object(shares.tests, "query", return_value=list(found)),
            mock.patch.object(shares, "mine", return_value=list(labels)),
            mock.patch.object(shares.subprocess, "run", return_value=mock.Mock(returncode=status)) as ran,
        ):
            shares.prove("3", "17")
        self.command = ran.call_args.args[0]
        return json.loads(Path("share-3.json").read_text())

    def test_what_bazel_ended_with_is_kept_for_the_report(self):
        self.assertEqual(self.prove(0), {"labels": [CRATE], "status": 0, "early": []})
        self.assertIn("--define=checked=run", self.command)
        self.assertEqual(self.command[-2:], ["--output_groups=crate_theorem", CRATE])
        self.assertEqual(self.prove(1), {"labels": [CRATE], "status": 1, "early": []})
        self.assertIn("This job will be red", self.said.getvalue())

    def test_it_notes_what_was_made_before_any_test_ran(self):
        made = [self.record(), self.record(OTHER_STEP, configuration="k8-fastbuild")]
        self.begin("library/std/std.theorem")
        self.record("library/heap/heap.theorem", taken=True)
        self.assertEqual(self.prove(0)["early"], made)

    def test_its_steps_have_the_keys_of_the_tests_steps(self):
        """Both commands of a part ask for the times, or a part would prove its share again."""
        for asked in ("on", ""):
            with mock.patch.dict(os.environ, PROOF_TIMES=asked):
                self.prove(0)
            self.assertEqual("--define=proof_times=on" in self.command, asked == "on")
            self.assertEqual(self.command[-2:], ["--output_groups=crate_theorem", CRATE])

    def test_a_crate_that_is_gone_leaves_no_note(self):
        """If this part left it out without a word, it would have one early maker and nobody would notice."""
        with self.assertRaisesRegex(ValueError, "no target any more, so correct the table of shares: //gone:gone$"):
            self.prove(0, labels=("//gone:gone", CRATE))
        self.assertFalse(Path("share-3.json").exists(), "the report is red without it")

    def test_one_part_builds_what_lets_nothing_run_beside_it_and_proves_nothing(self):
        [part] = shares.EARLY
        self.assertEqual(shares.mine(part, 17), [])
        for status in (0, 1):
            with mock.patch.object(shares.subprocess, "run", return_value=mock.Mock(returncode=status)) as ran:
                shares.prove(str(part), "17")
            command = ran.call_args.args[0]
            names = ("large_code_test", "large_code.baseline_test", "large_code_optimized_test")
            self.assertEqual(command[-3:], [f"//tests/config:{name}" for name in names])
            self.assertIn(shares.MODE, command)
            self.assertFalse([word for word in command if word.startswith("--output_groups")])
            share = json.loads(Path(f"share-{part}.json").read_text())
            self.assertEqual(share, {"labels": [], "status": status, "early": []})
            self.assertEqual(bool(shares.lacking(share, {}, {}, {})), bool(status))
        text = (ROOT / "rattle" / shares.tests.LONELY.removeprefix("//") / "BUILD.bazel").read_text(encoding="utf-8")
        for name in ('"large_code"', '("_optimized", True)'):
            self.assertIn(name, text)

    def test_a_query_that_failed_leaves_no_note(self):
        Path("share-3.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "no target any more"):
            self.prove(0, found=())
        with (
            self.assertRaises(subprocess.CalledProcessError),
            mock.patch.object(shares, "mine", return_value=[CRATE]),
            mock.patch.object(shares.tests.subprocess, "run", side_effect=subprocess.CalledProcessError(3, "query")),
        ):
            shares.prove("3", "17")
        self.assertFalse(Path("share-3.json").exists(), "the report is red without it")


class Give(Case):
    def test_only_the_share_is_given_with_its_hashes(self):
        self.record()
        self.record("compiler/types/types.contracts", OTHER)
        with mock.patch.object(shares, "mine", return_value=[CRATE]):
            shares.give("3", "17")
        given = json.loads((self.rattle / shares.GIVEN / "given.json").read_text())
        self.assertEqual(given, {STEP: [KEY, sha(b"proof"), 5]})
        self.assertEqual((self.rattle / shares.GIVEN / STEP / f"{KEY}.tar").read_bytes(), b"proof")
        self.assertEqual(Path("outputs").read_text(), "given=1\n")

    def test_a_part_that_takes_nothing_proves_the_library_gives_it_and_answers_for_it(self):
        core, part = "//library/core:core", shares.ALONE[0]
        self.record(OTHER_STEP)
        with (
            mock.patch.object(shares, "table", return_value=[{core: 7}, {CRATE: 100}]),
            mock.patch.object(shares.tests, "query", return_value=[core]),
            mock.patch.object(shares.subprocess, "run", return_value=mock.Mock(returncode=0)) as ran,
            mock.patch.object(shares, "needed", return_value={core}),
            mock.patch.object(shares, "collect") as collect,
        ):
            shares.prove(str(part), "17")
            shares.give(str(part), "17")
            shares.take("1", "17")
        self.assertEqual(ran.call_args.args[0][-2:], ["--output_groups=crate_theorem", core])
        self.assertEqual([*json.loads((self.rattle / shares.GIVEN / "given.json").read_text())], [OTHER_STEP])
        share = json.loads(Path(f"share-{part}.json").read_text())
        self.assertEqual(shares.lacking(share, {}, {}, {}), ["it didn't make library/core/core.theorem of its share"])
        self.assertEqual(collect.call_args.args[:2], ({core}, {core: {*shares.ALONE}}))  # whom the others ask for it

    def test_a_step_that_did_not_end_keeps_no_other_back(self):
        """Else one wrong proof would have all parts make everything themselves."""
        self.record()
        self.begin(OTHER_STEP)
        with mock.patch.object(shares, "pack", wraps=shares.pack) as pack:
            pack("Part 3", {STEP, OTHER_STEP})
        self.assertEqual([*json.loads((self.rattle / shares.GIVEN / "given.json").read_text())], [STEP])
        self.assertIn(f"Part 3 doesn't give {OTHER_STEP}, which didn't end.", self.said.getvalue())

    def test_a_step_that_was_taken_or_made_twice_is_never_given(self):
        for why in ("taken", "twice"):
            with self.subTest(why), tempfile.TemporaryDirectory() as folder:
                rattle = Path(folder)
                with mock.patch.object(shares, "RATTLE", rattle), mock.patch.object(self, "rattle", rattle):
                    self.record(taken=why == "taken")
                    if why == "twice":
                        self.record(configuration="k8-fastbuild")
                    with mock.patch.object(shares, "mine", return_value=[CRATE]), self.assertRaisesRegex(ValueError, "once"):
                        shares.give("3", "17")

    def test_a_file_that_changed_after_its_step_or_is_gone_is_never_given(self):
        self.record()
        file = self.rattle / "bazel-out/k8-opt/bin" / f"{STEP}.record" / f"{KEY}.tar"
        file.write_bytes(b"other")
        for wrong in (ValueError, FileNotFoundError):
            with mock.patch.object(shares, "mine", return_value=[CRATE]), self.assertRaises(wrong):
                shares.give("3", "17")
            shutil.rmtree(self.rattle / shares.GIVEN)
            file.unlink(missing_ok=True)


class Take(Case):
    def zip(self, given=None, files=None):
        given = {STEP: [KEY, sha(b"proof"), 5]} if given is None else given
        files = {f"{STEP}/{KEY}.tar": b"proof"} if files is None else files
        with zipfile.ZipFile("made.zip", "w") as archive:
            archive.writestr("given.json", json.dumps(given))
            for name, data in files.items():
                archive.writestr(name, data)
        return Path("made.zip")

    def take(self, items=None, going=(2, 3), most=600, own=(), refusals=0):
        """Part 1 needs the crate, and parts 2 and 3 have it in their share."""
        zipped = Path("made.zip").read_bytes() if Path("made.zip").exists() else b""
        item = {"name": "steps-2", "id": 5, "workflow_run": {"id": 7, "head_branch": "work"}, "created_at": "2026-12-31"}
        item |= {"size_in_bytes": len(zipped) or 1, "digest": "sha256:" + "0" * 64}
        items = [item] if items is None else [item | each for each in items]
        clock = iter(range(0, 100000, 20))

        def download(_, path, seconds):
            self.assertGreaterEqual(seconds, shares.ENOUGH)
            path.write_bytes(zipped)

        with (
            mock.patch.object(shares, "needed", return_value={CRATE}),
            mock.patch.object(shares, "plan", return_value={1: list(own), 2: [CRATE], 3: [CRATE]}),
            mock.patch.object(shares, "running", return_value=dict.fromkeys(going, 0)),
            mock.patch.object(shares, "costs", return_value={CRATE: 10**5}),  # so it is worth any wait
            mock.patch.object(shares.time, "monotonic", side_effect=lambda: next(clock)),
            mock.patch.object(earlier, "listing", side_effect=[OSError("refused")] * refusals + [items] * 99) as looks,
            mock.patch.object(target_proofs, "download", side_effect=download) as downloaded,
        ):
            shares.take("1", "3", most)
        self.downloads, self.looks = downloaded.call_count, looks.call_count
        root = self.rattle / shares.TAKEN
        return sorted(str(file.relative_to(root)) for file in root.rglob("*") if file.is_file())

    def test_a_step_goes_into_a_folder_of_its_own(self):
        self.zip()
        self.assertEqual(self.take(), [f"{STEP}/{KEY}.tar"])
        shares.time.sleep.assert_not_called()  # all has arrived, so there is nothing to wait for

    def test_nothing_is_put_beside_a_step_that_this_part_made(self):
        self.zip()
        self.record()
        self.assertEqual(self.take(), [])

    def test_damage_leaves_the_step_to_be_made_here(self):
        good = f"{STEP}/{KEY}.tar"
        cases = {
            "other bytes": ({STEP: [KEY, sha(b"proof"), 5]}, {good: b"wrong"}),
            "too long": ({STEP: [KEY, sha(b"proof"), 5]}, {good: b"proofs"}),
            "too short": ({STEP: [KEY, sha(b"proof"), 5]}, {good: b"pro"}),
            "another key": ({STEP: [OTHER, sha(b"proof"), 5]}, {good: b"proof"}),
            "a file more": ({STEP: [KEY, sha(b"proof"), 5]}, {good: b"proof", "more": b"x"}),
            "a file less": ({STEP: [KEY, sha(b"proof"), 5]}, {}),
            "a path that leaves": ({"../../x.theorem": [KEY, sha(b"proof"), 5]}, {f"../../x.theorem/{KEY}.tar": b"proof"}),
            "a verdict": ({"compiler/x/x.verdict": [KEY, sha(b"proof"), 5]}, {f"compiler/x/x.verdict/{KEY}.tar": b"proof"}),
        }
        for why, (given, files) in cases.items():
            with self.subTest(why):
                self.zip(given, files)
                self.assertEqual(self.take(), [])
                shutil.rmtree(self.rattle / shares.TAKEN)

    def test_an_artifact_of_another_run_isnt_downloaded(self):
        self.zip()
        another = {"workflow_run": {"id": 8, "head_branch": "work"}}
        for other in (another, {"size_in_bytes": shares.MOST_BYTES + 1}, {"digest": "none"}):
            with self.subTest(other):
                self.assertEqual(self.take([other]), [])
                self.assertEqual(self.downloads, 0)
                shutil.rmtree(self.rattle / shares.TAKEN)

    def test_the_second_maker_is_asked_if_the_first_ones_file_is_damaged(self):
        self.zip()
        good = Path("made.zip").read_bytes()
        items = [{"name": f"steps-{part}", "id": part, "size_in_bytes": len(good)} for part in (2, 3)]
        real, seen = shares.unpack, []

        def unpack(path, *args):
            seen.append(path)
            if len(seen) == 1:
                raise ValueError("damaged")
            return real(path, *args)

        with mock.patch.object(shares, "unpack", side_effect=unpack):
            self.assertEqual(self.take(items), [f"{STEP}/{KEY}.tar"])
        self.assertEqual(len(seen), 2)

    def test_one_copy_is_enough(self):
        self.zip()
        self.assertEqual(self.take([{"name": "steps-2"}, {"name": "steps-3", "id": 6}]), [f"{STEP}/{KEY}.tar"])
        self.assertEqual(self.downloads, 1)

    def test_a_step_of_its_own_share_is_never_taken(self):
        self.zip()
        self.assertEqual(self.take(own=[CRATE]), [])
        self.assertEqual(self.downloads, 0)

    def test_a_part_that_proves_the_library_alone_takes_nothing(self):
        with mock.patch.object(shares, "needed") as needed:
            for part in shares.ALONE:
                shares.take(str(part), "17")
        needed.assert_not_called()
        self.assertFalse((self.rattle / shares.TAKEN).exists())

    def test_nobody_waits_for_a_job_that_hasnt_begun_or_has_nothing_more_to_give(self):
        self.assertEqual(self.take([], going=(), most=10**9), [])
        self.assertIn("took 0 of the 1 crates", self.said.getvalue())
        self.assertEqual(self.looks, 2, "an archive may be missing from the first list")

    def test_waiting_ends_after_a_while(self):
        self.assertEqual(self.take([], most=200), [])
        self.assertIn("took 0 of the 1 crates", self.said.getvalue())

    def test_too_little_time_for_a_download_starts_none(self):
        """Then this part makes the steps itself. Making them takes as long as ever, whereas the download may never end."""
        self.zip()
        self.assertEqual(self.take(most=shares.ENOUGH + 30), [])
        self.assertEqual((self.downloads, self.looks), (0, 1), "the list came, but too late")
        shutil.rmtree(self.rattle / shares.TAKEN)
        self.assertEqual(self.take(most=shares.ENOUGH), [])
        self.assertEqual((self.downloads, self.looks), (0, 0))

    def test_one_deadline_covers_looking_pausing_and_loading(self):
        """Each takes as long as it may here, and both makers' files are damaged. So it would try four times."""
        now, seen = [0.0], []

        def pass_by(seconds):
            now[0] += seconds

        def download(item, path, seconds):
            seen.append(seconds)
            pass_by(min(seconds, target_proofs.DOWNLOAD_SECONDS))
            raise subprocess.TimeoutExpired("gh", seconds)

        items = [{"name": f"steps-{part}", "workflow_run": {"id": 7}} for part in (2, 3)]
        for most in (100, 1000, 1800, 4000):
            now[0], seen[:] = 0.0, []
            with (
                mock.patch.object(shares.time, "monotonic", side_effect=lambda: now[0]),
                mock.patch.object(shares.time, "sleep", side_effect=pass_by),
                mock.patch.object(shares, "running", return_value={2: 0, 3: 0}),
                mock.patch.object(shares, "costs", return_value={CRATE: 10**5}),
                mock.patch.object(earlier, "listing", side_effect=lambda *_: pass_by(5) or items),
                mock.patch.object(library, "usable", return_value=True),
                mock.patch.object(target_proofs, "download", side_effect=download),
            ):
                shares.collect({CRATE}, {CRATE: {2, 3}}, Path("steps"), most)
            self.assertLessEqual(now[0], most)
            self.assertGreaterEqual(min(seen), shares.ENOUGH)
            self.assertLessEqual(len(seen), 4)

    def test_a_copy_that_was_stopped_halfway_leaves_nothing(self):
        """The job's limit ends this command with a signal, which may come while a file is written."""
        self.zip()
        with (
            mock.patch.object(target_proofs, "transfer", side_effect=KeyboardInterrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.take()
        self.assertEqual([file for file in (self.rattle / shares.TAKEN).rglob("*") if file.is_file()], [])

    def test_a_download_that_fails_is_tried_once_more(self):
        self.zip()
        with mock.patch.object(shares, "unpack", side_effect=ValueError("damaged")) as unpack:
            self.assertEqual(self.take(going=(2,), most=10**9), [])
        self.assertEqual(unpack.call_count, 2)

    def test_github_may_refuse_its_lists_twice(self):
        self.zip()
        self.assertEqual(self.take(refusals=2), [f"{STEP}/{KEY}.tar"])
        shutil.rmtree(self.rattle / shares.TAKEN)
        self.assertEqual(self.take(refusals=3, most=10**9), [])

    def test_what_has_arrived_stays_if_the_time_runs_out(self):
        self.zip()
        with (
            mock.patch.object(shares.time, "sleep", side_effect=KeyboardInterrupt),
            mock.patch.object(shares, "arrived", return_value=False),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.take()
        self.assertTrue((self.rattle / shares.TAKEN / STEP / f"{KEY}.tar").is_file())

    def test_a_branch_of_a_select_that_no_part_asks_for_is_no_need(self):
        graph = {
            "//t:t_test": ["//a:made", "//t:data", shares.BEFORE_PROOFS],
            "//a:a": [CRATE, "//d:d"],
            shares.BEFORE_PROOFS: ["//b:b"],
        }
        groups = [{CRATE: 1, "//b:b": 1}, {"//c:c": 1, "//d:d": 1}]
        lines = [
            {"type": "RULE", "rule": {"name": name, "ruleInput": inputs}}
            for name, inputs in (graph | {CRATE: [], "//d:d": []}).items()
        ]
        lines.insert(0, {"type": "SOURCE_FILE", "sourceFile": {"name": "//t:data"}})
        lines.insert(2, {"type": "GENERATED_FILE", "generatedFile": {"name": "//a:made", "generatingRule": "//a:a"}})
        with (
            mock.patch.object(shares.tests, "query", return_value=[*map(json.dumps, lines)]),
            mock.patch.object(shares.tests, "labels_of", return_value=["//t:t_test"]),
            mock.patch.object(shares, "table", return_value=groups),
        ):
            self.assertEqual(shares.needed(1, 17), {CRATE, "//d:d"})

    def test_who_may_still_hand_something_over(self):
        def job(name, status="in_progress", handed="queued"):
            steps = [{"name": shares.HANDING, "status": handed}]
            return {"name": name, "status": status, "started_at": "1970-01-01T00:01:00Z", "steps": steps}

        jobs = [job("test (1)"), job("test (2)", handed="completed"), job("test (3)", "queued"), job("test (4)", "completed")]
        jobs += [job("arm64 (5)"), {"name": "test (16)", "status": "in_progress", "started_at": "1970-01-01T00:02:00Z"}]
        with mock.patch.object(earlier, "listing", return_value=jobs), mock.patch.object(shares.time, "time", return_value=300):
            self.assertEqual(shares.running({f"test ({part})": part for part in range(1, 18)}), {1: 240, 16: 180})
            self.assertEqual(shares.running({"test (1)": "one", "test (2)": "two"}, "another step"), {"one": 240, "two": 240})


class Waiting(Case):
    """How long part 1 waits for parts 2 to 5, on a clock of its own. It counts minutes from when part 1 begins to wait."""

    def job(self, began, handed=None, ended=None):
        """When a machine took the job, when it has handed over, and when GitHub says that it has ended."""
        return began, handed, ended

    def wait(self, jobs, crates):
        """`crates` has the minutes that part 1 needs for each crate, and its makers. Returns the minutes and what it took."""
        now, start = [0], 1_000_000_000  # seconds
        makers = {label: set(its) for label, (_, its) in crates.items()}
        there, self.looks = set(), 0

        def reached(minute):
            return minute is not None and now[0] >= minute * 60

        def listing(path, kind):
            if kind == "artifacts":
                handed = [part for part, (_, handed, _) in jobs.items() if reached(handed)]
                return [{"name": f"steps-{part}", "workflow_run": {"id": 7}, "part": part} for part in handed]
            self.looks += 1
            found = []
            for part, (began, handed, ended) in jobs.items():
                status = "completed" if reached(ended) else "in_progress" if reached(began) else "queued"
                step = {"name": shares.HANDING, "status": "completed" if reached(handed) else "queued"}
                since = datetime.fromtimestamp(start + (began if reached(began) else 0) * 60, UTC)
                found.append({"name": f"test ({part})", "status": status, "started_at": since.isoformat(), "steps": [step]})
            return found

        def download(item, *_):
            there.update(label for label, its in makers.items() if item["part"] in its)

        with (
            mock.patch.object(shares, "costs", return_value={label: minutes * 60 * 4 for label, (minutes, _) in crates.items()}),
            mock.patch.object(shares.os, "cpu_count", return_value=4),
            mock.patch.object(shares.time, "time", side_effect=lambda: start + now[0]),
            mock.patch.object(shares.time, "monotonic", side_effect=lambda: now[0]),
            mock.patch.object(shares.time, "sleep", side_effect=lambda seconds: now.__setitem__(0, now[0] + seconds)),
            mock.patch.object(earlier, "listing", side_effect=listing),
            mock.patch.object(library, "usable", return_value=True),
            mock.patch.object(target_proofs, "download", side_effect=download),
            mock.patch.object(shares, "unpack"),
            mock.patch.object(shares, "arrived", side_effect=lambda _, label: label in there),
        ):
            shares.collect(set(crates), makers, Path("steps"), shares.MOST_WAIT)
        return now[0] / 60, there

    def test_a_maker_that_is_expected_soon(self):
        self.assertEqual(self.wait({2: self.job(-15, 6)}, {"a": (10, [2])}), (6, {"a"}))

    def test_a_maker_that_is_expected_after_this_part_could_have_made_it(self):
        self.assertEqual(self.wait({2: self.job(-5, 6)}, {"a": (10, [2])}), (1, set()))

    def test_small_crates_count_together(self):
        jobs = {2: self.job(-15, 5), 3: self.job(-14, 6)}
        crates = {name: (1, [2 + number % 2]) for number, name in enumerate("abcdefgh")}
        self.assertEqual(self.wait(jobs, crates), (6, set(crates)))
        self.assertEqual(self.wait(jobs, {name: crates[name] for name in "abcd"}), (1, set()))

    def test_what_is_far_off_adds_nothing_to_what_is_near(self):
        jobs = {2: self.job(-15, 5), 3: self.job(0, 20)}
        self.assertEqual(self.wait(jobs, {"a": (1, [2]), "b": (3, [3])}), (1, set()))
        self.assertEqual(self.wait(jobs, {"b": (1, [2]), "a": (5, [3])}), (1, set()), "whatever their names")

    def test_the_maker_that_began_first_counts(self):
        self.assertEqual(self.wait({2: self.job(-1), 3: self.job(-15, 5)}, {"a": (6, [2, 3])}), (5, {"a"}))

    def test_a_maker_that_is_late(self):
        for minutes in (10, 2):
            self.assertEqual(self.wait({2: self.job(-20, 9)}, {"a": (minutes, [2])}), (9, {"a"}))
        self.assertEqual(self.wait({2: self.job(-20, 9)}, {"a": (0.9, [2])}), (1, set()), "a look takes a minute itself")

    def test_a_maker_that_dies(self):
        minutes, taken = self.wait({2: self.job(-10, ended=3)}, {"a": (1000, [2])})
        self.assertEqual((minutes, taken), (4, set()), "one more look after GitHub says so")

    def test_a_maker_that_dies_while_the_other_one_works(self):
        jobs = {2: self.job(-15, ended=2), 3: self.job(-10, 9)}
        self.assertEqual(self.wait(jobs, {"a": (1000, [2, 3])}), (9, {"a"}))
        # It began and died, and a minute later the other one began. One look without hope in between is no reason to leave.
        jobs = {2: self.job(0.5, ended=3), 3: self.job(3.5, 10)}
        self.assertEqual(self.wait(jobs, {"a": (1000, [2, 3])}), (10, {"a"}))

    def test_a_maker_that_never_started(self):
        self.assertEqual(self.wait({2: self.job(10**6)}, {"a": (1000, [2])}), (1, set()))

    def test_a_maker_whose_machine_is_gone(self):
        """GitHub calls its job running for a long time, and then ends it."""
        for given_up, longest in ((7, 8), (None, 19)):
            with self.subTest(given_up=given_up):
                minutes, taken = self.wait({2: self.job(-12, ended=given_up)}, {"a": (1000, [2])})
                self.assertEqual((minutes, taken), (longest, set()))

    def test_makers_that_are_lost_one_after_the_other(self):
        jobs = {2: self.job(-9), 3: self.job(5), 4: self.job(15), 5: self.job(25)}
        minutes, taken = self.wait(jobs, {name: (1000, [part]) for name, part in zip("abcd", jobs)})
        self.assertEqual(taken, set())
        self.assertLessEqual(minutes, shares.MOST_WAIT / 60 + 1)

    def test_no_list_and_no_archive_makes_a_part_wait_longer_than_it_says(self):
        """`take` looks at its clock only between its requests, and each can take minutes. So the step's own limit counts."""
        steps = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        for script, most in (("shares.py", shares.MOST_WAIT), ("arm64_shares.py", arm64_shares.MOST_WAIT)):
            [limit] = re.findall(rf"timeout --signal=INT --kill-after=1m (\d+)m\s+python3 tools/ci/{script} take", steps)
            self.assertEqual(int(limit) * 60, most, script)


class Report(Case):
    def setUp(self):
        super().setUp()
        self.share([CRATE])

    def share(self, labels, status=0, early=()):
        Path("share-3.json").write_text(json.dumps({"labels": labels, "status": status, "early": [*early]}))

    def record(self, *args, late=False, **settings):
        """Before any test ran, unless it is late."""
        number, share = super().record(*args, **settings), json.loads(Path("share-3.json").read_text())
        self.share(share["labels"], share["status"], [*share["early"], *([] if late else [number])])
        return number

    def report(self, tested="success", fault=None):
        if fault:
            with self.assertRaisesRegex(ValueError, fault):
                shares.report("3", tested)
        else:
            shares.report("3", tested)
        return json.loads(Path("steps-3.json").read_text())

    def test_a_step_has_the_hash_of_the_file_that_was_used(self):
        self.record()
        self.record("library/core/core.contracts", OTHER, b"taken", taken=True)
        data = self.report()
        self.assertEqual(data["made"], {STEP: {KEY: sha(b"proof")}})
        self.assertEqual(data["taken"], {"library/core/core.contracts": {OTHER: sha(b"taken")}})
        self.assertTrue(data["whole"])

    def test_two_configurations_have_to_make_the_same_file_with_the_same_key(self):
        self.record()
        self.record(configuration="k8-fastbuild")
        self.assertTrue(self.report()["whole"])
        self.record(OTHER_STEP, configuration="k8-fastbuild")
        self.record(OTHER_STEP, data=b"other")
        data = self.report(fault=f"part 3: two configurations have different files for {OTHER_STEP} with the key {KEY}")
        self.assertFalse(data["whole"])
        self.assertEqual(set(data["made"]), {STEP, OTHER_STEP})
        self.assertEqual({next(iter(data[it][OTHER_STEP].values())) for it in ("made", "differs")}, {sha(b"proof"), sha(b"other")})
        # Every other part has the first of the two files, so only this report can tell the last job.
        for part, first in ((1, data["made"][OTHER_STEP]), (2, data["made"][OTHER_STEP])):
            others = {"part": part, "whole": True, "made": {OTHER_STEP: first}, "taken": {}, "differs": {}, "errors": []}
            others |= {"unended": {}, "late": {}, "files": {UNLISTED: [sha(b"small")]}, "open": []}
            Path(f"steps-{part}.json").write_text(json.dumps(others))
        with self.assertRaisesRegex(ValueError, f"made different files for {OTHER_STEP}"):
            shares.compare(".")
        self.assertIn(OTHER_STEP, Path(f"{library.STOP}.txt").read_text())

    def test_a_step_that_began_and_did_not_end(self):
        """It was refused, died or was stopped. Its receipt tells it from one that never began, and has no record either."""
        self.record()
        self.assertEqual(self.report()["unended"], {})
        self.begin(OTHER_STEP)
        self.begin(OTHER_STEP, OTHER)
        self.begin(OTHER_STEP, OTHER)
        data = self.report("failure", f"part 3: {OTHER_STEP} began with the key {KEY} and didn't end")
        self.assertEqual(data["unended"], {OTHER_STEP: [KEY, OTHER]})
        self.assertEqual(data["open"], [f"bazel-out/k8-opt/bin/{OTHER_STEP}"])
        self.assertEqual(data["errors"], [f"{OTHER_STEP} began with the key {key} and didn't end" for key in (KEY, OTHER, OTHER)])
        self.assertFalse(data["whole"])
        # The step passed at a second attempt. The first answer stands all the same.
        self.begin()
        self.assertEqual(self.report("success", f"part 3: {STEP} began")["unended"][STEP], [KEY])

    def test_a_record_without_a_receipt_is_a_fault(self):
        """The step could have been taken, and then nobody would compare it."""
        self.record()
        for name in ("", f"{KEY}.taken", f"{KEY}.tar"):
            folder = self.rattle / "bazel-out/k8-opt/bin" / f"{OTHER_STEP}.record"
            folder.mkdir(parents=True, exist_ok=True)
            if name:
                (folder / name).touch()
            why = f"{OTHER_STEP}.record/{name} has no receipt" if name else f"expected one file in .*{OTHER_STEP}.record, not 0"
            self.assertFalse(self.report("success", f"part 3: .*{why}|part 3: {why}")["whole"])
            shutil.rmtree(folder)
        self.assertTrue(self.report()["whole"])

    def test_a_record_that_is_gone_or_has_another_file_is_a_fault(self):
        """What its step made is compared all the same, and so are all other steps."""
        self.record()
        self.record(OTHER_STEP, OTHER, b"taken", taken=True)
        folder = self.rattle / "bazel-out/k8-opt/bin" / f"{STEP}.record"
        (folder / f"{KEY}.tar").rename(folder / f"{OTHER}.tar")
        data = self.report("success", f"part 3: the record {KEY}.tar of bazel-out/k8-opt/bin/{STEP} is gone")
        self.assertIn(f"{OTHER}.tar has no receipt", data["errors"][1])
        shutil.rmtree(folder)
        again = self.report("success", "part 3: the record")
        self.assertEqual(len(again["errors"]), 1)
        (self.rattle / "bazel-out/k8-opt/bin" / f"{OTHER_STEP}.record" / f"{OTHER}.taken").unlink()
        last = self.report("success", "part 3: the record")
        self.assertIn(f"the record {OTHER}.taken of bazel-out/k8-opt/bin/{OTHER_STEP} is gone", last["errors"])
        for it in (data, again, last):
            self.assertEqual((it["made"], it["taken"]), ({STEP: {KEY: sha(b"proof")}}, {OTHER_STEP: {OTHER: sha(b"taken")}}))
            self.assertFalse(it["whole"])

    def test_what_a_file_holds_at_the_end_changes_nothing(self):
        """The receipt has the hash from when the step ended. A file that was changed since then turns up in who took it."""
        self.record()
        self.record(OTHER_STEP, OTHER, b"taken", taken=True)
        first = self.report()
        (self.rattle / "bazel-out/k8-opt/bin" / f"{STEP}.record" / f"{KEY}.tar").write_bytes(b"later")
        (self.rattle / shares.TAKEN / OTHER_STEP / f"{OTHER}.tar").unlink()
        self.assertEqual(self.report(), first)

    def test_two_files_in_a_record_are_a_fault(self):
        self.record()
        (self.rattle / "bazel-out/k8-opt/bin" / f"{STEP}.record" / f"{OTHER}.tar").write_bytes(b"other")
        data = self.report("success", f"part 3: expected one file in .*{STEP}.record, not 2")
        self.assertEqual((data["made"], data["whole"]), ({STEP: {KEY: sha(b"proof")}}, False))

    def test_a_folder_that_cannot_be_read_is_a_fault(self):
        self.record()
        for name in (f"{STEP}.record", "library/access"):
            folder = self.rattle / "bazel-out/k8-opt/bin" / name
            folder.mkdir(parents=True, exist_ok=True)
            real = os.scandir
            listing = os.listdir

            def refuse(reader, path, folder=folder):
                if Path(path).resolve() == folder.resolve():
                    raise PermissionError(13, "no right", str(path))
                return reader(path)

            with (
                mock.patch.object(os, "scandir", side_effect=lambda path, real=real: refuse(real, path)),
                mock.patch.object(os, "listdir", side_effect=lambda path, listing=listing: refuse(listing, path)),
            ):
                data = self.report("success", "part 3: unreadable folder.*no right")
            self.assertEqual(data["made"], {STEP: {KEY: sha(b"proof")}})

    def test_a_step_that_was_packing_when_it_was_stopped(self):
        self.record()
        self.begin(OTHER_STEP)
        (self.rattle / "bazel-out/k8-opt/bin" / f"{OTHER_STEP}.record/packing").write_bytes(b"half")
        self.assertEqual(len(self.report("failure", f"part 3: {OTHER_STEP} began")["errors"]), 1)

    def test_another_configuration_that_ended_is_still_compared(self):
        self.record()
        self.record(OTHER_STEP, configuration="k8-fastbuild")
        self.begin(OTHER_STEP)
        self.assertEqual(self.report("failure", f"{OTHER_STEP} began")["made"][OTHER_STEP], {KEY: sha(b"proof")})

    def test_without_receipts_nobody_can_say_what_began(self):
        self.record()
        shutil.rmtree(self.rattle / kept_proofs.BEGUN)
        self.assertFalse(self.report(fault="part 3: nothing says which steps began")["whole"])

    def test_a_receipt_that_cannot_be_read_hides_no_other(self):
        self.record()
        self.record(OTHER_STEP, OTHER, b"taken", taken=True)
        for name in ("unwhole_.made", "odd"):
            (self.rattle / kept_proofs.BEGUN / name).write_text("half")
            data = self.report(fault=f"part 3: unreadable receipt {name}")
            self.assertEqual((data["taken"], data["whole"]), ({OTHER_STEP: {OTHER: sha(b"taken")}}, False))
            (self.rattle / kept_proofs.BEGUN / name).unlink()

    def test_two_configurations_can_have_different_keys(self):
        self.record()
        self.record(key=OTHER, data=b"other", configuration="k8-fastbuild")
        data = self.report()
        self.assertTrue(data["whole"])
        self.assertEqual(data["made"], {STEP: {KEY: sha(b"proof"), OTHER: sha(b"other")}})

    def test_a_failure_leaves_a_partial_report(self):
        self.record()
        self.assertFalse(self.report("failure")["whole"])
        self.record("library/core/core.contracts", OTHER, b"taken", taken=True)
        forget(self.rattle)
        self.assertFalse(self.report(fault="part 3")["whole"])

    def write(self, name, data=b"proof", folder="library/access", receipt=True):
        """A file of a step without a key, in the folder of its own package."""
        file = self.rattle / "bazel-out/k8-fastbuild/bin" / folder / name
        file.parent.mkdir(parents=True, exist_ok=True)
        (self.rattle / folder).mkdir(parents=True, exist_ok=True)
        (self.rattle / folder / "BUILD.bazel").touch()
        file.write_bytes(data)
        if receipt:
            leave(self.rattle, "made", f"{folder}/{name}", data=data, configuration="k8-fastbuild")
        return str(file.relative_to(self.rattle))

    def test_the_files_of_steps_without_a_key(self):
        self.record()
        kinds = ("contracts", "contracts.below", "contracts.layouts", "contracts.records", "typing", "theorem", "linked-theorem")
        names = [self.write(f"access{tests}.{kind}") for kind in kinds for tests in ("", ".tests")]
        for other in ("access.rti", "access.verdict", "access.theorem.cache/a.theorem", "a_test.runfiles/b.theorem"):
            self.write(other, receipt=False)
        data = self.report()
        self.assertEqual(data["files"], {name: [sha(b"proof")] for name in [*names, f"bazel-out/k8-opt/bin/{STEP}"]})
        self.assertTrue(data["whole"])
        self.assertIn(f"In all its steps made {len(names) + 1} files to compare", self.said.getvalue())

    def test_a_file_without_a_receipt_is_a_fault(self):
        """Nobody would compare it. Its step could have run in a mode that leaves none."""
        self.record()
        for name in ("access.theorem", "access.contracts.below", "whole.linked-theorem"):
            path = self.write(name, receipt=False)
            self.assertEqual(self.report(fault="part 3: .* has no receipt")["errors"], [f"{path} has no receipt"])
            (self.rattle / path).unlink()

    def test_a_link_or_a_copy_elsewhere_is_no_proof_of_its_own(self):
        """tests/made and the release's folder have copies and links of proofs, in folders that are no package."""
        self.record()
        file = self.rattle / self.write("access.theorem")
        for name in ("tests/made/whole/access.theorem", "bazel/release/library/access.theorem", "external/other+/a.theorem"):
            copy = self.rattle / "bazel-out/k8-fastbuild/bin" / name
            copy.parent.mkdir(parents=True)
            shutil.copy(file, copy)
        file.with_name("linked.theorem").symlink_to("access.theorem")
        self.assertTrue(self.report()["whole"])

    def test_a_file_that_is_gone_is_a_fault_and_is_still_compared(self):
        self.record()
        names = [self.write("access.contracts"), self.write("access.theorem")]
        (self.rattle / names[0]).unlink()
        data = self.report(fault=f"part 3: {names[0]} was made and is gone")
        self.assertEqual((data["whole"], data["files"][names[0]]), (False, [sha(b"proof")]))

    def test_a_step_without_a_key_that_did_not_end(self):
        self.record()
        leave(self.rattle, "began", "library/access/access.theorem", configuration="k8-fastbuild")
        data = self.report("failure", "part 3: library/access/access.theorem began with no key and didn't end")
        self.assertEqual((data["open"], data["unended"]), ([UNLISTED], {}))

    def test_what_was_made_only_during_the_tests_is_late(self):
        self.record()
        self.record(OTHER_STEP, late=True)
        self.record("library/std/std.theorem", late=True)
        self.record("library/std/std.theorem", configuration="k8-fastbuild")
        data = self.report()
        self.assertEqual(data["late"], {OTHER_STEP: [KEY]}, "one configuration made the other before the tests")
        self.assertTrue(data["whole"])

    def test_a_share_that_was_made_only_during_the_tests_turns_this_job_red(self):
        self.record(late=True)
        data = self.report(fault=f"part 3: it made {STEP} of its share only after its tests had begun")
        self.assertEqual((data["whole"], data["late"]), (False, {STEP: [KEY]}))

    def test_a_share_that_failed_turns_this_job_red(self):
        self.record()
        self.share([CRATE], status=1)
        self.assertFalse(self.report(fault="Bazel ended with 1")["whole"])

    def test_so_does_a_step_of_the_share_that_wasnt_made_here(self):
        self.assertFalse(self.report(fault="didn't make")["whole"])
        self.record(taken=True)
        self.assertFalse(self.report(fault="of its own share")["whole"])

    def test_so_does_a_share_that_never_ran(self):
        self.record()
        Path("share-3.json").unlink()
        self.assertFalse(self.report(fault="nothing says what its share was")["whole"])


class Workflow(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        self.before, _, rest = self.text.partition("\n  test:\n")
        self.parts, _, self.after = rest.partition("\n  antt:\n")

    def step(self, text, name):
        self.assertEqual(text.count(f"      - name: {name}\n"), 1, name)
        return text.partition(f"      - name: {name}\n")[2].partition("\n      - ")[0]

    def test_only_a_branch_other_than_main_on_githubs_machines(self):
        deciding = self.step(self.before, "Have the test jobs hand each other proofs, unless two differed lately")
        branch = "!inputs.machine && github.run_attempt == 1 && github.ref_type == 'branch' && github.ref_name != 'main'"
        self.assertIn(branch, deciding)
        self.assertIn("shares.py allowed", deciding)
        self.assertNotRegex(self.after.partition("    name: all tests")[0], r"(?<!/arm64_)shares\.py")

    def test_a_run_that_shares_takes_nothing_from_an_earlier_run(self):
        looking = self.step(self.before, "Look for library proofs from a full run of a commit in main")
        self.assertIn("&& !steps.sharing.outputs.sharing", looking)
        self.assertLess(self.before.index("id: sharing\n"), self.before.index("id: shared\n"))
        # So the output `library` is empty, and without it no part takes one.
        self.assertIn(
            "if: ${{ needs.compiler.outputs.library && ", self.step(self.parts, "Take the library to compare with fresh proofs")
        )
        self.assertIn("&& !env.SHARING", self.step(self.parts, "Look for compiler theorems from a full run that reached main"))

    def test_a_part_that_runs_again_proves_its_share_again_but_hands_nothing_over(self):
        self.assertIn("      SHARING: ${{ needs.compiler.outputs.sharing }}\n", self.parts)
        self.assertIn("HANDING: ${{ needs.compiler.outputs.sharing && github.run_attempt == 1 && 'yes' || '' }}", self.parts)
        self.assertIn("if: ${{ env.SHARING }}\n", self.step(self.parts, "Prove this part's share of what several parts need"))
        for name in ("Pack them for the other parts", "Take what this part needs from the others"):
            self.assertIn("if: ${{ env.HANDING }}\n", self.step(self.parts, name))
        self.assertIn("${{ env.SHARING && 'run' ||", self.step(self.parts, "Test"))

    def test_a_part_waits_for_the_others_under_the_names_that_github_gives_them(self):
        """Under another name none would be running. Each part would soon make the rest itself, and the run would be green."""
        # A job without a name of its own has its key and the values of its matrix.
        self.assertNotRegex(self.parts, r"(?m)^    name:")
        [matrix] = re.findall(r"(?m)^      matrix:\n((?: {8}.*\n)+)", self.parts)
        self.assertEqual(re.findall(r"(?m)^ {8}([\w-]+):", matrix), ["part"])
        with (
            mock.patch.dict(os.environ, GITHUB_RUN_ID="7"),
            mock.patch.object(shares, "own_steps", return_value=[]),
            mock.patch.object(shares, "running", side_effect=KeyboardInterrupt) as asked,
            self.assertRaises(KeyboardInterrupt),
        ):
            shares.collect({CRATE}, {CRATE: {4, 12}}, Path("steps"), float("inf"))
        self.assertEqual(asked.call_args.args, ({"test (4)": 4, "test (12)": 12},))

    def test_a_red_part_still_hands_in_its_report(self):
        """Otherwise the last job couldn't tell that a file differs, and would leave no notice."""
        keeping = self.step(self.parts, "Keep the results")
        self.assertTrue(keeping.startswith("        if: always()\n"))
        self.assertIn("\n            steps-${{ matrix.part }}.json\n", keeping)

    def test_every_attempt_reports_and_the_last_job_always_compares(self):
        reporting = self.step(self.parts, "Record which steps this part made and which it took")
        self.assertIn("if: ${{ !cancelled() && env.SHARING && steps.compiler.outcome == 'success' }}", reporting)
        comparing = self.step(self.after, "Require two equal copies made in this run for each step taken")
        self.assertIn("steps.checkout.outcome == 'success' && needs.compiler.outputs.sharing }}", comparing)
        self.assertIn(f"      - name: {shares.HANDING}\n", self.parts)

    def test_no_test_runs_before_the_steps_are_handed_over(self):
        order = [self.parts.index(f"shares.py {word} ") for word in ("prove", "give", "take", "report")]
        self.assertEqual(order, sorted(order))
        self.assertLess(order[1], self.parts.index("name: steps-${{ matrix.part }}"))
        self.assertLess(order[2], self.parts.index("      - name: Test\n"))
        self.assertLess(self.parts.index("      - name: Test\n"), order[3])
        handing = self.parts.partition("name: steps-${{ matrix.part }}")[2].partition("      - name: Take what")[0]
        self.assertNotIn("overwrite", handing)
        self.assertEqual(handing.count("if-no-files-found: error"), 1)

    def test_what_the_steps_read_is_there(self):
        """GitHub gives an empty word for an output or a step that doesn't exist, so a wrong name goes unseen."""
        jobs = dict(
            re.findall(r"(?ms)^  ([a-z0-9-]+):\n(.*?)(?=^  (?:# .*\n  )*[a-z0-9-]+:\n|\Z)", self.text.partition("\njobs:\n")[2])
        )
        self.assertLessEqual({"compiler", "test", "all-tests"}, set(jobs))
        self.assertEqual(jobs["all-tests"].count("needs.compiler.outputs.sharing"), 4)
        gate = (ROOT / ".github/workflows/antt.yml").read_text(encoding="utf-8")
        head, _, its_jobs = gate.partition("\njobs:\n")
        its_jobs = dict(re.findall(r"(?ms)^  ([a-z]+):\n(.*?)(?=^  [a-z]+:\n|\Z)", its_jobs))
        self.assertEqual(set(its_jobs), {"needed", "programs", "checks", "tests"})
        self.assertIn("        value: ${{ jobs.needed.outputs.main }}\n", head)
        self.assertLessEqual({*re.findall(r"\bjobs\.(\w+)\.", head)}, set(its_jobs))
        for known, name, job in ((it, *pair) for it in (jobs, its_jobs) for pair in it.items()):
            for step in re.findall(r"steps\.([a-z_-]+)\.", job):
                self.assertEqual(job.count(f"\n        id: {step}\n"), 1, f"{name}: {step}")
            for other, output in re.findall(r"needs\.([a-z-]+)\.outputs\.(\w+)", job):
                calls = "    uses: ./.github/workflows/antt.yml\n" in known[other]
                outputs = head.partition("    outputs:\n")[2] if calls else known[other].partition("    steps:\n")[0]
                self.assertRegex(outputs, rf"(?m)^      {output}:( |$)", f"{name}: {other}.{output}")
                self.assertRegex(job, rf"(?m)^    needs: .*\b{other}\b", f"{name} reads {other}")
        kept = self.step(self.parts, "Keep the results")
        for name in ("results-N-of-*.json", "part-N.json", "library-N.json", "steps-N.json", "prove-N.json"):
            self.assertIn(f"            {name.replace('N', '${{ matrix.part }}')}\n", kept)
        # A part that could bring a file by a pattern alone could bring another part's.
        self.assertNotRegex(kept, r"\n {12}[a-z-]+\*")
        self.assertIn(
            "steps.shares.outcome == 'failure'", self.step(self.after, "Stop reusing earlier libraries if the comparison failed")
        )


class Wiring(Case):
    """The workflow's own commands, with stand-ins for Bazel and for what measure.py reads of Linux."""

    def line(self, action):
        text = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        [line] = re.findall(rf"run: (.*/shares\.py {action} .*)", text)
        return shlex.split(line.replace("$PARTS", "17").replace("$PART", "3").replace("$TESTED", "success"))

    def test_a_share_that_was_proved_has_a_whole_report(self):
        shutil.copytree(ROOT / "tools/ci", "tools/ci")  # a link would have the script write into this checkout
        Path("bin").mkdir()
        for name, text in (
            ("bazelisk", 'for word; do case $word in --query_file=*) tr -s " +" "\\n" < "${word#*=}" | grep . ;; esac; done'),
            ("timeout", 'while [[ $1 == --* ]]; do shift; done; shift; exec "$@"'),
        ):
            Path("bin", name).write_text(f"#!/usr/bin/env bash\n{text}\n")
            Path("bin", name).chmod(0o755)
        look = {"waited": dict, "used_gib": lambda: 0.0, "disk_gib": lambda: 0.0, "processes": list, "servers": list}
        look["fenced"] = contextlib.contextmanager(lambda _, command: (yield command))
        plan = shares.plan(REAL_TABLE(), 17)[3]
        with (
            mock.patch.multiple(measure, **look),
            mock.patch.object(sys, "argv", self.line("prove")),
            mock.patch.dict(os.environ, PATH=f"{Path('bin').resolve()}:{os.environ['PATH']}"),
            self.assertRaises(SystemExit) as ended,
        ):
            measure.main()
        self.assertFalse(ended.exception.code, self.said.getvalue())
        self.assertEqual(json.loads(Path("share-3.json").read_text()), {"labels": plan, "status": 0, "early": []})
        for label in plan:
            for kind in shares.KINDS:
                self.record(f"{shares.steps_of(label)}.{kind}")
        early = [it.id for it in receipts.read(self.rattle)[0] if it.what == "made"]  # the stand-in for Bazel made nothing
        Path("share-3.json").write_text(json.dumps({"labels": plan, "status": 0, "early": early}))
        _, action, *arguments = self.line("report")[1:]
        with mock.patch.object(shares, "table", REAL_TABLE):
            shares.main(action, *arguments)
        report = json.loads(Path("steps-3.json").read_text())
        self.assertTrue(report["whole"], report["errors"])
        self.assertEqual(len(report["made"]), 3 * len(plan))

    def commands(self, part):
        """What Bazel is asked for this part's share and for its tests, by the workflow's own lines and variables."""
        text = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        parts = text.partition("\n  test:\n")[2].partition("\n  antt:\n")[0]
        test = parts.partition("      - name: Test\n")[2].partition("\n      - ")[0].partition("        run: |\n")[2]
        said = "sudo() { :; }\nmeasure() { printf '%s\\n' \"$@\"; }\n" + test.replace("tools/ci/measure.py", "measure")
        variables = {"PATH": os.environ["PATH"], "PART": str(part), "PARTS": "17", "CHECKED": "run", "THEOREMS": "false"}
        ran = subprocess.run(["bash", "-euc", said], env=variables, capture_output=True, text=True, check=True).stdout.split()
        self.assertEqual(ran[:4], [f"part-{part}", "tools/ci/tests.py", str(part), "17"])
        tests, ready = shares.tests, mock.Mock(return_value=mock.Mock(returncode=0))
        labels = tests.NEED_MODULES if part in shares.ALONE else {"//a:a_test"}
        known = {*tests.COMPILERS, *tests.LONG, *tests.NEED_MODULES, *labels}
        rules = {it: {"name": it, "ruleClass": "sh_test", "attribute": []} for it in known}
        settings = {"RATTLE": self.rattle, "features": set, "all_targets": lambda _: rules, "users": lambda _: {}}
        settings |= {"group_of": lambda *_, **__: labels, "query": lambda *_, **__: shares.mine(part, 17)}
        with (
            mock.patch.object(shares, "table", REAL_TABLE),
            mock.patch.multiple(tests, **settings),
            mock.patch.object(shares.subprocess, "run", ready),
        ):
            shares.main("prove", str(part), "17")
            share = [call.args[0] for call in ready.call_args_list if "build" in call.args[0]]
            ready.reset_mock()
            tests.main(*ran[2:])
        [tested] = [call.args[0] for call in ready.call_args_list if "test" in call.args[0]]
        return share, tested

    def test_all_parts_ask_for_the_same_settings_as_whoever_hands_them_a_step(self):
        """A setting of only one side gives a step another key. Then nobody finds it, and each part proves it again."""
        crates = f"--define=shared={','.join(sorted(label for group in REAL_TABLE() for label in group))}"
        marks = (self.rattle / kept_proofs.BEGUN).resolve()
        for asked, more in (("on", ["--define=proof_times=on"]), ("", [])):
            for part in range(1, 18):
                with self.subTest(asked=asked, part=part), mock.patch.dict(os.environ, PROOF_TIMES=asked):
                    share, tested = self.commands(part)
                    self.assertEqual(len(share), 1)
                    for command in (*share, tested):
                        settings = {shares.MODE, crates, f"--define=begun={marks}", *more}
                        self.assertEqual({it for it in command if "define" in it}, settings)
                        self.assertIn(f"--sandbox_writable_path={marks}", command)
        # The variable is the whole job's, whichever attempt it is, and measure.py's sudo passes it on.
        text = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        parts = text.partition("\n  test:\n")[2].partition("\n  antt:\n")[0]
        self.assertEqual(parts.count("PROOF_TIMES"), 1)
        self.assertIn("\n    env:\n      PROOF_TIMES: ${{ inputs.proof_times }}\n", parts.partition("\n    steps:\n")[0])
        machine = {"memory_kib": lambda: {"MemTotal": 16 * 2**20}, "servers": list, "BOOTED": ROOT}
        with mock.patch.multiple(measure, **machine), measure.fenced("part-1", []) as words:
            self.assertEqual(words[:2], ["sudo", "--preserve-env"])

    def test_a_job_in_each_mode_that_compares_asks_for_marks(self):
        rule = (ROOT / "rattle/bazel/checked.bzl").read_text(encoding="utf-8")
        modes = re.findall(r'"(.*?)"', re.search(r"\n    if mode not in \[(.*)\]:\n        fail\(", rule)[1])
        self.assertCountEqual(modes, [*kept_proofs.COMPARED, "off", "take", "keep"])  # the last three compare nothing
        tests, ran = shares.tests, mock.Mock(return_value=mock.Mock(returncode=0))
        rules = {
            it: {"name": it, "ruleClass": "sh_test", "attribute": []} for it in (*tests.COMPILERS, *tests.LONG, *tests.NEED_MODULES)
        }
        settings = {"RATTLE": self.rattle, "features": set, "all_targets": lambda _: rules, "users": lambda _: {}}
        settings["group_of"] = lambda *_, **__: {tests.COMPILERS[0]}
        with mock.patch.multiple(tests, **settings), mock.patch.object(shares.subprocess, "run", ran):
            for mode in modes:
                ran.reset_mock()
                tests.main("1", "17", f"--define=checked={mode}")
                [command] = [call.args[0] for call in ran.call_args_list if "bazelisk" in call.args[0]]
                self.assertEqual(any("begun" in word for word in command), mode in kept_proofs.COMPARED, mode)

    def test_tests_that_need_module_files_never_run_beside_taken_steps(self):
        tests = shares.tests
        rules = {name: {"name": name, "ruleClass": "sh_test", "attribute": []} for name in tests.NEED_MODULES}
        (self.rattle / shares.TAKEN).mkdir(parents=True)
        for name in tests.NEED_MODULES:
            settings = {"RATTLE": self.rattle, "features": set, "all_targets": lambda _: rules, "compilers_below": lambda _: []}
            with mock.patch.multiple(tests, **settings), mock.patch.object(tests.subprocess, "run") as run:
                self.assertIn("took steps from another", tests.main(1, 1, shares.MODE, name))
            run.assert_not_called()


class Compare(Case):
    """Parts 1 and 2 of four make the crate, and parts 3 and 4 take it."""

    def setUp(self):
        super().setUp()
        empty = {"whole": True, "made": {}, "late": {}, "taken": {}, "differs": {}, "unended": {}, "open": [], "errors": []}
        empty["files"] = {UNLISTED: [sha(b"small")]}
        self.reports = {part: json.loads(json.dumps(empty | {"part": part})) for part in (1, 2, 3, 4)}
        for part, name in ((1, "made"), (2, "made"), (3, "taken"), (4, "taken")):
            self.reports[part][name] = {STEP: {KEY: sha(b"proof")}}

    def compare(self):
        with tempfile.TemporaryDirectory() as folder:
            for part, report in self.reports.items():
                Path(folder, f"steps-{part}.json").write_text(json.dumps(report))
            Path(folder, "results-1-of-4.json").write_text("{}")
            shares.compare(folder)

    def refused(self, words, notice=False):
        with self.assertRaisesRegex(ValueError, words):
            self.compare()
        self.assertEqual(Path(f"{library.STOP}.txt").exists(), notice)

    def test_equal_copies_pass(self):
        self.compare()
        self.assertIn("1 steps were taken 2 times", self.said.getvalue())

    def test_a_run_that_shared_nothing_says_so(self):
        self.compare()
        self.assertNotIn("::warning::", self.said.getvalue())
        self.reports[3]["taken"], self.reports[4]["taken"] = {}, {}
        self.compare()
        self.assertIn("::warning::No part of this run took", self.said.getvalue())

    def test_a_difference_ends_the_command_red(self):
        """`main` goes on without `prove`, `give` or `take`, but never without the comparison or a part's report."""
        self.reports[2]["made"][STEP][KEY] = sha(b"other")
        with tempfile.TemporaryDirectory() as folder:
            for part, report in self.reports.items():
                Path(folder, f"steps-{part}.json").write_text(json.dumps(report))
            Path(folder, "results-1-of-4.json").write_text("{}")
            with self.assertRaises(ValueError):
                shares.main("compare", folder)
        Path("share-3.json").write_text(json.dumps({"labels": [], "status": 1}))
        with self.assertRaises(ValueError):
            shares.main("report", "3", "success")

    def test_a_crate_that_fits_the_table_and_is_not_in_it_is_named(self):
        """As the library's would be if they got lost. The times only say where to look, so without them nothing is red."""
        place = "bazel-out/k8-fastbuild/bin/"
        slow, listed, one = (f"{place}{it}.theorem" for it in ("library/core/core", STEP.removesuffix(".theorem"), "a/a"))
        times = {1: {slow: 9.9, listed: 99}, 2: {slow: 30.06, listed: 99, f"{place}a/a.typing": 99}, 3: {slow: 10.0, one: 99}}
        times[4] = {f"/_tmp/scratch/{slow}": 99, one: 9, f"{place}a/a.typing": 99}
        with tempfile.TemporaryDirectory() as folder:
            for part, steps in times.items():
                Path(folder, f"proofs-{part}.json.gz").write_bytes(gzip.compress(json.dumps({"steps": steps}).encode()))
            found = [("library/core/core", [(2, 30.06), (3, 10.0)])]
            self.assertEqual(shares.fitting(folder), found)
            for name, data in (("proofs-5", b"no gzip"), ("proofs-6", gzip.compress(b"{}")), ("proofs-x", b""), ("proofs-7", b"")):
                Path(folder, f"{name}.json.gz").write_bytes(data)
            self.assertEqual(shares.fitting(folder), found)
            with mock.patch.object(shares, "fitting", return_value=found):
                self.compare()
        said = "Two parts or more needed at least 10 s for the theorem of these, but shares.json lacks them: "
        self.assertIn(said + "library/core/core (30 s in part 2, 10 s in part 3)", self.said.getvalue())

    def test_two_makers_that_differ_though_nobody_took_it(self):
        self.reports[3]["taken"] = self.reports[4]["taken"] = {}
        self.reports[2]["made"][STEP][KEY] = sha(b"other")
        self.refused("made different files", notice=True)

    def test_a_maker_that_refuses_what_the_other_one_proved(self):
        self.reports[2] |= {"made": {}, "unended": {STEP: [KEY]}, "whole": False}
        self.refused(f"part 2 began {STEP} and didn't end it, but it was proved with the same key {KEY}", notice=True)
        self.assertRegex(Path(f"{library.STOP}.txt").read_text(), f"began {STEP} .* key {KEY}\n")
        Path(f"{library.STOP}.txt").unlink()
        # Nor does it matter whether the first maker's report got lost, if any part took the step.
        del self.reports[1]
        self.refused("part 2 began", notice=True)
        Path(f"{library.STOP}.txt").unlink()
        self.reports[3]["taken"] = self.reports[4]["taken"] = {}
        self.refused("no whole report")

    def test_a_maker_that_proved_it_only_at_a_second_attempt(self):
        self.reports[2]["unended"] = {STEP: [KEY]}
        self.refused("part 2 began", notice=True)

    def test_each_step_that_did_not_end_is_looked_at(self):
        """One that nobody proved comes first, and with it another key. Otherwise a proof that the commit breaks could hide it."""
        self.reports[2] |= {"unended": {OTHER_STEP: [OTHER], STEP: [OTHER, KEY, "c" * 64]}, "whole": False}
        self.refused(f"part 2 began {STEP}", notice=True)

    def test_a_step_that_nobody_proved_or_that_has_another_key_leaves_no_notice(self):
        """So a proof that this commit breaks stops no other run."""
        self.reports[2] |= {"made": {}, "unended": {STEP: [OTHER]}, "whole": False}
        self.refused("no whole report")
        for part in (1, 2):
            self.reports[part] |= {"made": {}, "unended": {STEP: [KEY]}, "whole": False}
        self.reports[3]["taken"] = self.reports[4]["taken"] = {}
        self.refused("no whole report")

    def test_a_step_that_never_began_leaves_no_notice(self):
        self.reports[2] |= {"made": {}, "whole": False}
        self.refused("no whole report")

    def test_a_report_without_a_word_on_it_is_none(self):
        for name in ("unended", "late", "made", "taken", "differs"):
            whole = self.reports[2][name]
            for wrong in (None, {STEP: ["x"]}, {"x": [KEY]}, {STEP: 1}, {STEP: {KEY: 1}}, [STEP]):
                self.reports[2][name] = wrong
                self.refused("steps-2.json: (no list|invalid)")
            del self.reports[2][name]
            self.refused(f"steps-2.json: no list `{name}`")
            self.reports[2][name] = whole

    def test_what_cannot_be_read_hides_no_difference(self):
        """Neither in the same list nor in another one, whatever comes first."""
        for name, wrong in (("made", {"a/a.theorem": 1}), ("taken", {"a/a.theorem": {"x": 1}}), ("unended", 1), ("files", 1)):
            with self.subTest(name):
                self.setUp()
                self.reports[2][name] = self.reports[2][name] | wrong if isinstance(wrong, dict) else wrong
                self.reports[4]["taken"][STEP][KEY] = sha(b"other")
                self.refused("part 4 took another", notice=True)

    def test_a_maker_with_another_key_is_no_second_copy(self):
        self.reports[2]["made"] = {STEP: {OTHER: sha(b"proof")}}
        self.refused("two parts have to make with this key before their tests, not 1")

    def test_a_maker_that_made_it_only_during_its_tests_is_no_second_copy(self):
        self.reports[2]["late"] = {STEP: [KEY]}
        self.refused("two parts have to make with this key before their tests, not 1")
        # Another part that came late doesn't make up for it, but what it made is compared.
        self.reports[3] |= {"made": {STEP: {KEY: sha(b"proof")}}, "taken": {}, "late": {STEP: [KEY]}}
        self.refused("two parts have to make with this key before their tests, not 1")
        self.reports[3]["made"][STEP][KEY] = sha(b"other")
        self.refused("made different files", notice=True)

    def test_only_the_last_part_left_no_report(self):
        del self.reports[4]
        self.refused("not of 1 to 4")

    def test_a_report_under_another_name_hides_no_difference(self):
        self.reports["more"] = self.reports[4] | {"part": 5}
        self.refused("another part's report")
        self.reports[3]["taken"][STEP][KEY] = sha(b"other")
        self.refused("took another", notice=True)

    def test_two_makers_that_differ(self):
        self.reports[2]["made"][STEP][KEY] = sha(b"other")
        self.refused("made different files", notice=True)

    def test_a_step_without_a_key_that_differs(self):
        self.compare()
        self.assertIn("1 files of proof steps were made by two parts or more", self.said.getvalue())
        self.reports[3]["files"][UNLISTED] = [sha(b"other")]
        self.refused(f"parts 1 and 3 made different files for {UNLISTED}", notice=True)
        self.assertRegex(Path(f"{library.STOP}.txt").read_text(), f"^parts 1 and 3 .*{UNLISTED}\n$")
        # As with the steps that have a key, it counts even if a report is partial or missing.
        Path(f"{library.STOP}.txt").unlink()
        self.reports[3] |= {"whole": False, "errors": ["a test failed"]}
        del self.reports[1]
        self.refused("parts 2 and 3 made different files", notice=True)

    def test_a_step_without_a_key_that_only_one_part_made(self):
        self.reports[3]["files"][UNLISTED.replace("access", "heap")] = [sha(b"x")]
        self.compare()

    def test_a_part_that_made_two_different_files(self):
        """Should a step have run twice, its second file must not take the place of the first."""
        self.reports[3]["files"][UNLISTED] = [sha(b"small"), sha(b"other")]
        self.refused("parts 1 and 3 made different files", notice=True)
        Path(f"{library.STOP}.txt").unlink()
        self.reports[1]["files"] = {UNLISTED.replace("access", "heap"): [sha(b"a"), sha(b"b")]}
        self.refused("part 1 made two different files", notice=True)

    def test_a_step_without_a_key_that_another_part_did_not_end(self):
        """It was refused there, died or was stopped, and nothing else says so."""
        self.reports[3] |= {"files": {"bazel-out/k8-opt/bin/a/a.typing": [sha(b"")]}, "open": [UNLISTED], "whole": False}
        self.refused(f"part 3 began {UNLISTED} and didn't end it, but part 1 made it", notice=True)
        Path(f"{library.STOP}.txt").unlink()
        self.reports[3]["open"] = ["bazel-out/k8-opt/bin/b/b.typing"]  # which nobody else has
        self.refused("no whole report")
        for wrong in (None, 1, [1]):
            self.reports[3] |= {"open": wrong, "whole": True}
            self.refused("part 3 doesn't say which steps began and didn't end")

    def test_the_notice_keeps_what_another_comparison_wrote(self):
        Path(f"{library.STOP}.txt").write_text("the library's\n")
        self.reports[3]["files"][UNLISTED] = [sha(b"other")]
        self.refused("parts 1 and 3", notice=True)
        self.assertRegex(Path(f"{library.STOP}.txt").read_text(), "^the library's\nparts 1 and 3 .*\n$")

    def test_reports_that_leave_nothing_to_compare(self):
        """Every part makes some of these. Without this the comparison could stop without a word."""
        self.reports[3]["files"] = {}
        self.refused("part 3 has no whole list of the files that it made")
        for part in (1, 2, 3, 4):
            self.reports[part]["files"] = {f"bazel-out/k8-opt/bin/a/{part}.typing": [sha(b"small")]}
        self.refused("no two parts made the same file")

    def test_a_report_without_these_files_is_not_whole(self):
        digest = sha(b"small")
        for wrong in (None, [UNLISTED], {UNLISTED: None}, {UNLISTED: digest}, {UNLISTED: []}, {UNLISTED: ["x"]}, {"x": [digest]}):
            self.reports[2]["files"] = wrong
            self.refused("part 2 has no whole list of the files that it made")
        for wrong in ("/" + UNLISTED, "bazel-out/k8-opt/bin"):
            self.reports[2]["files"] = {wrong: [digest]}
            self.refused("part 2 has no whole list of the files that it made")
        del self.reports[2]["files"]
        self.refused("part 2 has no whole list of the files that it made")
        self.reports[3]["files"][UNLISTED] = [sha(b"other")]
        self.refused("parts 1 and 3 made different files", notice=True)

    def test_a_part_that_took_other_bytes(self):
        self.reports[3]["taken"][STEP][KEY] = sha(b"other")
        self.refused("took another", notice=True)

    def test_a_difference_counts_even_if_a_report_is_partial_or_missing(self):
        self.reports[3]["taken"][STEP][KEY] = sha(b"other")
        self.reports[1]["whole"] = False
        del self.reports[2]
        self.refused("took another", notice=True)

    def test_two_parts_that_took_different_files_though_no_maker_left_a_report(self):
        del self.reports[1], self.reports[2]
        self.refused("two parts have to make with this key before their tests, not 0")
        self.reports[4]["taken"] = {STEP: {KEY: sha(b"other")}}
        self.refused("part 4 took another", notice=True)

    def test_a_step_that_only_one_part_made(self):
        self.reports[2]["made"] = {}
        self.refused("two parts have to make with this key before their tests, not 1")

    def test_a_step_that_the_table_does_not_have_is_never_taken(self):
        """Its makers don't use checked.sh for it, and nothing says that there have to be two."""
        for part, name in ((1, "made"), (2, "made"), (3, "taken")):
            self.reports[part][name] = {OTHER_STEP: {KEY: sha(b"proof")}}
        self.reports[4]["taken"] = {}
        self.refused("part 3 took library/core/core.contracts, whose crate isn't in shares.json")

    def test_a_step_that_no_part_made_with_this_key(self):
        self.reports[3]["taken"] = {STEP: {OTHER: sha(b"proof")}}
        self.refused("two parts have to make with this key before their tests, not 0")

    def test_a_missing_or_partial_report(self):
        self.reports[2]["whole"] = False
        self.refused("no whole report")
        self.reports[4]["taken"] = {}
        self.reports[3]["taken"] = {}
        del self.reports[2]
        self.refused("not of 1 to 4")

    def test_the_maker_of_a_wrong_file_runs_again(self):
        """It makes the right one then, but parts 3 and 4 have used the wrong one."""
        wrong = {STEP: {KEY: sha(b"wrong")}}
        self.reports[3]["taken"], self.reports[4]["taken"] = wrong, wrong
        self.refused("took another", notice=True)

    def test_a_part_that_failed_on_a_wrong_file_runs_again(self):
        """Part 3 makes the right one itself then. Part 4 still has the wrong one, and so had the first maker."""
        wrong = {STEP: {KEY: sha(b"wrong")}}
        self.reports[1]["made"], self.reports[4]["taken"] = wrong, wrong
        self.reports[3] |= {"made": {STEP: {KEY: sha(b"proof")}}, "taken": {}}
        self.refused("made different files", notice=True)

    def test_a_part_that_failed_for_another_reason_runs_again(self):
        self.reports[3] |= {"made": {STEP: {KEY: sha(b"proof")}}, "taken": {}}
        self.compare()


if __name__ == "__main__":
    unittest.main()
