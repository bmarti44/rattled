# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""How the ARM64 jobs with plain and with ordered loads share their proofs, and what each fault leads to."""

import ast
import contextlib
import hashlib
import io
import itertools
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import arm64_shares as pairs  # noqa: E402
import earlier  # noqa: E402
import shared_library as library  # noqa: E402
import shares  # noqa: E402
import target_proofs as proofs  # noqa: E402

ASSEMBLER = "//compiler/backend/x86/assembler:assembler"
SOURCE = "//compiler/cli/source-hash:compiler_source"


def label_of(word, package=""):
    if word.startswith(":"):
        return f"//{package}{word}"
    return word if ":" in word else f"{word}:{word.rpartition('/')[2]}"


def words(tree):
    return {it.value for it in ast.walk(tree) if isinstance(it, ast.Constant) and isinstance(it.value, str)}


class Needs:
    """What a crate needs, from the BUILD files, which Python can read, and from what a target's table adds. It takes all
    branches of a `select`, so it says too much rather than too little."""

    def __init__(self, target):
        self.more, self.packages = {}, {}
        for table in (f"{target}/table.bzl", "cpu/arm64/table.bzl"):
            for call in self.calls(ROOT / "rattle/targets" / table):
                for word in call.keywords:
                    if word.arg == "deps":
                        for crate, needs in zip(word.value.keys, word.value.values):
                            self.more.setdefault(label_of(crate.value), set()).update(map(label_of, words(needs)))

    def calls(self, file):
        return [it for it in ast.walk(ast.parse(file.read_text(encoding="utf-8"))) if isinstance(it, ast.Call)]

    def of(self, label):
        package, _, name = label.removeprefix("//").partition(":")
        if package not in self.packages:
            found = self.packages[package] = {}
            file = ROOT / "rattle" / package / "BUILD.bazel"
            for call in self.calls(file) if file.is_file() else ():
                its = {word.arg: word.value for word in call.keywords}
                if isinstance(its.get("name"), ast.Constant):
                    needs = set().union(*(words(its[part]) for part in ("deps", "logic", "base") if part in its))
                    found[its["name"].value] = {label_of(it, package) for it in needs if it.startswith(("//", ":"))}
        # NAME.tests is the same crate with its tests.
        return self.packages[package].get(name.removesuffix(".tests"), set()) | self.more.get(label, set())

    def below(self, label):
        found, waiting = set(), [label]
        while waiting:
            if (it := waiting.pop()) not in found:
                found.add(it)
                waiting += self.of(it)
        return found


class Plan(unittest.TestCase):
    def test_no_crate_in_the_table_depends_on_the_order_of_loads(self):
        """Its steps would have two keys. Then each job makes them itself, and has too few to make again."""
        for target in pairs.TARGETS:
            needs = Needs(target)
            for label in (label for its in pairs.plan(target).values() for label in its):
                self.assertFalse(needs.below(label) & {ASSEMBLER, SOURCE}, f"{label}, {target}")

    def test_the_needs_that_this_finds_are_those_that_differed(self):
        """In run 52993165883 these had another key with the other loads, the last one on macOS alone."""
        for target in pairs.TARGETS:
            needs = Needs(target)
            for label in ("//compiler/backend/x86/assembler:assembler", "//compiler/backend/runtime:runtime"):
                self.assertIn(ASSEMBLER, needs.below(label))
            file = needs.below("//compiler/cli/executable:executable_file")
            self.assertEqual(ASSEMBLER in file, target == "aarch64-macos")

    def test_the_table_names_crates_that_exist(self):
        for label, seconds in pairs.table().items():
            package, _, name = label.removeprefix("//").partition(":")
            text = (ROOT / "rattle" / package / "BUILD.bazel").read_text(encoding="utf-8")
            self.assertIn(f'"{name.removesuffix(".tests")}"', text, label)
            self.assertLessEqual(set(seconds), {"linux", "macos"})

    def test_each_crate_has_one_maker_and_both_jobs_have_as_much_to_do(self):
        for target in pairs.TARGETS:
            plan, system = pairs.plan(target), target.removeprefix("aarch64-")
            labels = [label for its in plan.values() for label in its]
            self.assertEqual(sorted(labels), sorted(label for label, seconds in pairs.table().items() if system in seconds))
            self.assertFalse(pairs.steps(target, "plain") & pairs.steps(target, "ordered"))
            halves = [sum(pairs.table()[label][system] for label in plan[loads]) for loads in pairs.LOADS]
            self.assertLess(max(halves), 1.02 * min(halves))


LINUX, PLAIN, ORDERED = "aarch64-linux", "aarch64-linux-plain", "aarch64-linux-ordered"
ENCODING = "compiler/backend/x86/assembler/assembler.theorem"  # which both jobs make, each with a key of its own


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Run(unittest.TestCase):
    """The four jobs of a run in a folder each, with files in the places of Bazel's and answers in the place of GitHub's."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        self.root = Path(folder.name).resolve()
        self.said, self.artifacts, self.wrong = io.StringIO(), {}, {}
        self.enterContext(contextlib.redirect_stdout(self.said))
        rattle = Path("rattle")
        environment = {"GITHUB_SHA": "c" * 40, "GITHUB_RUN_ID": "7", "GITHUB_RUN_NUMBER": "460", "GITHUB_RUN_ATTEMPT": "1"}
        environment |= {"GITHUB_OUTPUT": "outputs", "GITHUB_STEP_SUMMARY": ""}
        for patch in (
            mock.patch.object(shares, "RATTLE", rattle),
            mock.patch.object(proofs, "RATTLE", rattle),
            mock.patch.object(proofs.shutil, "which", side_effect=lambda _: str(self.root / "zstd")),
            mock.patch.object(shares.tests, "query", side_effect=lambda words, *_, **__: words.split(" + ")),
            mock.patch.object(shares.subprocess, "run", return_value=mock.Mock(returncode=0)),
            mock.patch.object(shares.time, "sleep"),
            mock.patch.dict(os.environ, environment),
        ):
            self.enterContext(patch)
        (self.root / "zstd").write_bytes(b"zstd")
        for name in [*pairs.JOBS, "last"]:
            for file in ("rattle/build/rattle", "rattle/bazel/checked.sh"):
                (self.root / name / file).parent.mkdir(parents=True)
                (self.root / name / file).write_bytes(b"the same in all")

    def key(self, step, name):
        return sha(f"{step} {name if step == ENCODING else name.rpartition('-')[0]}".encode())

    def all_steps(self, name):
        """Those that a whole build of this job needs."""
        crates = [label for its in pairs.plan(name.rpartition("-")[0]).values() for label in its]
        kinds = {label: ("theorem",) if label.endswith(".tests") else shares.KINDS for label in crates}
        return [ENCODING, *(f"{shares.steps_of(label)}.{kind}" for label in crates for kind in kinds[label])]

    def build(self, name, wanted):
        """As Bazel and checked.sh do it. What is there is kept, what arrived under the right key is taken, the rest is made."""
        for step in wanted:
            folder, key = Path("rattle/bazel-out/k8-fastbuild/bin", f"{step}.record"), self.key(step, name)
            if folder.exists():
                continue
            folder.mkdir(parents=True)
            arrived = Path("rattle", shares.TAKEN, step, f"{key}.tar")
            if arrived.exists():
                (folder / f"{key}.taken").touch()
            else:
                (folder / f"{key}.tar").write_bytes(self.wrong.get((name, step), step.encode()))

    def half(self, name):
        """Until the steps are handed over."""
        os.chdir(self.root / name)
        target, loads = name.rsplit("-", 1)
        pairs.main("prove", target, loads)
        half = pairs.steps(target, loads) & {*self.all_steps(name)}
        self.build(name, [*half, *(step for step in self.all_steps(name) if step.endswith("contracts"))])
        pairs.main("give", target, loads)
        self.artifacts[f"given-{name}"] = self.zipped("rattle" / Path(shares.GIVEN))

    def zipped(self, folder):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            for file in sorted(folder.rglob("*")):
                if file.is_file():
                    archive.write(file, file.relative_to(folder))
        return data.getvalue()

    def rest(self, name, tested="success", **answers):
        os.chdir(self.root / name)
        self.take(name, **answers)
        self.build(name, self.all_steps(name))
        self.report(name, tested)

    def report(self, name, tested="success", shared="yes"):
        os.chdir(self.root / name)
        pairs.main("report", *name.rsplit("-", 1), tested, shared)

    def take(self, name, listed=None, going=None, most=900):
        """`listed` and `going` are GitHub's answers, one after the other, and the last one stays."""
        os.chdir(self.root / name)
        items = [self.item(it) for it in self.artifacts]
        jobs = [self.job(pairs.JOBS[name])]
        answers = {"artifacts": iter(listed or [items]), "jobs": iter(going or [jobs])}
        last, clock = {}, itertools.count(0, 60)
        self.asked = 0

        def listing(_, field):
            self.asked += field == "jobs"
            self.assertLess(self.asked, 99, "it waits for ever")
            last[field] = next(answers[field], last.get(field))
            if isinstance(last[field], Exception):
                raise last[field]
            return last[field]

        with (
            mock.patch.object(earlier, "listing", side_effect=listing),
            mock.patch.object(proofs, "download", side_effect=lambda item, path: path.write_bytes(self.artifacts[item["name"]])),
            mock.patch.object(pairs.time, "monotonic", side_effect=lambda: next(clock)),
        ):
            pairs.main("take", *name.rsplit("-", 1), most)

    def item(self, name, run=7):
        item = {"name": name, "id": 5, "workflow_run": {"id": run, "head_branch": "work"}, "created_at": "2026-12-31"}
        return item | {"size_in_bytes": len(self.artifacts.get(name, b"x")), "digest": "sha256:" + "0" * 64}

    def job(self, name, status="in_progress", handed="queued"):
        target, loads = name.rsplit("-", 1)
        return {"name": f"arm64 ({target}, {loads} loads)", "status": status, "steps": [{"name": pairs.HANDING, "status": handed}]}

    def taken(self, name):
        """The steps that arrived, each with its files."""
        root = self.root / name / "rattle" / shares.TAKEN
        return {str(it.parent.relative_to(root)): it.name for it in root.rglob("*") if it.is_file()}

    def compare(self):
        os.chdir(self.root / "last")
        shutil.rmtree("loads", ignore_errors=True)
        Path("loads").mkdir()
        for name in pairs.JOBS:
            file = self.root / name / f"loads-{name}.json"
            if file.exists():
                shutil.copy(file, "loads")
        pairs.main("compare", "loads")

    def refused(self, words, notice=False):
        with self.assertRaisesRegex(ValueError, words):
            self.compare()
        self.assertEqual(Path(f"{library.STOP}.txt").exists(), notice)

    def all_four(self):
        for name in pairs.JOBS:
            self.half(name)
        for name in pairs.JOBS:
            self.rest(name)

    def tenth(self, name):
        """What this job has to make again, and what it takes."""
        target, loads = name.rsplit("-", 1)
        offered = pairs.steps(target, pairs.OTHER[loads]) & {*self.all_steps(name)}
        again = pairs.tenth(offered)
        return sorted(again), sorted(offered - again)


class Shared(Run):
    def test_each_step_has_one_maker_and_a_tenth_has_two(self):
        self.all_four()
        self.compare()
        for name in pairs.JOBS:
            again, taken = self.tenth(name)
            self.assertEqual(sorted(self.taken(name)), taken)
            data = json.loads((self.root / name / f"loads-{name}.json").read_text())
            self.assertEqual(sorted(data["taken"]), taken)
            self.assertLessEqual({*again, ENCODING}, {*data["made"]})
            self.assertGreaterEqual(10 * len(again), len(again) + len(taken))
            self.assertIn(f"{name} took {len(taken)} steps, and made {len(again)} again", self.said.getvalue())
        self.assertNotIn("::warning::", self.said.getvalue())
        self.assertNotIn("add their crates", self.said.getvalue())

    def test_each_job_proves_and_gives_its_own_half(self):
        for name in pairs.JOBS:
            target, loads = name.rsplit("-", 1)
            os.chdir(self.root / name)
            shares.subprocess.run.reset_mock()
            pairs.main("prove", target, loads)
            [call] = shares.subprocess.run.call_args_list
            words = [str(word) for word in call.args[0]]
            self.assertEqual([word for word in words if word.startswith("//")], pairs.plan(target)[loads])
            self.assertLessEqual({f"--define=target={target}", f"--define=loads={loads}", shares.MODE}, {*words})
            self.build(name, self.all_steps(name))
            pairs.main("give", target, loads)
            given = json.loads(Path("rattle", shares.GIVEN, "given.json").read_text())
            self.assertEqual({*given}, pairs.steps(target, loads) & {*self.all_steps(name)})

    def test_a_wrong_file_of_the_tenth_turns_the_run_red(self):
        """The maker made it wrong, so the key, the list and the maker's report all fit it."""
        [step, *_], _ = self.tenth(ORDERED)
        self.wrong[PLAIN, step] = b"wrong"
        self.all_four()
        self.refused(f"made different files for {step}", notice=True)

    def test_a_wrong_file_outside_the_tenth_goes_unseen(self):
        """This is what the rule accepts, for a crate that both jobs need. docs/WORKING.md says so."""
        _, [step, *_] = self.tenth(ORDERED)
        self.wrong[PLAIN, step] = b"wrong"
        self.all_four()
        self.compare()
        report = json.loads((self.root / ORDERED / f"loads-{ORDERED}.json").read_text())
        self.assertEqual([*report["taken"][step].values()], [sha(b"wrong")])

    def test_a_file_that_changed_after_it_was_made_is_seen_even_outside_the_tenth(self):
        _, [step, *_] = self.tenth(ORDERED)
        for name in pairs.JOBS:
            self.half(name)
        given = self.root / PLAIN / "rattle" / shares.GIVEN
        [file] = (given / step).iterdir()
        file.unlink()  # it has the same file on the disk as the record
        file.write_bytes(b"other")
        whole = json.loads((given / "given.json").read_text())
        whole[step][1:] = [sha(b"other"), 5]
        (given / "given.json").write_text(json.dumps(whole))
        self.artifacts[f"given-{PLAIN}"] = self.zipped(given)
        for name in pairs.JOBS:
            self.rest(name)
        self.refused(f"took another {step} than was made", notice=True)

    def test_a_step_that_depends_on_the_loads_is_never_taken(self):
        """The assembler's isn't in the table. If it were, checked.sh would still not find it, or would refuse it."""
        self.all_four()
        self.assertNotIn(ENCODING, self.taken(ORDERED))
        for key in (self.key(ENCODING, PLAIN), self.key(ENCODING, ORDERED)):
            given = {ENCODING: [key, sha(b"x"), 1]}
            with zipfile.ZipFile("given.zip", "w") as archive:
                archive.writestr("given.json", json.dumps(given))
                archive.writestr(f"{ENCODING}/{key}.tar", b"x")
            Path("steps").mkdir(exist_ok=True)
            self.assertEqual(pairs.choose(Path("given.zip"), LINUX, "ordered", Path("steps")), 0)
            self.assertEqual([*Path("steps").iterdir()], [])

    def test_a_table_that_is_wrong_costs_time_or_turns_the_run_red(self):
        """With the assembler in the table, the file that arrives has a key for which nobody asks."""
        table = pairs.table() | {"//compiler/backend/x86/assembler:assembler": {"linux": 10**6, "macos": 1}}
        with mock.patch.object(pairs, "table", return_value=table):
            self.half(PLAIN)
            self.half(ORDERED)
            self.take(ORDERED)
            step = ENCODING if ENCODING in self.taken(ORDERED) else None
            self.build(ORDERED, self.all_steps(ORDERED))
            self.report(ORDERED)
        report = json.loads(Path(f"loads-{ORDERED}.json").read_text())
        self.assertEqual(report["made"][ENCODING], {self.key(ENCODING, ORDERED): sha(ENCODING.encode())})
        self.assertNotIn(ENCODING, report["taken"])
        self.assertIsNotNone(step)

    def test_too_few_made_again(self):
        self.all_four()
        again, _ = self.tenth(ORDERED)
        file = self.root / ORDERED / f"loads-{ORDERED}.json"
        data = json.loads(file.read_text())
        for step in again:
            data["made"][step] = {sha(b"another key"): sha(step.encode())}
        file.write_text(json.dumps(data))
        self.refused(rf"{ORDERED} took \d+ steps and made only 0 again")

    def test_a_step_of_the_tenth_that_was_taken(self):
        [step, *_], _ = self.tenth(ORDERED)
        real = pairs.tenth
        with mock.patch.object(pairs, "tenth", side_effect=lambda offered: real(offered) - {step}):
            self.all_four()
        self.refused(f"{ORDERED} took {step}, which it had to make again")

    def test_a_step_that_was_never_offered_or_never_made(self):
        self.all_four()
        file = self.root / ORDERED / f"loads-{ORDERED}.json"
        data = json.loads(file.read_text())
        step = next(iter(data["taken"]))
        file.write_text(json.dumps(data | {"offered": sorted({*data["offered"]} - {step})}))
        self.refused(f"took {step}, which wasn't offered")
        file.write_text(json.dumps(data))
        other = self.root / PLAIN / f"loads-{PLAIN}.json"
        its = json.loads(other.read_text())
        del its["made"][step]
        other.write_text(json.dumps(its))
        self.refused(f"took {step}, which {PLAIN} has to make with this key")

    def test_a_report_that_is_missing_partial_or_unreadable(self):
        self.all_four()
        self.compare()
        file = self.root / ORDERED / f"loads-{ORDERED}.json"
        text = file.read_text()
        for broken, words in (
            (None, f"no report of {ORDERED}"),
            (json.dumps(json.loads(text) | {"whole": False}), "no whole report"),
            (json.dumps({key: value for key, value in json.loads(text).items() if key != "offered"}), "unreadable report"),
            ("{", "faults in the reports"),
        ):
            with self.subTest(words=words):
                file.unlink(missing_ok=True)
                if broken:
                    file.write_text(broken)
                self.refused(words)

    def test_what_both_make_and_no_table_names_is_said(self):
        table = pairs.table()
        gone = "//compiler/mir:mir"
        with mock.patch.object(pairs, "table", return_value={label: its for label, its in table.items() if label != gone}):
            crates = self.all_steps
            with mock.patch.object(self, "all_steps", side_effect=lambda name: [*crates(name), "compiler/mir/mir.theorem"]):
                self.all_four()
            self.compare()
        self.assertIn("add their crates to arm64_shares.json: compiler/mir/mir.theorem", self.said.getvalue())


class Waiting(Run):
    """The other job ends before, during or after its upload, is late, or never starts."""

    def waits(self, **answers):
        self.half(ORDERED)
        self.half(PLAIN)
        self.rest(ORDERED, **answers)
        return len(self.taken(ORDERED))

    def test_it_isnt_there_yet(self):
        busy, none = [self.job(PLAIN)], []
        self.half(PLAIN)
        there = [self.item(f"given-{PLAIN}")]
        os.chdir(self.root)
        shutil.rmtree(self.root / PLAIN / "rattle" / shares.GIVEN)
        shutil.rmtree(self.root / PLAIN / "rattle/bazel-out")
        self.assertGreater(self.waits(listed=[none, none, there], going=[busy]), 0)
        self.assertEqual(self.asked, 3)

    def test_it_never_started_or_ended_before(self):
        for state in ([], [self.job(PLAIN, "queued")], [self.job(PLAIN, "completed")], [self.job(ORDERED)]):
            with self.subTest(state=state):
                shutil.rmtree(self.root / ORDERED / "rattle/build/run-steps", ignore_errors=True)
                self.half(ORDERED) if not (self.root / ORDERED / "rattle" / shares.GIVEN).exists() else None
                self.take(ORDERED, listed=[[]], going=[state], most=10**9)
                self.assertEqual((self.asked, self.taken(ORDERED)), (2, {}))

    def test_it_ends_during_its_upload(self):
        """Then there is no artifact, and the job isn't running any more."""
        self.half(ORDERED)
        going = [[self.job(PLAIN)], [self.job(PLAIN)], [self.job(PLAIN, "completed")]]
        self.rest(ORDERED, listed=[[]], going=going)
        self.assertEqual((self.asked, self.taken(ORDERED)), (4, {}))
        self.assertTrue(json.loads(Path(f"loads-{ORDERED}.json").read_text())["whole"], "it made all itself")

    def test_it_ends_after_its_upload(self):
        self.assertGreater(self.waits(going=[[self.job(PLAIN, "completed")]]), 0)
        self.assertEqual(self.asked, 1)

    def test_it_is_late(self):
        self.assertEqual(self.waits(listed=[[]]), 0)
        self.assertLessEqual(self.asked, 16, "15 minutes at most")

    def test_it_has_nothing_to_give(self):
        """It found an earlier archive, so GitHub skipped that step. The other one found none."""
        skipped = [self.job(PLAIN, handed="completed")]
        self.assertEqual(self.waits(listed=[[]], going=[skipped]), 0)
        self.assertEqual(self.asked, 2)
        self.report(PLAIN, shared="")
        for name in ("aarch64-macos-plain", "aarch64-macos-ordered"):
            self.report(name, shared="")
        self.compare()
        self.assertNotIn("::warning::", self.said.getvalue())

    def test_a_damaged_or_foreign_file(self):
        good = "given-" + PLAIN
        self.half(PLAIN)
        for why, item, data in (
            ("another run's", self.item(good, run=8), None),
            ("no zip", self.item(good), b"no zip"),
            ("two of that name", None, None),
        ):
            with self.subTest(why=why):
                whole = self.artifacts[good]
                self.artifacts[good] = data or whole
                shutil.rmtree(self.root / ORDERED / "rattle/build/run-steps", ignore_errors=True)
                items = [item] if item else [self.item(good)] * 2
                self.take(ORDERED, listed=[items])
                self.assertEqual((self.asked, self.taken(ORDERED)), (2, {}))
                self.artifacts[good] = whole

    def test_github_may_refuse_its_lists_twice(self):
        refused = OSError("refused")
        self.half(PLAIN)
        there = [self.item(f"given-{PLAIN}")]
        self.take(ORDERED, listed=[refused, refused, there])
        self.assertTrue(self.taken(ORDERED))
        shutil.rmtree(self.root / ORDERED / "rattle/build/run-steps")
        self.take(ORDERED, listed=[refused, refused, refused, there])
        self.assertFalse(self.taken(ORDERED))

    def test_what_has_arrived_stays_if_the_time_runs_out(self):
        self.half(PLAIN)
        real = shares.unpack

        def unpack(*args):
            real(*args)
            raise KeyboardInterrupt

        with mock.patch.object(shares, "unpack", side_effect=unpack), self.assertRaises(KeyboardInterrupt):
            self.take(ORDERED)
        self.assertEqual(sorted(self.taken(ORDERED)), self.tenth(ORDERED)[1])
        self.build(ORDERED, self.all_steps(ORDERED))
        self.assertEqual(
            json.loads(Path(f"offered-{ORDERED}.json").read_text()), sorted([*self.tenth(ORDERED)[0], *self.tenth(ORDERED)[1]])
        )


class Again(Run):
    def test_the_maker_runs_again(self):
        """It hands nothing over then, but its report shows again what it made."""
        self.all_four()
        for right in (True, False):
            shutil.rmtree(self.root / PLAIN)
            for file in ("rattle/build/rattle", "rattle/bazel/checked.sh"):
                (self.root / PLAIN / file).parent.mkdir(parents=True)
                (self.root / PLAIN / file).write_bytes(b"the same in all")
            os.chdir(self.root / PLAIN)
            _, [step, *_] = self.tenth(ORDERED)
            self.wrong = {} if right else {(PLAIN, step): b"other"}
            with mock.patch.dict(os.environ, GITHUB_RUN_ATTEMPT="2"):
                pairs.main("prove", LINUX, "plain")
                self.build(PLAIN, self.all_steps(PLAIN))
                self.report(PLAIN)
            self.assertFalse(Path("outputs").exists(), "no later run may take this")
            if right:
                self.compare()
            else:
                self.refused(f"took another {step} than was made", notice=True)

    def test_all_four_run_again(self):
        with mock.patch.dict(os.environ, GITHUB_RUN_ATTEMPT="2"):
            for name in pairs.JOBS:
                os.chdir(self.root / name)
                pairs.main("prove", *name.rsplit("-", 1))
                self.build(name, self.all_steps(name))
                self.report(name)
            self.compare()
        self.assertIn("::warning::No ARM64 job", self.said.getvalue())


class Kept(Run):
    def archive(self, name):
        folder = self.root / name / "rattle" / proofs.FOLDER
        return {file.name: file.read_bytes() for file in folder.iterdir()} if folder.exists() else {}

    def test_a_job_that_shared_leaves_as_good_an_archive_as_one_that_made_all(self):
        self.all_four()
        shared = {name: self.archive(name) for name in pairs.JOBS}
        for name in pairs.JOBS:
            os.chdir(self.root / name)
            output = Path("outputs").read_text()
            for folder in ("rattle/bazel-out", "rattle/" + shares.TAKEN, "rattle/" + proofs.FOLDER):
                shutil.rmtree(folder)
            Path("outputs").unlink()
            Path("rattle", "build/checked").mkdir()
            self.build(name, self.all_steps(name))
            Path("rattle/bazel-bin").symlink_to("bazel-out/k8-fastbuild/bin")
            proofs.compare(*name.rsplit("-", 1), "success")  # as in a run that doesn't share
            self.assertEqual(len(self.archive(name)), len(self.all_steps(name)))
            self.assertEqual(shared[name], self.archive(name))
            self.assertIn(Path("outputs").read_text(), output)

    def test_only_a_whole_report_leaves_one(self):
        for name in pairs.JOBS:
            self.half(name)
        self.rest(PLAIN, "failure")
        self.assertEqual(self.archive(PLAIN), {})
        self.report(ORDERED, shared="")
        self.assertEqual(self.archive(ORDERED), {})

    def test_a_red_run_supplies_nothing(self):
        """A wrong file of the tenth is in the archive too, but `all tests` is red then."""
        [step, *_], _ = self.tenth(ORDERED)
        self.wrong[PLAIN, step] = b"wrong"
        self.all_four()
        self.assertIn(b"wrong", self.archive(PLAIN).values())
        self.refused("made different files", notice=True)
        run = {"id": 7, "head_repository_id": 1, "repository_id": 1, "head_sha": "c" * 40, "head_branch": "work"}
        item = self.item("proofs") | {"workflow_run": run}
        info = {"path": ".github/workflows/tests.yml", "event": "workflow_dispatch", "head_sha": "c" * 40, "head_branch": "work"}
        info |= {"run_attempt": 1, "run_number": 460}
        for conclusion, found in (("failure", None), ("success", item)):
            with (
                mock.patch.dict(os.environ, GITHUB_RUN_NUMBER="461"),
                mock.patch.object(earlier, "artifacts", side_effect=lambda name, **_: [item] if name == "proofs" else []),
                mock.patch.object(earlier, "get", return_value=json.dumps(info | {"conclusion": conclusion})),
                mock.patch.object(earlier, "listing", return_value=[{"name": "all tests", "conclusion": conclusion}]),
                mock.patch.object(library, "in_main", return_value=True),
            ):
                self.assertEqual(proofs.find("proofs"), found)

    def test_a_job_that_finds_an_archive_says_so(self):
        """Without a word for it, the job would look like one that has to share."""
        os.chdir(self.root / PLAIN)
        for found, said in ((None, ""), (self.item("proofs") | {"workflow_run": {"id": 6, "head_sha": "d" * 40}}, "found=yes\n")):
            with (
                mock.patch.object(proofs, "find", return_value=found),
                mock.patch.object(proofs, "download"),
                mock.patch.object(proofs, "unpack", return_value=(10, 1)),
            ):
                proofs.get(LINUX, "plain")
            self.assertEqual(Path("outputs").read_text() if Path("outputs").exists() else "", said)
            shutil.rmtree("rattle/build/checked")


if __name__ == "__main__":
    unittest.main()
