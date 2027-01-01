# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""How the ARM64 jobs with plain and with ordered loads share their proofs, and what each fault leads to."""

import ast
import contextlib
import io
import itertools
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
from pathlib import Path
from unittest import mock

from receipts_for_tests import forget, leave, row, sha

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import arm64_shares as pairs  # noqa: E402
import earlier  # noqa: E402
import kept_proofs  # noqa: E402
import receipts  # noqa: E402
import shared_library as library  # noqa: E402
import shares  # noqa: E402
import target_proofs as proofs  # noqa: E402

ASSEMBLER = "//compiler/backend/x86/assembler:assembler"
SOURCE = "//compiler/cli/source-hash:compiler_source"
COMPARES = "Require equal files for equal keys, and that a tenth of what they took from each other came out the same twice"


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

    def test_nothing_else_asks_for_the_order_of_loads(self):
        """A `select` on it gives a crate another key with the other loads. If a file is new here, look which crates of the table
        need what it chooses, and take them out."""
        words = ["git", "grep", "-lE", "orders_loads|:loads([^a-z_]|$)", "--", "*BUILD.bazel", "*.bzl"]
        found = subprocess.run(words, cwd=ROOT / "rattle", capture_output=True, text=True, check=True).stdout.split()
        folders = ("targets", "targets/cpu/arm64/assembler", "targets/cpu/arm64/witness")
        self.assertEqual(found, [f"{folder}/BUILD.bazel" for folder in folders])

    def test_another_run_makes_other_steps_again(self):
        """With the same ones each time, the rest would never have a second maker."""
        offered = pairs.steps(LINUX, "plain")
        with mock.patch.dict(os.environ, GITHUB_SHA="c" * 40):
            again = []
            for number in range(460, 471):
                os.environ["GITHUB_RUN_NUMBER"] = str(number)
                again.append(pairs.tenth(offered))
        self.assertFalse(again[0] & again[1])
        self.assertEqual(set().union(*again), offered)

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
REALLY_RUN = subprocess.run  # not the stand-in below
ENCODING = "compiler/backend/x86/assembler/assembler.theorem"  # which both jobs make, each with a key of its own


class Run(unittest.TestCase):
    """The four jobs of a run in a folder each, with files in the places of Bazel's and answers in the place of GitHub's."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        self.root = Path(folder.name).resolve()
        self.said, self.artifacts, self.wrong, self.unended = io.StringIO(), {}, {}, set()
        self.kept = {}  # what an earlier run's archive has for a job's step, if it differs
        self.damaged = set()  # steps whose file came out of a good archive with other bytes
        self.by_loads = set()  # steps that got another key with the other loads on Linux, and that the table still has
        self.enterContext(contextlib.redirect_stdout(self.said))
        rattle = Path("rattle")
        environment = {"GITHUB_SHA": "c" * 40, "GITHUB_RUN_ID": "7", "GITHUB_RUN_NUMBER": "460", "GITHUB_RUN_ATTEMPT": "1"}
        environment |= {"GITHUB_OUTPUT": "outputs", "GITHUB_STEP_SUMMARY": "", "FOUND": ""}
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
            (self.root / name / "rattle" / kept_proofs.BEGUN).mkdir()  # as `prove` leaves it

    def key(self, step, name):
        own = step == ENCODING or (name in (PLAIN, ORDERED) and step in self.by_loads)
        return sha(f"{step} {name if own else name.rpartition('-')[0]}".encode())

    def all_steps(self, name):
        """Those that a whole build of this job needs."""
        crates = [label for its in pairs.plan(name.rpartition("-")[0]).values() for label in its]
        kinds = {label: ("theorem",) if label.endswith(".tests") else shares.KINDS for label in crates}
        return [ENCODING, *(f"{shares.steps_of(label)}.{kind}" for label in crates for kind in kinds[label])]

    def build(self, name, wanted):
        """As Bazel and checked.sh do it. What is there is kept, what arrived under the right key is taken, the rest is made. A
        step in `unended` is refused, dies or is stopped, so it leaves only its first receipt, and the folder that Bazel made."""
        rattle = Path("rattle")
        for step in wanted:
            folder, key = Path("rattle/bazel-out/k8-fastbuild/bin", f"{step}.record"), self.key(step, name)
            if folder.exists() and any(folder.iterdir()):
                continue
            arrived = rattle / shares.TAKEN / step / f"{key}.tar"
            what, data = "made", self.wrong.get((name, step), step.encode())
            if arrived.exists():
                what, data = "taken", arrived.read_bytes()
            elif (name, step) in self.unended:
                what = "began"
            files = {step: b"damaged"} if what == "taken" and (name, step) in self.damaged else None
            leave(rattle, what, step, key, data, files=files, configuration="k8-fastbuild")

    def prove(self, name):
        """Bazel makes this job's half and all contracts, before any test runs."""
        os.chdir(self.root / name)
        target, loads = name.rsplit("-", 1)
        half = pairs.steps(target, loads) & {*self.all_steps(name)}
        early = [*half, *(step for step in self.all_steps(name) if step.endswith("contracts"))]
        ran = mock.Mock(side_effect=lambda *_, **__: self.build(name, early) or mock.Mock(returncode=0))
        with mock.patch.object(shares.subprocess, "run", ran):
            pairs.main("prove", target, loads)
        ran.assert_called_once()

    def half(self, name):
        """Until the steps are handed over."""
        self.prove(name)
        pairs.main("give", *name.rsplit("-", 1))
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

    def take(self, name, listed=None, going=None, most=None):
        """`listed` and `going` are GitHub's answers, one after the other, and the last one stays. Its own limit unless given."""
        os.chdir(self.root / name)
        items = [self.item(it) for it in self.artifacts]
        jobs = [self.job(pairs.JOBS[name])]
        answers = {"artifacts": iter(listed or [items]), "jobs": iter(going or [jobs])}
        last, now = {}, [0]
        self.asked, self.waited = 0, now

        def clock(seconds=1):
            now[0] += seconds
            return now[0]

        def download(item, path, seconds):
            self.assertGreaterEqual(seconds, shares.ENOUGH)
            path.write_bytes(self.artifacts[item["name"]])

        def listing(_, field):
            self.asked += field == "jobs"
            self.assertLess(self.asked, 99, "it waits for ever")
            last[field] = next(answers[field], last.get(field))
            if isinstance(last[field], Exception):
                raise last[field]
            return last[field]

        with (
            mock.patch.object(earlier, "listing", side_effect=listing),
            mock.patch.object(proofs, "download", side_effect=download),
            mock.patch.object(pairs.time, "monotonic", side_effect=clock),
            mock.patch.object(pairs.time, "sleep", side_effect=clock),
        ):
            pairs.main("take", *name.rsplit("-", 1), *([most] if most else []))

    def item(self, name, run=7):
        item = {"name": name, "id": 5, "workflow_run": {"id": run, "head_branch": "work"}, "created_at": "2026-12-31"}
        return item | {"size_in_bytes": len(self.artifacts.get(name, b"x")), "digest": "sha256:" + "0" * 64}

    def job(self, name, status="in_progress", handed="queued"):
        target, loads = name.rsplit("-", 1)
        steps = [{"name": pairs.HANDING, "status": handed}]
        job = {"name": f"arm64 ({target}, {loads} loads)", "started_at": "2026-12-31T00:00:00Z"}
        return job | {"status": status, "steps": steps}

    def file(self, name):
        return self.root / name / f"loads-{name}.json"

    def said_of(self, name, what):
        """The steps that this job says it made, took or didn't end."""
        return {it[3]: receipts.Step(*it) for it in json.loads(self.file(name).read_text())["steps"] if it[1] == what}

    def instead(self, name, step, *others, **fields):
        """Has the report of this job say these of the step. Returns what it said before."""
        text = self.file(name).read_text()
        data = json.loads(text)
        data["steps"] = [it for it in data["steps"] if it[3] != step] + [*others]
        self.file(name).write_text(json.dumps(data | fields))
        return text

    def taken(self, name):
        """The steps that arrived, each with its files."""
        root = self.root / name / "rattle" / shares.TAKEN
        return {str(it.parent.relative_to(root)): it.name for it in root.rglob("*") if it.is_file()}

    def compare(self):
        os.chdir(self.root / "last")
        shutil.rmtree("loads", ignore_errors=True)
        Path("loads").mkdir()
        for name in pairs.JOBS:
            if self.file(name).exists():
                shutil.copy(self.file(name), "loads")
        pairs.main("compare", "loads")

    def later(self, conclusion):
        """Whether the next run finds the archive that a job of this one left, if this one ended so."""
        run = {"id": 7, "head_repository_id": 1, "repository_id": 1, "head_sha": "c" * 40, "head_branch": "work"}
        item = self.item("proofs") | {"workflow_run": run}
        info = {"path": ".github/workflows/tests.yml", "event": "workflow_dispatch", "head_sha": "c" * 40, "head_branch": "work"}
        info |= {"run_attempt": 1, "run_number": 460, "conclusion": conclusion}
        with (
            mock.patch.dict(os.environ, GITHUB_RUN_NUMBER="461"),
            mock.patch.object(earlier, "artifacts", side_effect=lambda name, **_: [item] if name == "proofs" else []),
            mock.patch.object(earlier, "get", return_value=json.dumps(info)),
            mock.patch.object(earlier, "listing", return_value=[{"name": "all tests", "conclusion": conclusion}]),
            mock.patch.object(library, "in_main", return_value=True),
        ):
            return proofs.find("proofs") is not None

    def refused(self, words, notice=False):
        with self.assertRaisesRegex(ValueError, words):
            self.compare()
        file = Path(f"{library.STOP}.txt")
        self.assertEqual(file.exists(), notice)
        file.unlink(missing_ok=True)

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
            self.assertEqual(sorted(self.said_of(name, "taken")), taken)
            self.assertLessEqual({*again, ENCODING}, {*self.said_of(name, "made")})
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
        self.refused(f"part {ORDERED} made {step}, but part {ORDERED} was offered another file with the same key", notice=True)

    def test_a_wrong_file_outside_the_tenth_goes_unseen(self):
        """This is what the rule accepts, for a crate that both jobs need. docs/WORKING.md says so."""
        _, [step, *_] = self.tenth(ORDERED)
        self.wrong[PLAIN, step] = b"wrong"
        self.all_four()
        self.compare()
        self.assertEqual(self.said_of(ORDERED, "taken")[step].archive, sha(b"wrong"))

    def test_a_file_that_was_damaged_as_it_was_unpacked_is_seen_even_outside_the_tenth(self):
        """The archive is the same in both jobs. Once only its hash was compared."""
        [step, *_] = [it for it in self.tenth(ORDERED)[1] if it.endswith(".theorem")]
        self.damaged.add((ORDERED, step))
        self.all_four()
        self.assertEqual(self.said_of(ORDERED, "taken")[step].archive, self.said_of(PLAIN, "made")[step].archive)
        self.refused(f"part {PLAIN} made {step}, but part {ORDERED} took another file with the same key", notice=True)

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
        self.refused(f"part {PLAIN} made {step}, but part {ORDERED} was offered another file with the same key", notice=True)

    def test_a_step_that_depends_on_the_loads_is_never_taken(self):
        """The assembler's isn't in the table. If it were, checked.sh would still not find it, or would refuse it."""
        self.all_four()
        self.assertNotIn(ENCODING, self.taken(ORDERED))
        os.chdir(self.root / "last")  # where nothing is made yet
        for key in (self.key(ENCODING, PLAIN), self.key(ENCODING, ORDERED)):
            given = {ENCODING: [key, sha(b"x"), 1]}
            with zipfile.ZipFile("given.zip", "w") as archive:
                archive.writestr("given.json", json.dumps(given))
                archive.writestr(f"{ENCODING}/{key}.tar", b"x")
            Path("steps").mkdir(exist_ok=True)
            # Alone it would be the tenth, and so not taken for that reason.
            with mock.patch.object(pairs, "tenth", return_value=set()):
                self.assertEqual(pairs.choose(Path("given.zip"), LINUX, "ordered", Path("steps")), 0)
                self.assertEqual([*Path("steps").iterdir()], [])
                with mock.patch.object(pairs, "table", return_value={ASSEMBLER: {"linux": 1}}):
                    self.assertEqual(pairs.choose(Path("given.zip"), LINUX, "ordered", Path("steps")), 1)
            shutil.rmtree("steps")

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
        made = self.said_of(ORDERED, "made")[ENCODING]
        self.assertEqual((made.key, made.archive), (self.key(ENCODING, ORDERED), sha(ENCODING.encode())))
        self.assertNotIn(ENCODING, self.said_of(ORDERED, "taken"))
        self.assertIsNotNone(step)

    def test_a_crate_that_came_to_depend_on_the_loads_is_named(self):
        """The table doesn't know that. The run is red only if too few steps of the tenth are left."""
        [_, step, *_] = self.tenth(ORDERED)[1]
        self.by_loads = {step}
        self.all_four()
        self.compare()
        self.named(step)

    def test_so_is_one_of_the_tenth(self):
        again, taken = self.tenth(ORDERED)
        self.by_loads = {again[0]}
        self.all_four()
        self.refused(f"{ORDERED} took {len(taken)} steps and made only {len(again) - 1} again with the same key")
        self.named(again[0])

    def named(self, step):
        what = f"::warning::{ORDERED} neither took these from {PLAIN} nor made them with the same key"
        self.assertIn(f"{what}. Take their crates out of arm64_shares.json: {step}\n", self.said.getvalue())
        self.assertEqual(self.said.getvalue().count("::warning::"), 1)

    def test_too_few_made_again(self):
        self.all_four()
        again, taken = self.tenth(ORDERED)
        self.assertEqual(len(again), min(count for count in range(99) if 10 * count >= count + len(taken)))
        self.compare()
        made = self.said_of(ORDERED, "made")
        for count, step in reversed([*enumerate(again)]):
            self.instead(ORDERED, step, made[step]._replace(key=sha(b"another key")))
            self.refused(rf"{ORDERED} took {len(taken)} steps and made only {count} again")

    def test_a_step_that_both_made_with_another_key_than_the_one_offered(self):
        """It says nothing about the file that was offered, which nobody has made again then."""
        self.all_four()
        again, taken = self.tenth(ORDERED)
        for name in (PLAIN, ORDERED):
            made = self.said_of(name, "made")[again[0]]
            other = made._replace(id="another1", key=sha(b"another key"), archive=sha(b"equal in both"))
            self.instead(name, again[0], made, other)
        self.compare()
        self.instead(ORDERED, again[0], other)
        self.refused(f"{ORDERED} took {len(taken)} steps and made only {len(again) - 1} again with the same key")

    def test_what_was_offered_counts_even_if_its_maker_s_report_got_lost_or_says_something_else(self):
        """A second attempt of the maker reports what it made then. Only who took the step still has the first file's hash."""
        [step, *_], _ = self.tenth(ORDERED)
        self.wrong[PLAIN, step] = b"wrong"
        self.all_four()
        self.instead(PLAIN, step, self.said_of(PLAIN, "made")[step]._replace(archive=sha(step.encode())))
        for _ in ("another file", "no report"):
            self.refused(f"made {step}, but part {ORDERED} was offered another file with the same key", notice=True)
            self.file(PLAIN).unlink(missing_ok=True)

    def test_what_was_offered_in_a_way_that_nobody_can_read(self):
        """The job's own report is there all the same, and the last job compares whatever else it has."""
        [step, *_], _ = self.tenth(ORDERED)
        self.wrong[PLAIN, step] = b"wrong"
        for name in pairs.JOBS:
            self.half(name)
        for name in pairs.JOBS:
            self.take(name)
            self.build(name, self.all_steps(name))
            if name == ORDERED:
                text = Path(f"offered-{name}.json").read_text()
                for wrong in (text[:-9], "5", "null"):
                    Path(f"offered-{name}.json").write_text(wrong)
                    with self.assertRaisesRegex(ValueError, "nothing says what it was offered"):
                        self.report(name)
                    self.assertIn(step, self.said_of(name, "made"))
            else:
                self.report(name)
        self.refused(f"part {PLAIN} made {step}, but part {ORDERED} made another file with the same key", notice=True)
        good = self.said_of(PLAIN, "made")[step]._replace(archive=sha(step.encode()), outputs={step: sha(step.encode())})
        self.instead(PLAIN, step, good)
        self.refused(f"loads-{ORDERED}.json: part {ORDERED} has no whole report")
        with self.assertRaisesRegex(ValueError, "nothing says what it was offered"):
            self.report(ORDERED)

    def test_a_step_that_its_maker_made_only_after_handing_over(self):
        """So it can't be what was taken, whatever its bytes."""
        self.all_four()
        made, step = self.said_of(PLAIN, "made"), self.tenth(ORDERED)[1][0]
        self.assertTrue(all(made[it].early for it in pairs.steps(LINUX, "plain") & {*made}))
        self.instead(PLAIN, step, made[step]._replace(early=False))
        self.refused(f"{ORDERED} took {step}, which {PLAIN} has to make with this key before its tests")

    def test_a_step_of_the_tenth_that_was_taken(self):
        [step, *_], _ = self.tenth(ORDERED)
        real = pairs.tenth
        with mock.patch.object(pairs, "tenth", side_effect=lambda offered: real(offered) - {step}):
            self.all_four()
        self.refused(f"{ORDERED} took {step}, which it had to make again")

    def test_a_step_that_was_never_offered_or_never_made(self):
        self.all_four()
        step, its = next(iter(self.said_of(ORDERED, "taken").items()))
        offered = json.loads(self.file(ORDERED).read_text())["offered"]
        whole = self.instead(ORDERED, step, its, offered=[it for it in offered if it[0] != step])
        self.refused(f"took {step}, which wasn't offered")
        self.file(ORDERED).write_text(whole)
        self.instead(PLAIN, step)
        self.refused(f"took {step}, which {PLAIN} has to make with this key")

    def test_a_report_that_is_missing_partial_or_unreadable(self):
        self.all_four()
        self.compare()
        file = self.file(ORDERED)
        data = json.loads(file.read_text())
        made = [it for it in data["steps"] if it[1] != "taken"]
        for broken, words in (
            (None, f"no report of {ORDERED}"),
            (json.dumps(data | {"whole": False, "steps": made}), "no whole report"),
            *((json.dumps({it: data[it] for it in data if it != name}), f"no `{name}`") for name in ("offered", "shared")),
            ("{", "faults in the reports"),
        ):
            with self.subTest(words=words):
                file.unlink(missing_ok=True)
                if broken:
                    file.write_text(broken)
                self.refused(words)
        self.assertNotIn("::warning::", self.said.getvalue(), "a job that failed lacks steps, whatever the table says")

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
        forget(self.root / PLAIN / "rattle")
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
        self.assertIn("aarch64-linux, plain loads. Shared nothing.", self.said.getvalue())
        for name in ("aarch64-macos-plain", "aarch64-macos-ordered"):
            os.chdir(self.root / name)
            self.build(name, [ENCODING])
            self.report(name, shared="")
        self.compare()
        self.assertNotIn("::warning::", self.said.getvalue())

    def test_one_deadline_covers_looking_pausing_and_loading(self):
        """Each takes as long as it may here. Too little time for a download starts none, and this job makes the steps itself."""
        now, seen = [0.0], []

        def pass_by(seconds):
            now[0] += seconds

        def download(item, path, seconds):
            seen.append(seconds)
            pass_by(min(seconds, proofs.DOWNLOAD_SECONDS))
            raise subprocess.TimeoutExpired("gh", seconds)

        os.chdir(self.root / ORDERED)
        busy = self.job(PLAIN)
        for most, loads in ((shares.ENOUGH + 1, 0), (200, 1), (600, 1), (900, 2), (5000, 2)):
            for delay in (5, 70):
                now[0], seen[:] = 0.0, []
                with (
                    mock.patch.object(shares.time, "monotonic", side_effect=lambda: now[0]),
                    mock.patch.object(shares.time, "sleep", side_effect=pass_by),
                    mock.patch.object(shares, "running", side_effect=lambda *_, delay=delay: pass_by(delay) or {"plain": 1}),
                    mock.patch.object(earlier, "listing", return_value=[self.item(f"given-{PLAIN}"), busy]),
                    mock.patch.object(proofs, "download", side_effect=download),
                ):
                    self.assertEqual(pairs.arrive(LINUX, "ordered", Path("steps"), most), 0)
                self.assertLessEqual(now[0], most + delay, "only the last look may end later")
                self.assertEqual(len(seen), loads, (most, delay))
                self.assertGreaterEqual(min(seen, default=shares.ENOUGH), shares.ENOUGH)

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
            json.loads(Path(f"offered-{ORDERED}.json").read_text()),
            [[step, self.key(step, PLAIN), sha(step.encode())] for step in sorted(it for its in self.tenth(ORDERED) for it in its)],
        )

    def test_an_offer_that_was_cut_off_spoils_nothing(self):
        """The job's limit ended it just as it wrote down what it was offered. So nothing has arrived, and it makes all itself."""
        self.half(PLAIN)
        self.half(ORDERED)
        real = Path.write_text

        def write_text(path, text, **how):
            if not path.name.startswith("offered-"):
                return real(path, text, **how)
            real(path, text[:9], **how)
            raise KeyboardInterrupt

        with mock.patch.object(Path, "write_text", write_text), self.assertRaises(KeyboardInterrupt):
            self.take(ORDERED)
        self.assertEqual(self.taken(ORDERED), {})
        self.build(ORDERED, self.all_steps(ORDERED))
        self.report(ORDERED)
        self.assertTrue(json.loads(self.file(ORDERED).read_text())["whole"])


class Unended(Run):
    """A step that one job proved, and that the other one began and didn't end: it was refused, died or was stopped."""

    def failed(self, name, fault=r"didn't end", **answers):
        with self.assertRaisesRegex(ValueError, fault):
            self.rest(name, "failure", **answers)

    def others(self, *names):
        for name in pairs.JOBS:
            if name not in names:
                self.rest(name)

    def test_a_step_of_the_tenth(self):
        [step, *_], _ = self.tenth(ORDERED)
        self.unended = {(ORDERED, step)}
        for name in pairs.JOBS:
            self.half(name)
        self.others(ORDERED)
        self.failed(ORDERED, f"{ORDERED}: {step} began with the key {self.key(step, ORDERED)} and didn't end")
        errors = json.loads(self.file(ORDERED).read_text())["errors"]
        self.assertEqual(errors, [f"{step} began with the key {self.key(step, ORDERED)} and didn't end"])
        self.assertIn(library.STOP, library.STOPS)
        began = f"part {ORDERED} began {step} and didn't end it, but part"
        key = f"with the same key {self.key(step, ORDERED)}"
        # The other job offered it, so it had proved it, whatever became of its report. And so it had if only the offer got lost.
        whole = self.file(PLAIN).read_text()
        for fields, text, why in (
            ({}, whole, f"{began} {ORDERED} was offered it {key}"),
            ({}, None, f"{began} {ORDERED} was offered it {key}"),
            ({"offered": []}, whole, f"{began} {PLAIN} made it {key}"),
        ):
            self.instead(ORDERED, "", **fields)
            self.file(PLAIN).unlink(missing_ok=True)
            if text:
                self.file(PLAIN).write_text(text)
            self.refused(why, notice=True)
        # With another key it is another question.
        self.instead(ORDERED, step, self.said_of(ORDERED, "began")[step]._replace(key="e" * 64))
        self.refused(f"part {ORDERED} has no whole report")

    def test_a_step_that_refused_the_file_that_arrived(self):
        """It is outside the tenth, but the file was damaged. So the step runs, and isn't proved here."""
        _, [step, *_] = self.tenth(ORDERED)
        for name in pairs.JOBS:
            self.half(name)
        self.others(ORDERED)
        os.chdir(self.root / ORDERED)
        self.take(ORDERED)
        [arrived] = Path("rattle", shares.TAKEN, step).iterdir()
        arrived.unlink()
        self.unended = {(ORDERED, step)}
        self.build(ORDERED, self.all_steps(ORDERED))
        with self.assertRaisesRegex(ValueError, f"{step} began"):
            self.report(ORDERED, "failure")
        self.refused(f"part {ORDERED} began {step}", notice=True)

    def test_the_maker_refuses_what_the_other_job_then_proves(self):
        step = next(it for it in sorted(pairs.steps(LINUX, "plain")) if it.endswith("theorem"))
        self.unended = {(PLAIN, step)}
        for name in pairs.JOBS:
            self.half(name)
        self.assertIn(f"{LINUX} with plain loads doesn't give {step}, which didn't end.", self.said.getvalue())
        self.others(PLAIN)
        offered = json.loads((self.root / ORDERED / f"offered-{ORDERED}.json").read_text())
        others = pairs.steps(LINUX, "plain") & {*self.all_steps(PLAIN)} - {step}
        self.assertEqual({it[0] for it in offered}, others, "all others are given")
        self.failed(PLAIN)
        self.refused(f"part {PLAIN} began {step}", notice=True)

    def test_each_step_that_did_not_end_is_looked_at_in_each_report(self):
        """One that nobody proved comes first, and with it another key. The maker's report got lost, so only the offer shows it."""
        self.all_four()
        for name in (PLAIN, ORDERED):
            with self.subTest(name=name):
                which, other = self.tenth(name)[0][0], pairs.JOBS[name]
                began = [row("began", which, key) for key in ("e" * 64, self.key(which, name), "f" * 64)]
                whole = self.instead(name, which, row("began", "a/a.theorem", "e" * 64), *began)
                others = self.file(other).read_text()
                self.file(other).unlink()
                self.refused(f"{name} began {which} and didn't end it, but part {name} was offered it with", notice=True)
                self.file(name).write_text(whole)
                self.file(other).write_text(others)

    def test_what_neither_job_proves_leaves_no_notice(self):
        """So a proof that this commit breaks stops no other run."""
        step = next(it for it in sorted(pairs.steps(LINUX, "plain")) if it.endswith("theorem"))
        self.unended = {(PLAIN, step), (ORDERED, step)}
        for name in pairs.JOBS:
            self.half(name)
        self.others(PLAIN, ORDERED)
        self.failed(PLAIN)
        self.failed(ORDERED)
        self.refused("no whole report")

    def test_a_step_of_the_tenth_that_never_began_leaves_no_notice(self):
        """Something before it failed. If all else passed, this job doesn't need it any more, so the table is wrong."""
        [step, *_], _ = self.tenth(ORDERED)
        for name in pairs.JOBS:
            self.half(name)
        self.others(ORDERED)
        os.chdir(self.root / ORDERED)
        self.take(ORDERED)
        self.build(ORDERED, [it for it in self.all_steps(ORDERED) if it != step])
        self.report(ORDERED, "failure")
        self.refused(f"part {ORDERED} has no whole report")
        self.report(ORDERED, "success")
        self.refused(f"{ORDERED} took .* steps and made only .* again with the same key. Correct arm64_shares.json")


class BesideAnArchive(Run):
    """Only one job of a system found an earlier archive. It took nothing from the other one, and gave it nothing."""

    failed, others = Unended.failed, Unended.others

    def found(self, name, took=(), dies=()):
        """It takes these from the archive, makes the rest, and doesn't come to the end of those in `dies`."""
        os.chdir(self.root / name)
        self.unended = {(name, step) for step in dies}
        steps = self.all_steps(name)
        self.build(name, [step for step in steps if step not in took])
        older = Path("rattle", kept_proofs.KEPT)
        older.mkdir()
        sample = {f"{self.key(ENCODING, name)}.tar": sha(ENCODING.encode())}  # made again, and equal
        (older / "sample.json").write_text(json.dumps(sample))
        for step in took:
            key, data = self.key(step, name), self.kept.get((name, step), step.encode())
            (older / f"{key}.tar").write_bytes(data)
            leave(Path("rattle"), "taken", step, key, data, configuration="k8-fastbuild")
        tested = "failure" if dies else "success"
        ends = self.assertRaisesRegex(ValueError, "didn't end") if dies else contextlib.nullcontext()
        with ends, mock.patch.dict(os.environ, FOUND=library.digest(older / "sample.json")):  # as its lookup said
            proofs.compare(*name.rsplit("-", 1), tested)
        # This run is the first that knows this step, so the job's own comparison has nothing to say.
        self.assertFalse(Path(f"disagreement-{name}.txt").exists())
        with self.assertRaisesRegex(ValueError, "didn't end") if dies else contextlib.nullcontext():
            self.report(name, tested, shared="")
        self.unended = set()

    def shares_alone(self, name, dies=()):
        self.unended = {(name, step) for step in dies}
        self.half(name)
        if dies:
            self.failed(name)
        else:
            self.rest(name)
        self.unended = set()

    def start_again(self):
        os.chdir(self.root)
        self.artifacts.clear()
        for name in (PLAIN, ORDERED, "last"):
            shutil.rmtree(name)
            for file in ("rattle/build/rattle", "rattle/bazel/checked.sh"):
                Path(name, file).parent.mkdir(parents=True)
                Path(name, file).write_bytes(b"the same in all")
            Path(name, "rattle", kept_proofs.BEGUN).mkdir()

    def macos(self):
        for name in ("aarch64-macos-plain", "aarch64-macos-ordered"):
            self.half(name)
        self.others(PLAIN, ORDERED)

    def setUp(self):
        super().setUp()
        self.both = sorted(pairs.steps(LINUX, "plain") & {*self.all_steps(PLAIN)})

    def test_both_prove_all(self):
        self.found(PLAIN, took=self.both[3:9])
        self.shares_alone(ORDERED)
        self.macos()
        self.compare()
        self.assertNotIn("::warning::", self.said.getvalue())
        self.assertNotIn("add their crates", self.said.getvalue())

    def test_the_other_job_proved_what_this_one_did_not_end(self):
        for name in (PLAIN, ORDERED):
            with self.subTest(name=name):
                self.found(name, took=self.both[3:9], dies=self.both[:2])
                self.shares_alone(pairs.JOBS[name], dies=self.both[:1])  # nobody proves the first one
                made = f"but part {pairs.JOBS[name]} made it"
                self.refused(f"part {name} began {self.both[1]} and didn't end it, {made}", notice=True)
                self.start_again()

    def test_this_job_made_what_the_other_one_did_not_end(self):
        self.found(PLAIN, took=self.both[3:9])
        self.shares_alone(ORDERED, dies=[self.both[0]])
        self.refused(f"part {ORDERED} began {self.both[0]} and didn't end it, but part {PLAIN} made it", notice=True)

    def test_this_job_took_what_the_other_one_did_not_end(self):
        """An earlier run proved it. The other job can't know that, since it found no archive."""
        self.found(PLAIN, took=self.both[3:9])
        self.shares_alone(ORDERED, dies=[self.both[4]])
        step, key = self.both[4], self.key(self.both[4], PLAIN)
        took = f"but part {PLAIN} took it from an earlier run with the same key {key}"
        self.refused(f"part {ORDERED} began {step} and didn't end it, {took}", notice=True)

    def test_each_step_that_an_earlier_run_proved_is_looked_at_in_each_report(self):
        for name in (PLAIN, ORDERED):
            with self.subTest(name=name):
                self.found(name, took=self.both[3:9])
                other, which = pairs.JOBS[name], self.both[4]
                self.shares_alone(other)
                began = [row("began", which, key) for key in ("e" * 64, self.key(which, name), "f" * 64)]
                self.instead(other, which, row("began", "a/a.theorem", "e" * 64), *began)
                took = f"but part {name} took it from an earlier run"
                self.refused(f"part {other} began {which} and didn't end it, {took}", notice=True)
                self.instead(other, which, began[0], whole=True)  # nobody proved that, but it can't be whole, as it says
                self.refused(f"^3 faults in the reports. loads-{other}.json: part {other} has no whole report")
                self.start_again()

    def test_a_proof_that_the_commit_breaks_leaves_no_notice(self):
        self.found(PLAIN, took=self.both[3:9], dies=self.both[:1])
        self.shares_alone(ORDERED, dies=self.both[:1])
        self.macos()
        self.refused("no whole report")

    def test_different_files_for_one_key(self):
        self.wrong[PLAIN, self.both[0]] = b"wrong"
        self.found(PLAIN, took=self.both[3:9])
        self.shares_alone(ORDERED)
        self.refused(f"part {PLAIN} made {self.both[0]}, but part {ORDERED} made another file with the same key", notice=True)

    def test_a_receipt_that_nobody_can_read(self):
        self.found(PLAIN)
        self.assertTrue(json.loads(Path(f"loads-{PLAIN}.json").read_text())["whole"])
        Path("rattle", kept_proofs.BEGUN, "odd").touch()
        with self.assertRaisesRegex(ValueError, "unreadable receipt odd"):
            self.report(PLAIN, shared="")
        self.shares_alone(ORDERED)
        self.macos()
        self.refused(f"part {PLAIN} has no whole report")

    def test_another_file_in_the_archive_than_the_other_job_made(self):
        """Nobody made the archive's step again in this job, since it wasn't in the sample. But the other job made it."""
        step = self.both[4]
        for name, other in ((PLAIN, ORDERED), (ORDERED, PLAIN)):
            for old in (True, False):
                with self.subTest(name=name, old_one_is_wrong=old):
                    self.kept, self.wrong = ({(name, step): b"wrong"}, {}) if old else ({}, {(other, step): b"wrong"})
                    self.found(name, took=self.both[3:9])
                    self.shares_alone(other)
                    did = {name: "took {} from an earlier run", other: "made {}"}
                    first, second = sorted(did)  # as the last job reads them
                    why = f"part {second} {did[second].format(step)}, but part {first} {did[first].format('another file')}"
                    self.refused(f"^{why} with the same key {self.key(step, name)}", notice=True)
                    # The fresh job has packed its file for later runs by now.
                    self.assertTrue(any((self.root / other / "rattle" / proofs.FOLDER).iterdir()))
                    self.assertFalse(self.later("failure"))
                    self.start_again()

    def test_two_archives_with_different_files(self):
        step = self.both[4]
        self.kept = {(ORDERED, step): b"wrong"}
        self.found(PLAIN, took=self.both[3:9])
        self.found(ORDERED, took=self.both[4:6])
        self.refused(f"took {step} from an earlier run, but part {ORDERED} took another file from an earlier run", notice=True)

    def test_a_file_from_an_archive_is_no_copy_made_in_this_run(self):
        """Even if its bytes are right. What a job takes from the other one has to have been made there in this run."""
        step = min({*self.both} - pairs.tenth({*self.both}))
        self.found(PLAIN, took=[step])
        self.shares_alone(ORDERED)
        self.macos()
        made = self.said_of(ORDERED, "made")[step]
        taken = made._replace(what="taken", early=False)
        offered = {it: [it, self.key(it, PLAIN), sha(it.encode())] for it in self.both}
        self.instead(ORDERED, step, taken, offered=[*offered.values()])
        self.refused(f"^1 faults in the reports. {ORDERED} took {step}, which {PLAIN} has to make with this key")
        offered[step][2] = sha(b"wrong")
        self.instead(ORDERED, step, taken._replace(archive=sha(b"wrong")), offered=[*offered.values()])
        self.refused(f"{PLAIN} took {step} from an earlier run, but part {ORDERED} was offered another file", notice=True)

    def test_a_report_that_does_not_say_which_file_of_the_archive_it_used(self):
        self.found(PLAIN, took=self.both[3:9])
        self.shares_alone(ORDERED)
        self.macos()
        step = self.both[4]
        taken = self.said_of(PLAIN, "taken")[step]
        whole = self.instead(PLAIN, step, 1, {"a/a.theorem": 1}, taken._replace(archive=sha(b"wrong")), offered=[1], errors=None)
        self.refused(f"{PLAIN} took {step} from an earlier run, but part {ORDERED} made another file", notice=True)
        for wrong in ("", "x", None, [sha(b"")]):
            self.file(PLAIN).write_text(whole)
            self.instead(PLAIN, step, taken._replace(archive=wrong))
            self.refused(f"loads-{PLAIN}.json: unreadable step .*{step}")
        # Only the receipt says which file was used. What lies there in the end may be another.
        os.chdir(self.root / PLAIN)
        for receipt in Path("rattle", kept_proofs.BEGUN).glob("*.taken"):
            receipt.unlink()
        with self.assertRaisesRegex(ValueError, "has a record that no receipt speaks of"):
            self.report(PLAIN, shared="")
        self.refused(f"part {PLAIN} has no whole report")

    def lookup_failed(self, name, dies=()):
        """GitHub stalled, and what had arrived of the archive is still there. tests.yml says checked=run, which never reads it."""
        os.chdir(self.root / name)
        Path("rattle", kept_proofs.KEPT).mkdir()
        Path("rattle", kept_proofs.KEPT, f"{self.key(self.both[4], name)}.tar").write_bytes(b"cut off")
        self.unended = {(name, step) for step in dies}
        self.build(name, self.all_steps(name))
        with self.assertRaisesRegex(ValueError, "didn't end") if dies else contextlib.nullcontext():
            self.report(name, "failure" if dies else "success", shared="")
        self.unended = set()

    def test_a_job_whose_lookup_failed_reports_all_the_same(self):
        self.lookup_failed(PLAIN)
        self.shares_alone(ORDERED)
        self.macos()
        self.compare()
        self.assertEqual((sorted(self.said_of(PLAIN, "made")), self.said_of(PLAIN, "taken")), (sorted(self.all_steps(PLAIN)), {}))

    def test_a_refusal_after_a_failed_lookup_leaves_the_notice(self):
        """A second attempt of this job may pass. Without the notice nobody would hear of the first one."""
        for name in (PLAIN, ORDERED):
            with self.subTest(name=name):
                self.lookup_failed(name, dies=[self.both[0]])
                self.shares_alone(pairs.JOBS[name])
                made = f"but part {pairs.JOBS[name]} made it"
                self.refused(f"part {name} began {self.both[0]} and didn't end it, {made}", notice=True)
                self.start_again()

    def shares_nothing(self, name):
        """Its run hands nothing over, and it found no archive. It makes all and packs that for later runs."""
        os.chdir(self.root / name)
        Path("rattle", kept_proofs.KEPT).mkdir()
        self.build(name, self.all_steps(name))
        proofs.compare(*name.rsplit("-", 1), "success")
        self.report(name, shared="")

    def made_again(self, name):
        """As the one above, started again. It looks for no archive and leaves none."""
        os.chdir(self.root / name)
        with mock.patch.dict(os.environ, GITHUB_RUN_ATTEMPT="2"):
            self.build(name, self.all_steps(name))
            self.report(name, shared="")

    def test_jobs_that_share_nothing_are_compared_all_the_same(self):
        """As on a large machine, or after a disagreement. Once a green run could pack two different proofs of one key."""
        step, key = self.both[4], self.key(self.both[4], PLAIN)
        self.wrong = {(PLAIN, step): b"wrong"}
        ways = (self.shares_nothing, self.made_again, self.lookup_failed)
        for one, other in itertools.combinations_with_replacement(ways, 2):
            with self.subTest(one=one.__name__, other=other.__name__):
                one(PLAIN)
                other(ORDERED)
                self.assertFalse([*self.root.rglob("disagreement-*")], "each job sees only its own")
                self.refused(f"part {PLAIN} made {step}, but part {ORDERED} made another file with the same key {key}", notice=True)
                self.start_again()
        self.wrong = {}
        for name in pairs.JOBS:
            self.shares_nothing(name)
            self.assertEqual(len([*Path("rattle", proofs.FOLDER).iterdir()]), len(self.all_steps(name)))
        said = len(self.said.getvalue())
        self.compare()
        self.assertEqual(self.said.getvalue()[said:], "")

    def test_two_files_for_one_key_in_an_archive_and_from_here(self):
        """Two configurations can have the same step and key. Neither file may take the place of the other."""
        self.found(PLAIN, took=self.both[3:9])
        self.shares_alone(ORDERED)
        self.macos()
        step, rattle = self.both[4], self.root / PLAIN / "rattle"
        key = self.key(step, PLAIN)
        for what, did in (("taken", "took {} from an earlier run"), ("made", "made {}")):
            os.chdir(self.root / PLAIN)
            it = leave(rattle, what, step, key, b"another")
            self.report(PLAIN, shared="")
            self.refused(f"part {PLAIN} {did.format(step)}, but part {ORDERED} made another file with the same key", notice=True)
            shutil.rmtree(rattle / "bazel-out/k8-opt")
            for file in (rattle / kept_proofs.BEGUN).glob(f"{it.id}.*"):
                file.unlink()

    def test_a_job_without_zstd_says_so(self):
        """Then it has no keys, so nobody can compare its steps. But each that didn't end is known."""
        os.chdir(self.root / PLAIN)
        for step in self.all_steps(PLAIN):
            leave(Path("rattle"), "made", step, configuration="k8-fastbuild")
        self.report(PLAIN, shared="")
        self.shares_alone(ORDERED)
        self.macos()
        self.compare()
        self.assertIn(f"::warning::{PLAIN} made no step with a key", self.said.getvalue())
        os.chdir(self.root / PLAIN)
        leave(Path("rattle"), "began", "a/a.theorem")
        with self.assertRaisesRegex(ValueError, f"{PLAIN}: a/a.theorem began with no key and didn't end"):
            self.report(PLAIN, "failure", shared="")

    def test_a_job_that_lost_one_receipt_is_not_whole(self):
        """Whatever its mode is. Once only the x86-64 parts looked for the receipt of each file without a key."""
        os.chdir(self.root / PLAIN)
        rattle, steps = Path("rattle"), ["a/a.theorem", "b/b.theorem"]
        for step in steps:
            (rattle / step).parent.mkdir()
            (rattle / step).with_name("BUILD.bazel").touch()
            it = leave(rattle, "made", step, configuration="k8-fastbuild")
        self.report(PLAIN, shared="")
        self.assertTrue(json.loads(self.file(PLAIN).read_text())["whole"])
        for what in ("began", "made"):
            (rattle / kept_proofs.BEGUN / f"{it.id}.{what}").unlink()
        for shared in ("", "yes"):
            with self.assertRaisesRegex(ValueError, f"{PLAIN}: bazel-out/k8-fastbuild/bin/b/b.theorem has no receipt"):
                self.report(PLAIN, shared=shared)

    def test_a_job_that_left_no_receipts_is_never_whole(self):
        os.chdir(self.root / PLAIN)
        Path("rattle", kept_proofs.BEGUN).rmdir()
        with self.assertRaisesRegex(ValueError, "nothing says which steps began"):
            self.report(PLAIN, shared="")

    def test_four_jobs_without_one_receipt_are_not_green(self):
        """The folder for them is there before any step runs, so that it is empty once passed for a job without zstd."""
        for name in pairs.JOBS:
            os.chdir(self.root / name)
            self.build(name, self.all_steps(name))
            forget(Path("rattle"))
            for record in [*Path("rattle/bazel-out").rglob("*.record")]:
                shutil.rmtree(record)  # as without zstd
            with self.assertRaisesRegex(ValueError, f"{name}: no receipt says that this job made a proof"):
                self.report(name, shared="")
        self.refused("^8 faults in the reports. loads-aarch64-linux-ordered.json: it made no proof")


class Again(Run):
    def test_the_maker_runs_again(self):
        """It hands nothing over then, but its report shows again what it made."""
        self.all_four()
        for right in (True, False):
            shutil.rmtree(self.root / PLAIN)
            for file in ("rattle/build/rattle", "rattle/bazel/checked.sh"):
                (self.root / PLAIN / file).parent.mkdir(parents=True)
                (self.root / PLAIN / file).write_bytes(b"the same in all")
            (self.root / PLAIN / "rattle" / kept_proofs.BEGUN).mkdir()
            _, [step, *_] = self.tenth(ORDERED)
            self.wrong = {} if right else {(PLAIN, step): b"other"}
            with mock.patch.dict(os.environ, GITHUB_RUN_ATTEMPT="2"):
                self.prove(PLAIN)
                self.build(PLAIN, self.all_steps(PLAIN))
                self.report(PLAIN)
            self.assertFalse(Path("outputs").exists(), "no later run may take this")
            if right:
                self.compare()
            else:
                self.refused(f"part {PLAIN} made {step}, but part {ORDERED} was offered another file", notice=True)

    def test_all_four_run_again(self):
        with mock.patch.dict(os.environ, GITHUB_RUN_ATTEMPT="2"):
            for name in pairs.JOBS:
                self.prove(name)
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
            for folder in ("bazel-out", shares.TAKEN, proofs.FOLDER):
                shutil.rmtree(Path("rattle", folder))
            forget(Path("rattle"))
            Path("outputs").unlink()
            Path("rattle", "build/checked").mkdir()
            self.build(name, self.all_steps(name))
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

    def test_an_older_answer_never_counts_as_one_of_this_run(self):
        """A receipt doesn't say where a step came from. So the report wants its file among those that arrived in this run."""
        for name in pairs.JOBS:
            self.half(name)
        os.chdir(self.root / ORDERED)
        self.take(ORDERED)
        self.build(ORDERED, self.all_steps(ORDERED))
        [arrived] = Path("rattle", shares.TAKEN, self.tenth(ORDERED)[1][0]).iterdir()
        older = Path("rattle", kept_proofs.KEPT)  # where an archive of an earlier run is unpacked
        older.mkdir()
        arrived.rename(older / arrived.name)
        with self.assertRaises(FileNotFoundError):
            self.report(ORDERED)
        self.assertEqual(self.archive(ORDERED), {})

    def test_a_red_run_supplies_nothing(self):
        """A wrong file of the tenth is in the archive too, but `all tests` is red then."""
        [step, *_], _ = self.tenth(ORDERED)
        self.wrong[PLAIN, step] = b"wrong"
        self.all_four()
        self.assertIn(b"wrong", self.archive(PLAIN).values())
        self.refused("was offered another file with the same key", notice=True)
        self.assertEqual([self.later(conclusion) for conclusion in ("failure", "success")], [False, True])

    def test_a_job_that_finds_an_archive_says_so(self):
        """Without a word for it, the job would look like one that has to share. The word is the hash of the list of its sample."""
        os.chdir(self.root / PLAIN)
        item = self.item("proofs") | {"workflow_run": {"id": 6, "head_sha": "d" * 40}}
        for found, said in ((None, ""), (item, f"found={'5' * 64}\n")):
            with (
                mock.patch.object(proofs, "find", return_value=found),
                mock.patch.object(proofs, "download"),
                mock.patch.object(proofs, "unpack", return_value=(2, 1, "5" * 64)),
            ):
                proofs.get(LINUX, "plain")
            self.assertEqual(Path("outputs").read_text() if Path("outputs").exists() else "", said)
            shutil.rmtree("rattle/build/checked")


class Workflow(Run):
    """What tests.yml does with the script. GitHub gives an empty word for a name that is wrong, so these look at names too."""

    def setUp(self):
        super().setUp()
        self.text = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        self.jobs, _, self.last = self.text.partition("\n  arm64:\n")[2].partition("\n  all-tests:\n")
        self.last, _, self.both = self.last.partition("\n  both-ways:\n")  # which is the last job of another kind of run
        self.matrix = re.findall(r"- target: (\S+)\n +loads: (\S+)\n", self.jobs)

    def step(self, name, text=None):
        text = text or self.jobs
        self.assertEqual(text.count(f"      - name: {name}\n"), 1, name)
        return text.partition(f"      - name: {name}\n")[2].partition("\n      - ")[0]

    def condition(self, name, text=None):
        [found] = re.findall(r"(?ms)^        if: (?:>-\n +)?\$\{\{ (.*?) \}\}$", self.step(name, text))
        return " ".join(found.split())

    def test_the_script_knows_the_jobs_and_their_names(self):
        self.assertEqual({f"{target}-{loads}" for target, loads in self.matrix}, {*pairs.JOBS})
        self.assertEqual(len(self.matrix), 4)
        self.assertIn("    name: arm64 (${{ matrix.target }}, ${{ matrix.loads }} loads)", self.jobs)
        for name, prefix in ((pairs.HANDING, "given"), ("Keep that for the last job", "loads")):
            self.assertIn(f"\n          name: {prefix}-${{{{ matrix.target }}}}-${{{{ matrix.loads }}}}\n", self.step(name))
        self.assertIn(f"\n          path: rattle/{shares.GIVEN}\n", self.step(pairs.HANDING))
        self.assertIn("\n    needs: [compiler, compile-antt]\n", self.jobs)
        self.assertIn("\n      actions: read ", self.jobs)
        for action in ("give", "take", "report"):
            call = f"arm64_shares.py {action} ${{{{ matrix.target }}}} ${{{{ matrix.loads }}}}"
            self.assertEqual(self.jobs.count(call), 1, action)

    def test_a_job_shares_only_in_a_run_that_does_and_without_an_earlier_archive(self):
        self.assertEqual(
            self.condition("Share with the job with the other loads, unless an earlier run has the proofs"),
            "needs.compiler.outputs.sharing && steps.earlier.outcome != 'failure' && !steps.earlier.outputs.found",
        )
        share = "steps.sharing.outputs.share"
        self.assertEqual(self.condition("Prove this job's half"), share)
        self.assertEqual(self.condition("Take the other half, but for a tenth"), f"{share} && github.run_attempt == 1")
        self.assertEqual(self.condition("Pack it for the job with the other loads"), f"{share} && github.run_attempt == 1")
        self.assertEqual(self.condition(pairs.HANDING), "steps.given.outputs.given")
        # The other job then makes these itself. Without this line the job would end red before it proved its other steps.
        self.assertIn("\n        continue-on-error: true\n", self.step(pairs.HANDING))
        for step, count in (("sharing", 1), ("given", 1), ("reported", 1), ("earlier", 1), ("prove", 1)):
            self.assertEqual(self.jobs.count(f"\n        id: {step}\n"), count, step)

    def test_a_job_without_zstd_asks_for_no_keys_at_any_attempt(self):
        """Only the first attempt looks for an archive, and stops there without it. At a second one, these lines alone decide."""
        os.chdir(self.root / PLAIN)
        for zstd, said, mode in (("yes", "share=yes\n", "run"), ("", "", "note")):
            self.assertEqual(self.sharing(zstd=zstd, earlier="skipped"), (0, said))
            shared = said.strip().removeprefix("share=")
            _, whole = self.asked(LINUX, "plain", SHARED=shared, EARLIER="skipped", ZSTD=zstd)
            self.assertEqual([word for word in whole if "checked=" in word], [f"--define=checked={mode}"])

    def sharing(self, *, zstd="yes", earlier="success"):
        """How the step ends that decides whether this job shares, and what it says, by the workflow's own lines."""
        step = self.step("Share with the job with the other loads, unless an earlier run has the proofs")
        self.assertIn("\n          EARLIER: ${{ steps.earlier.outcome }}\n", step)
        said = "command() { [[ $* = '-v zstd' && $ZSTD ]]; }\n" + step.partition("        run: |\n")[2]
        Path("outputs").write_text("")
        clean = {"PATH": os.environ["PATH"], "GITHUB_OUTPUT": "outputs", "ZSTD": zstd, "EARLIER": earlier}
        ran = REALLY_RUN(["bash", "-eo", "pipefail", "-c", said], env=clean, capture_output=True, text=True)
        return ran.returncode, Path("outputs").read_text()

    def test_a_job_whose_lookup_left_proofs_and_no_answer_is_red_before_it_shares(self):
        """It would never compare them. An attempt without a lookup leaves no folder, and one that found nothing an empty one."""
        os.chdir(self.root / PLAIN)
        checked = Path("rattle", kept_proofs.KEPT)
        shutil.rmtree(checked, ignore_errors=True)
        self.assertEqual(self.sharing(earlier="skipped"), (0, "share=yes\n"))
        checked.mkdir()
        self.assertEqual(self.sharing(), (0, "share=yes\n"))
        for left in ("sample.json", f"{'a' * 64}.tar"):
            (checked / left).touch()
            self.assertEqual(self.sharing(), (1, ""))
            (checked / left).unlink()

    def test_each_job_of_a_branch_reports_and_the_last_one_always_compares(self):
        always = "!cancelled() && env.REPORTS"
        reporting = self.step("Record which steps this job made and which it took")
        self.assertEqual(self.condition("Record which steps this job made and which it took"), always)
        # Without the word a job says that it shared nothing. Then the last job has nothing to compare, and is green.
        self.assertIn("\n          SHARED: ${{ steps.sharing.outputs.share }}\n", reporting)
        self.assertTrue(reporting.partition("\n        run: ")[2].splitlines()[0].endswith(' "$TESTED" "$SHARED"'))
        self.assertEqual(self.condition("Keep that for the last job"), always)
        self.assertIn("\n          overwrite: true", self.step("Keep that for the last job"))
        self.assertNotIn("overwrite", self.step(pairs.HANDING))
        branch = "github.ref_type == 'branch' && github.ref_name != 'main'"
        self.assertEqual(self.jobs.count(f"\n      REPORTS: ${{{{ {branch} && 'yes' || '' }}}}\n"), 1)
        checked = f"!cancelled() && steps.checkout.outcome == 'success' && {branch}"
        for name in (
            "Get what the ARM64 jobs made and took",
            COMPARES,
        ):
            self.assertEqual(self.condition(name, self.last), checked)
            self.assertNotIn("continue-on-error", self.step(name, self.last))
        self.assertIn("\n          pattern: loads-*\n          path: loads\n", self.last)
        self.assertIn("run: python3 tools/ci/arm64_shares.py compare loads", self.last)
        self.assertRegex(self.last, r"(?m)^    needs: .*\barm64\b")

    def value(self, text, known):
        """What GitHub makes of an expression. There a name that is wrong is an empty word, and here an error."""
        text = re.sub(r"[a-z]+(?:\.\w+)+|[a-z]+\(\)", lambda word: repr(known[word[0]]), text)
        return eval(re.sub(r"!(?!=)", "not ", text.replace("&&", "and").replace("||", "or")), {})

    def runs(self, name, known, text=None):
        return bool(self.value(self.condition(name, text), known))

    def way(self, *, kind, branch, machine, allowed, attempt, lookup, zstd):
        """Which comparisons run, in the words of the tables, for a run and one of its ARM64 jobs, by the workflow's own lines."""
        known = {"github.ref_type": kind, "github.ref_name": branch, "github.run_attempt": 1, "inputs.machine": machine}
        known |= {"cancelled()": False, "needs.test.result": "success", "inputs.both_ways": ""}
        share = self.runs("Have the test jobs hand each other proofs, unless two differed lately", known, self.text)
        sharing = "yes" if share and allowed else ""
        known |= {"needs.compiler.outputs.sharing": sharing, "github.run_attempt": attempt}
        # The job for ARM64.
        [reports] = re.findall(r"\n      REPORTS: \$\{\{ (.*) \}\}\n", self.jobs)
        known["env.REPORTS"] = reports = self.value(reports, known)
        outcome = "skipped"
        if self.runs("Look for this compiler's target proofs in a full run that reached main", known):
            outcome = "success" if zstd and lookup != "fails" else "failure"
        found = "5" * 64 if outcome == "success" and lookup == "finds one" else ""
        known |= {"steps.earlier.outcome": outcome, "steps.earlier.outputs.found": found}
        share = ""
        if self.runs("Share with the job with the other loads, unless an earlier run has the proofs", known):
            share = self.sharing(zstd=zstd, earlier=outcome)[1].strip().removeprefix("share=")
        known["steps.sharing.outputs.share"] = share
        _, whole = self.asked(LINUX, "plain", SHARED=share, EARLIER=outcome, REPORTS=reports, ZSTD=zstd)
        [mode] = [word.rpartition("=")[2] for word in whole if "checked=" in word]
        itself = self.runs("Compare the target proofs made again", known)
        reports = ("Record which steps this job made and which it took", "Keep that for the last job")
        reported = [self.runs(step, known) for step in reports]
        # The last job, if all others are green and if one is red.
        steps = {
            "Require a fresh match for each library step taken": "`shared_library.py`",
            "Require two equal copies made in this run for each step taken": "`shares.py`",
            COMPARES: "`arm64_shares.py`",
        }
        ends = []
        for known["success()"] in (True, False):
            known["steps.checkout.outcome"] = "success" if self.runs("Get the commit", known, self.last) else "skipped"
            ends.append([script for step, script in steps.items() if self.runs(step, known, self.last)])
            reported.append(self.runs("Get what the ARM64 jobs made and took", known, self.last))
        self.assertEqual(*ends)
        *parts, last = ends[0] or ["none"]
        arm64 = last == steps[COMPARES]
        parts += [] if arm64 else [last]
        self.assertEqual({*reported}, {arm64}, "a report that nobody makes, keeps, gets or compares")
        run = {"main": "`main`", "work": "A branch", "v1": "A tag"}[branch]
        if branch == "work":
            run += ", on a large machine" if machine else ", and the parts share" if sharing else ", and they share nothing"
        elif kind == "tag" or machine:
            run = "A tag, or `main` on a large machine"
        run = (run, *(parts or ["none"]), last if arm64 else "none")
        if not arm64:
            self.assertEqual((mode, itself), ("off", False), "it keeps or takes proofs that nobody compares")
            return run, None
        its = "and the parts share" if sharing else "and they share nothing"
        job = {"skipped": f"Started again, {its}", "failure": "Its search failed"}.get(outcome, f"Found none, {its}")
        job = "Has no `zstd`" if not zstd else "Found an earlier archive" if found else job
        by = "by key, with the rules on makers and the tenth" if share else "by key"
        by = by if mode in ("targets", "run") else "nothing, since its steps have no key. The run warns of it"
        return run, (job, f"`{mode}`", "`target_proofs.py`" if itself else "none", by)

    def test_the_tables_of_the_threat_model_say_which_comparison_runs(self):
        """For each way that a full run and a job can go. Once two ARM64 jobs could pack what nobody compared."""
        text = (ROOT / "rattle/docs/THREAT_MODEL.md").read_text(encoding="utf-8")
        text = text.partition("\n#### Which comparison of proofs runs in Tests\n")[2].partition("\n[`./dev merge")[0]
        tables = re.findall(r"(?:\|.*\n)+", re.sub(r"\[(.*?)\]\(.*?\)", r"\1", text))
        told = [[tuple(line.strip("| ").split(" | ")) for line in table.splitlines()[2:]] for table in tables]
        os.chdir(self.root / PLAIN)
        Path("rattle", kept_proofs.KEPT).mkdir()
        ways = {
            "kind, branch": (("branch", "work"), ("branch", "main"), ("tag", "v1")),
            "machine": ("", "large"),
            "allowed": (True, False),
            "attempt": (1, 2),
            "lookup": ("finds one", "finds none", "fails"),
            "zstd": ("yes", ""),
        }
        runs, jobs = {}, {}
        for (kind, branch), *others in itertools.product(*ways.values()):
            how = {"kind": kind, "branch": branch} | dict(zip([*ways][1:], others, strict=True))
            with self.subTest(**how):
                run, job = self.way(**how)
                self.assertEqual(runs.setdefault(run[0], run), run)
                if job:
                    self.assertEqual(jobs.setdefault(job[0], job), job)
        self.assertEqual([sorted(table) for table in told], [sorted(table.values()) for table in (runs, jobs)])

    def test_a_run_that_asks_both_ways_compares_its_jobs_by_the_same_steps(self):
        """And it takes nothing from an earlier run."""
        for name in (
            "Get the results",
            "Require two equal copies made in this run for each step taken",
            "Get what the ARM64 jobs made and took",
            COMPARES,
        ):
            ours, theirs = (re.sub(r"(?m) *#.*", "", self.step(name, job)).rstrip() for job in (self.both, self.last))
            self.assertEqual(ours, theirs)
        known = {"github.ref_type": "branch", "github.ref_name": "work", "github.run_attempt": 1}
        name = "Look for this compiler's target proofs in a full run that reached main"
        self.assertEqual([self.runs(name, known | {"inputs.both_ways": turn}) for turn in ("", "0", "1")], [True, False, False])

    def test_a_run_that_asks_both_ways_is_red_if_any_job_was_started_again(self):
        """GitHub starts a job again with each that it needs, whether somebody starts that one again, all that failed or the whole
        run. What the first attempt found may be gone by then, and all jobs can be green."""
        jobs = dict(re.findall(r"^  ([\w-]+):\n    (?:name: .*\n    )?if: \$\{\{ (.*?) \}\}", self.text, re.MULTILINE))
        known = {"cancelled()": False, "inputs.targets": "", "inputs.checked_by": "", "inputs.both_ways": "0"}
        run = {name for name, when in jobs.items() if self.value(when, known)}
        self.assertEqual({*re.search(r"\n    needs: \[(.*)\]\n", self.both)[1].split(", "), "both-ways"}, run)
        known |= {"github.ref_type": "branch", "github.ref_name": "trial/it", "needs.compiler.outputs.sharing": "yes"}
        refuses, commit, *others = re.findall(r"\n      - name: (.*)\n", self.both)[1:]
        self.assertRegex(self.step(refuses, self.both), r"\n          echo \"error: .* Start a new run\"\n          exit 1\n")
        # Or GitHub would skip it after a step that failed, and only that one would have said anything.
        self.assertIn("!cancelled()", self.condition(refuses, self.both))
        for attempt in (1, 2, 10):
            known |= {"github.run_attempt": attempt, "failure()": attempt != 1}
            red, goes_on = (self.runs(name, known, self.both) for name in (refuses, commit))
            self.assertEqual((red, goes_on), (attempt != 1, attempt == 1))
            outcome = "success" if goes_on else "skipped"
            known |= {f"steps.{step}.outcome": outcome for step in ("checkout", "shares", "loads", "both")}
            ran = [name for name in others if self.runs(name, known, self.both)]
            self.assertEqual(ran, others[:-1] if goes_on else [])  # the last one leaves a notice

    def test_no_test_runs_before_the_steps_are_handed_over(self):
        order = [self.jobs.index(f"arm64_shares.py {action} ") for action in ("prove", "give", "take", "report")]
        self.assertEqual(order, sorted(order))
        hands, proves = (self.jobs.index(f"      - name: {name}\n") for name in (pairs.HANDING, "Prove"))
        self.assertTrue(order[1] < hands < order[2] < proves < order[3])
        self.assertNotRegex(self.jobs[:hands], r"bazelisk test|tests\.py")

    def test_a_green_job_keeps_what_it_made_and_took(self):
        either = "steps.compared.outputs.name || steps.reported.outputs.name"
        keeping = self.step("Keep only a complete set from a fresh job")
        self.assertIn(f"        if: ${{{{ {either} }}}}\n", keeping)
        self.assertIn(f"          name: ${{{{ {either} }}}}\n", keeping)
        self.assertIn(f"          path: rattle/{proofs.FOLDER}/*.tar\n", keeping)

    def asked(self, target, loads, **variables):
        """Bazel's words for a job's half, and for all its targets, from the workflow's own lines."""
        fill = lambda text: text.replace("${{ matrix.target }}", target).replace("${{ matrix.loads }}", loads)  # noqa: E731
        script = fill(self.step("Prove").partition("        run: |\n")[2]).replace("${{ matrix.targets }}", "//a:a_test")
        said = "measure() { printf '%s\\n' \"$@\"; }\ncommand() { [[ $* = '-v zstd' && $ZSTD ]]; }\n"
        said += script.replace("tools/ci/measure.py", "measure")
        clean = {"PATH": os.environ["PATH"], "EARLIER": "success", "SHARED": "", "REPORTS": "yes", "ZSTD": "yes"} | variables
        ran = REALLY_RUN(["bash", "-euc", said], env=clean, capture_output=True, text=True, check=True).stdout.split()
        self.assertEqual(ran[:4], ["arm64", "tools/ci/tests.py", "1", "1"])
        [line] = re.findall(r"run: tools/ci/measure\.py arm64-half python3 (.*arm64_shares\.py prove .*)", self.jobs)
        shares.subprocess.run.reset_mock()
        pairs.main(*shlex.split(fill(line))[1:])
        [half] = [call.args[0] for call in shares.subprocess.run.call_args_list]
        shares.subprocess.run.reset_mock()
        rule = {"name": "//a:a_test", "ruleClass": "sh_test", "attribute": []}
        settings = {
            "RATTLE": Path("rattle"),
            "features": set,
            "all_targets": lambda _: {"//a:a_test": rule},
            "compilers_below": lambda _: [],
        }
        with mock.patch.multiple(shares.tests, **settings):
            shares.tests.main(*ran[2:])
        [whole] = [call.args[0] for call in shares.subprocess.run.call_args_list if "test" in call.args[0]]
        return half, whole

    def test_both_jobs_of_a_system_and_both_calls_of_bazel_have_the_same_settings(self):
        """With a setting of only one of them a step has another key. Then nobody finds it."""
        for target, loads in self.matrix:
            os.chdir(self.root / f"{target}-{loads}")
            half, whole = self.asked(target, loads, SHARED="yes")
            marks = Path("rattle", kept_proofs.BEGUN).resolve()
            words = {f"--define=target={target}", f"--define=loads={loads}", shares.MODE, f"--define=begun={marks}"}
            for command in (half, whole):
                self.assertEqual({word for word in command if "define" in word}, words)
                self.assertIn(f"--sandbox_writable_path={marks}", command)
            self.assertIn("--cache_test_results=no", whole)
            for reports, earlier_one, zstd, mode in (
                ("yes", "success", "yes", "targets"),
                ("yes", "failure", "yes", "run"),
                ("yes", "cancelled", "yes", "run"),
                ("yes", "skipped", "yes", "run"),
                ("yes", "failure", "", "note"),  # the lookup needs zstd too
                ("", "skipped", "yes", "off"),
                ("", "skipped", "", "off"),
            ):
                _, whole = self.asked(target, loads, REPORTS=reports, EARLIER=earlier_one, ZSTD=zstd)
                self.assertEqual([word for word in whole if "checked=" in word], [f"--define=checked={mode}"], earlier_one)
                self.assertEqual(f"--define=begun={marks}" in whole, mode != "off")
        # A variable that is misspelt there is empty.
        self.assertIn("\n          EARLIER: ${{ steps.earlier.outcome }}\n", self.step("Prove"))
        self.assertIn("\n          SHARED: ${{ steps.sharing.outputs.share }}\n", self.step("Prove"))


if __name__ == "__main__":
    unittest.main()
