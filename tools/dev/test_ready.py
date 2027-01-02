#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The report that says whether a commit is ready, with made-up results: all good, and then one kind of trouble each."""

import contextlib
import copy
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

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import random_tests  # noqa: E402
import ready  # noqa: E402
from shards_for_tests import kept  # noqa: E402

COMMIT, OTHER, COMPILER = "c" * 40, "d" * 40, "a" * 64
ORDERED = "b" * 64
COUNTER = hashlib.sha256(b"the program").hexdigest()
ARM_COMPILER, GUIDE = "e" * 64, "1" * 40
MIDPOINT = hashlib.sha256(b"the guide's program").hexdigest()
VERIFIED = hashlib.sha256(b"smaller compiler").hexdigest()
CAT = hashlib.sha256(b"cat").hexdigest()
FILES = {"antt": "1" * 64, "install.sh": "2" * 64}
FILES |= {"rattled-1.0.0-x86_64-linux.tar.zst": "3" * 64, "rattled-1.0.0-aarch64-linux.tar.zst": "4" * 64}
FILES["rattled-1.0.0-aarch64-macos.tar.xz"] = "5" * 64
SUMS = "".join(f"{digest}  ./{name}\n" for name, digest in FILES.items())
COMPILED, TESTS, RELEASE, PROJECTS, SPEED, FAULTS, NIGHT = 1, 2, 3, 4, 5, 6, 100
MACOS, ARM = ready.merge.NATIVE
RUNS = [COMPILED, TESTS, RELEASE, PROJECTS, SPEED, FAULTS, *range(NIGHT, NIGHT + ready.NIGHTS)]
PASSED = {"status": "PASSED"}
CHECKS, PERMISSION = "//tests/unproved:checks_test", "//tests/unproved:permission_test"
INTERPRETED = ["//tests/library/bits:single_ones_interpreter_test", "//tests/library/collections:comparing_interpreter_test"]
PROBLEMS = [
    {"id": "A1", "problem": "A limit", "blocks_1.0": "no", "status": "limit", "closed_by": "its reason"},
    {"id": "A2", "problem": "Mended", "blocks_1.0": "yes", "status": "fixed", "closed_by": "a test"},
]


def zipped(files):
    kept = io.BytesIO()
    with zipfile.ZipFile(kept, "w") as file:
        for name, content in files.items():
            file.writestr(name, content if isinstance(content, str) else json.dumps(content))
    return kept.getvalue()


def step(workflow, name):
    """What a step of a workflow runs."""
    text = (ROOT / f".github/workflows/{workflow}.yml").read_text(encoding="utf-8")
    text = text.partition(f"- name: {name}\n")[2].partition("        run: |\n")[2]
    return re.match(r"(?: {10}.*\n|\n)+", text)[0]


def threaded(target="aarch64-macos"):
    text = (ROOT / f"rattle/targets/{target}/verdict.txt").read_text(encoding="utf-8")
    assumptions = "\n".join(re.findall(r"^page(?: with ordered loads)?: (.*)$", text, re.M))
    page = f"""VERDICT for //tests/programs/counter:counter
source: commit {COMMIT}
compiler: SHA-256 {ORDERED}, which may be of another commit, and isn't itself verified
target: {target}, as the compiler says, and the formal claim has its record
executable: /somewhere/counter, SHA-256 {COUNTER}
{assumptions}
proof: accepted by the compiler with its copy of AnTT, and then by both kernels of antt-core, with all
  100 items of the files that it rests on. That it says what the source does is the compiler's word.
axioms: none
covered: at least what the program reaches of each crate. The rest may have no proof, and no list says so.
note: the program loads in order, so that it may start threads
note: the baseline generator compiled this program, and no optimization ran
"""
    return {"counter": "the program", "output": page, "status": "200\n"}


def midpoint():
    text = (ROOT / "rattle/targets/aarch64-linux/verdict.txt").read_text(encoding="utf-8")
    assumptions = "\n".join(re.findall(r"^page: (.*)$", text, re.M))
    page = f"""VERDICT for //:midpoint
source: commit {GUIDE}
library, logic and rules: Rattled's, commit {COMMIT}
compiler: SHA-256 {ARM_COMPILER}, which may be of another commit, and isn't itself verified
target: aarch64-linux, as the compiler says, and the formal claim has its record
executable: /somewhere/midpoint, SHA-256 {MIDPOINT}
{assumptions}
proof: accepted by the compiler with its copy of AnTT, and then by both kernels of antt-core, with all
  100 items of the files that it rests on. That it says what the source does is the compiler's word.
axioms: none
covered: at least what the program reaches of each crate. The rest may have no proof, and no list says so.
note: the baseline generator compiled this program, and no optimization ran
"""
    return {"made": "the guide's program", "statement": page, "source": GUIDE + "\n"}


def night():
    """What one machine finds in a quiet night, if four just reach the minimum."""
    topics = [random_tests.PLAIN, *random_tests.TOPICS]
    ways = sum(len(random_tests.ways_to_run(topic)) for topic in topics)
    count = -(-random_tests.NIGHT // (4 * ways))
    stopped = {random_tests.kind_of(reason): reason for reason in random_tests.library_reasons()}.values()
    reasons = {random_tests.STOPPED + reason: 1000 for reason in stopped}
    return [[topic, dict.fromkeys(random_tests.ways_to_run(topic), count), reasons, []] for topic in topics]


def kept_by_the_last_job():
    """The files in each artifact of the last job of tests.yml."""
    text = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8").partition("\n  all-tests:\n")[2]
    found = {}
    for part in re.split(r"\n {6}- ", re.split(r"\n {2}\w", text)[0]):
        if "actions/upload-artifact@" in part:
            path = re.search(r"\n {10}path: (?:\|((?:\n {12}.*)+)|(.*))", part)
            found[re.search(r"\n {10}name: (.*)", part)[1]] = (path[1] or path[2]).split()
    return found


class Pretended:
    """GitHub, where everything is as it has to be."""

    def __init__(self):
        targets = [f"//tests/{folder}:{folder}_test" for folder in ("unproved", "verdict", "programs", "errors")]
        results = dict.fromkeys(targets, PASSED)
        proved = "pack-compiler (1),pack-compiler (2),pack-native (1),pack-native (2),pack-cross (1),pack-cross (2)"
        proved += ",read-twice,prove,recheck,draft,try (ubuntu-24.04)"
        proved += "," + ",".join(ready.ARM_RECHECK)
        proved += ",pack-linux (1),pack-linux (2),macos / pack-macos (1),macos / pack-macos (2),pack-arm64 (1),pack-arm64 (2)"
        proved += ",try (ubuntu-22.04),try (ubuntu-24.04-arm),try (macos-15),try (macos-26)"
        self.artifacts, self.runs, self.jobs, self.logs = {}, {}, {}, {}
        self.add(COMPILED, "compiler", "build")
        self.jobs[COMPILED][0]["steps"] = [{"name": ready.SOURCE, "conclusion": "success"}]
        self.logs[COMPILED] += f"The compiler for commit {COMMIT}, with inputs 12, has"
        gate = [{"name": "Get the commit", "conclusion": "success"}, {"name": ready.GATE, "conclusion": "success"}]
        parts = {f"part-{part}": {f"results-{part}-of-2.json": results} for part in (1, 2)}
        jobs = ("linux-plain", "linux-ordered", "macos-plain", "macos-ordered")
        arm64 = {f"arm64-aarch64-{job}": {"results-1-of-1.json": results} for job in jobs}
        self.add(TESTS, "tests", "all tests", parts | arm64)
        self.jobs[TESTS][0].update(started_at="2027-01-01T00:10:00Z", completed_at="2027-01-01T00:40:00Z")
        self.jobs[TESTS] += [{"name": name, "conclusion": "success", "steps": gate} for name in sorted(ready.GATES)]
        self.jobs[TESTS] += [
            {"name": "compiler", "conclusion": "success", "steps": [{"name": it, "conclusion": "success"} for it in ready.KEEPS]}
        ]
        self.jobs[TESTS][-1]["steps"] += [{"name": it, "conclusion": "skipped"} for it in (ready.LOOKUP, ready.SHARING)]
        for part in (1, 2):
            steps = [{"name": step, "conclusion": "skipped"} for step in (ready.SHARED, ready.COMPILER_PROOFS)]
            self.jobs[TESTS].append({"name": f"test ({part})", "conclusion": "success", "steps": steps})
        for job in jobs:
            system, loads = job.split("-")
            label = f"arm64 (aarch64-{system}, {loads} loads)"
            steps = [{"name": ready.TARGET_PROOFS, "conclusion": "skipped"}]
            self.jobs[TESTS].append({"name": label, "conclusion": "success", "steps": steps})
        both = ["compiler", "all-tests", "all-verdicts", "itself"]
        mac = [*both, "library", "antt", "antt-changed", "run-threads (macos-15)", "run-threads (macos-26)"]
        mac += ["verdict", "run-proved (macos-15)", "run-proved (macos-26)"]
        native = {
            MACOS: [*mac, "antt-build", "antt-tests (1)", "antt-tests (2)", "antt-tests (3)"],
            ARM: [*both, "antt (1)", "antt (2)", "antt (3)", "antt (4)", "antt-accounts"],
        }
        proved += "".join(f",macos / {job}" for job in native[MACOS]) + "".join(f",arm64 / {job}" for job in native[ARM])
        kinds = ("programs", "others", "variants")
        arm64 = {f"{kind}-1-1": {f"results-{kind}-1-1.json": results} for kind in kinds}
        arm64["variants-1-1"] = {"results-variants-1-1.json": results | {ready.VARIANTS: PASSED}}
        left, refused = "//tests/config:large_data_test", "//tests/arrays/large:large_test"
        for i, labels in enumerate(([CHECKS, PERMISSION], [*INTERPRETED]), 1):
            proved += f",macos / tests (programs {i}/2)"
            ran = {"group": "programs", "part": f"{i}/2", "all": [CHECKS, PERMISSION, *INTERPRETED, left, refused]}
            ran |= {"once": labels, "never": [left] if i == 1 else [], "refused": [refused] if i == 2 else []}
            arm64[f"mac-tests-programs-{i}-2"] = {
                f"ran-programs-{i}.json": ran,
                f"results-programs-{i}.json": {label: PASSED | {"runs": 1} for label in labels},
            }
        files = {"sums-2": {"SHA256SUMS": SUMS}, "threaded": threaded(), "arm64-midpoint": midpoint()}
        self.add(RELEASE, "release", proved, files | arm64)
        self.attempts, self.previous_jobs, self.uploaded = {}, {}, {}
        for target in ready.ARM_TARGETS:
            self.artifacts[RELEASE][f"recheck-{target}"] = {
                "verified": "smaller compiler",
                "cat": "cat",
                "record": f"ARM64 recheck {target} commit {COMMIT} verified {VERIFIED} cat {CAT}\n",
            }
        self.logs[RELEASE] += f"2027-01-01 {ORDERED}  rattle.ordered\n"
        self.logs[RELEASE] += f"2027-01-01 {ARM_COMPILER}  whole\n2027-01-01 {ARM_COMPILER}  build/whole\n"
        for job in self.jobs[RELEASE]:
            job.update(started_at="2027-01-01T00:00:00Z", completed_at="2027-01-01T01:00:00Z")
            if job["name"].endswith(" / compiler"):
                job["steps"] = [{"name": ready.FRESH, "conclusion": "success"}]
            if job["name"].startswith("try "):
                job["steps"] = [{"name": name, "conclusion": "success"} for name in sorted(ready.TRIALS[job["name"]])]
            if job["name"] in ready.ARM_RECHECK:
                job["steps"] = [{"name": name, "conclusion": "success"} for name in ready.ARM_RECHECK[job["name"]]]
            if job["name"] in ready.MAC_VERDICT:
                job["steps"] = [{"name": name, "conclusion": "success"} for name in sorted(ready.MAC_VERDICT[job["name"]])]
        # What ran on main, and what has changed since. AnTT hadn't, so its tests didn't run on a Mac then.
        self.last = {file: {"id": 70 + number, "head_sha": OTHER, "counts": "success"} for number, file in enumerate(native)}
        self.last_jobs = {70: [*mac, "same-library"], 71: native[ARM]}
        self.changed, self.asked, self.skipped = "", [], None
        self.add(PROJECTS, "projects", "compare", {"projects-0": {"0.json": {}}})
        self.add(SPEED, "speed", "measure", {"speed": {"speed.md": "# Speed\n\nas fast as light\n"}})
        targets = ("x86_64-linux", "aarch64-linux", "aarch64-macos")
        jobs = [f"{what} on {target}" for target in targets for what in ("faults", "load for 300 minutes")]
        self.add(FAULTS, "faults", ",".join(jobs))
        self.logs[FAULTS] = "".join(f"2027-01-01 {line}\n" for line in SUMS.replace("./", "").splitlines()[2:])
        for number in RUNS[6:]:
            self.add(number, "random-tests", "sum", {f"random-{machine}": {"result.json": night()} for machine in range(4)})
        assets = FILES | {"SHA256SUMS": hashlib.sha256(SUMS.encode()).hexdigest()}
        files = [{"name": name, "digest": f"sha256:{digest}"} for name, digest in assets.items()]
        self.releases = [
            {"tag_name": "v1.0.0", "target_commitish": COMMIT, "assets": files, "prerelease": False, "published_at": None},
            {"tag_name": "v0.9.1", "assets": [], "prerelease": True, "published_at": "2027-01-03T00:00:00Z"},
        ]
        self.issue = {"state": "closed", "created_at": "2027-01-01T00:00:00Z", "user": {"login": "stranger"}}
        self.fixed, self.contains = "2027-01-02T00:00:00Z", "behind"

    def add(self, number, name, jobs, artifacts=()):
        self.runs[number] = {
            "id": number,
            "path": f".github/workflows/{name}.yml",
            "run_attempt": 1,
            "head_sha": COMMIT,
            "event": "workflow_dispatch",
            "head_repository": {"full_name": ready.REPOSITORY},
            "status": "completed",
            "conclusion": "success",
        }
        self.jobs[number] = [{"name": job, "conclusion": "success"} for job in jobs.split(",")]
        self.logs[number] = f"2027-01-01 {COMPILER}  build/rattle\n"
        self.artifacts[number] = dict(artifacts)

    def jobs_of_last(self, one):
        jobs = [{"name": job, "conclusion": "success"} for job in self.last_jobs[one["id"]]]
        if one["id"] == 70:
            jobs.append({"name": "antt-build", "conclusion": "skipped"})
            if self.skipped:
                next(job for job in jobs if job["name"] == self.skipped)["conclusion"] = "skipped"
        return jobs

    def get(self, path):
        kind, _, rest = path.partition("/")
        if path.startswith(f"actions/runs/{RELEASE}/attempts/"):
            return self.attempts[int(path.rpartition("/")[2])]
        if kind == "actions":
            if int(path.rpartition("/")[2]) not in self.runs:
                raise ready.Gone(path)
            return self.runs[int(path.rpartition("/")[2])]
        if kind == "commits":
            return {"commit": {"committer": {"date": self.fixed}}}
        return {"issues": self.issue, "compare": {"status": self.contains}}[kind] if rest else None

    def all(self, path, key=None):
        if path == "releases":
            return self.releases
        if path.startswith("issues/"):
            return [{"event": "commented"}, {"event": "referenced", "commit_id": "e" * 40}]
        if "head_sha=" in path:
            return [run for run in self.runs.values() if run["head_sha"] == COMMIT]
        number = int(path.split("/")[2])
        if key == "jobs":
            if number == RELEASE:
                attempt = int(path.split("/")[-2])
                if attempt != self.runs[RELEASE]["run_attempt"]:
                    return self.previous_jobs[attempt]
            return self.jobs[number]
        return [
            {
                "name": name,
                "id": f"{number}:{name}",
                "expired": False,
                "created_at": self.uploaded.get(name, "2027-01-01T00:30:00Z"),
            }
            for name in self.artifacts[number]
        ]

    def bytes(self, path):
        number, _, name = path.split("/")[2].partition(":")
        files = self.artifacts[int(number)][name]
        if files is None:
            raise ready.Gone(path)
        return zipped(files)

    def log(self, number, attempt=None):
        if number == RELEASE and attempt != self.runs[RELEASE]["run_attempt"]:
            return self.logs[number, attempt]
        return self.logs[number]

    def retry_draft(self, attempt=2):
        self.runs[RELEASE].update(run_attempt=attempt, run_started_at="2027-01-02T00:00:00Z")
        for number, job in enumerate(self.jobs[RELEASE]):
            job.update(id=number, started_at="2027-01-01T00:00:00Z", completed_at="2027-01-01T01:00:00Z")
        self.initial_jobs = self.previous_jobs[attempt - 1] = copy.deepcopy(self.jobs[RELEASE])
        self.attempts[attempt - 1] = {"run_started_at": "2027-01-01T00:00:00Z"}
        next(job for job in self.jobs[RELEASE] if job["name"] == "draft").update(
            started_at="2027-01-02T00:00:01Z", completed_at="2027-01-02T00:02:00Z"
        )
        for job in self.initial_jobs:
            job["id"] += 500
            if job["name"] == "draft":
                job["conclusion"] = "failure"
        self.logs[RELEASE, attempt - 1] = self.logs[RELEASE]
        self.logs[RELEASE] = "Signed the files and made the draft\n"


class Ready(unittest.TestCase):
    good = Pretended()

    def judged(self, github, runs=RUNS, problems=PROBLEMS, version="1.0.0", issue="9", later=False):
        """What is missing for each condition, with 0 for the speed and all else, and the page."""
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(ready, "LATER", ready.LATER if later else {}),
            mock.patch.object(ready, "git", side_effect=lambda *asked: github.asked.append(asked) or github.changed),
            mock.patch.object(ready.merge, "last_ended", side_effect=lambda file, _: [github.last[file]]),
            mock.patch.object(ready.merge, "jobs_of", side_effect=github.jobs_of_last),
            mock.patch.object(ready.projects, "compare", side_effect=lambda _: print("9 same") or github.expected),
        ):
            github.expected = getattr(github, "expected", True)
            report = ready.Report(github, COMMIT, problems, Path(folder), version, issue, runs)
            template = (ROOT / "docs/READY.md").read_text(encoding="utf-8")
            text, holds, rows, trouble = ready.page(report, template, "the command", [])
            github.kept = {file.parent.name for file in Path(folder).glob("evidence/*/run.json")}
            record = Path(folder, "evidence", str(RELEASE), "run.json")
            if record.exists():
                data = json.loads(record.read_text(encoding="utf-8"))
                github.offline, github.fresh = data["offline"], data["fresh"]
                github.log_attempts = data["log_attempts"]
            record = Path(folder, "evidence", str(TESTS), "run.json")
            github.last_job = json.loads(record.read_text(encoding="utf-8")).get("last_job") if record.exists() else None
        missing = {row.number: row.missing for row in rows if row.missing} | ({0: trouble} if trouble else {})
        self.assertEqual(holds, not missing)
        self.assertEqual(
            text.splitlines()[0], f"# Rattled {version or COMMIT[:10]}: {'ready' if holds else 'not ready'} for production"
        )
        for number, troubles in missing.items():
            for one in troubles:  # the page names the row too
                self.assertIn(one, text.partition(f"### {number}\n")[2].partition("\n### ")[0] if number else text)
        return missing, text

    def test_avx512_retries_belong_to_the_last_job(self):
        github = copy.deepcopy(self.good)
        github.artifacts[TESTS]["part-rest"] = {"results-rest-of-1.json": github.artifacts[TESTS]["part-2"]["results-2-of-2.json"]}
        missing, _ = self.judged(github)
        self.assertEqual(missing, {})

    def test_a_last_job_that_ran_no_tests(self):
        """It has no results then, and whatever else it keeps can't count as a part without any."""
        self.assertEqual(kept_by_the_last_job()[ready.REST], ["results-*.json"])
        github = copy.deepcopy(self.good)
        for name, files in kept_by_the_last_job().items():
            if others := {file: "" for file in files if not file.startswith("results-")}:
                github.artifacts[TESTS][name] = others
        missing, _ = self.judged(github)
        self.assertEqual(missing, {})

    def test_only_the_last_job_that_decides_adds_results(self):
        """If it is started again and has no test to run, it keeps nothing, and what it kept the first time stays."""
        label, left, bad = "//tests/errors:errors_test", {"status": ready.NOT_RUN}, {"status": "FAILED"}
        for case, part, rest, made, good in (
            ("its own result", left, PASSED, "00:30:00", True),
            ("its own in its first second", left, PASSED, "00:10:00", True),
            ("its own, which is red", left, bad, "00:30:00", False),
            ("no result of it", left, None, "", False),
            ("an earlier result", left, PASSED, "00:09:59", False),
            ("an earlier red one", PASSED, bad, "00:09:59", True),
            ("one from after its end", left, PASSED, "00:40:01", False),
        ):
            with self.subTest(case):
                github = copy.deepcopy(self.good)
                for number in (1, 2):  # not in place, since all runs of this fixture share one table of results
                    [(file, results)] = github.artifacts[TESTS][f"part-{number}"].items()
                    github.artifacts[TESTS][f"part-{number}"] = {file: {**results, label: part}}
                if rest:
                    github.artifacts[TESTS][ready.REST] = {"results-rest-of-1.json": {label: rest}}
                    github.uploaded[ready.REST] = f"2027-01-01T{made}Z"
                missing, text = self.judged(github)
                self.assertEqual(not missing, good, missing)
                # GitHub forgets these times. So what is kept has to show why the results count, or that there were none.
                job = {"name": "all tests", "started_at": "2027-01-01T00:10:00Z", "completed_at": "2027-01-01T00:40:00Z"}
                own = {"id": f"{TESTS}:part-rest", "created_at": f"2027-01-01T{made}Z"} if "00:10" <= made <= "00:40:00" else None
                self.assertEqual(github.last_job, {"job": job, "upload": own})
                self.assertEqual("1 of 4 targets have no good result, such as //tests/errors:errors_test" in text, not good)
                if rest and good and made > "00:10":
                    for time in ("started_at", "completed_at"):  # then nobody can say whose it is
                        unknown = copy.deepcopy(github)
                        unknown.jobs[TESTS][0][time] = None
                        self.assertTrue(self.judged(unknown)[0])

    def test_the_results_that_count_are_the_ones_that_are_taken(self):
        """If the last job's results are there twice, the later ones count, and those are fetched. Nobody can choose between two of
        the same time."""
        label, left, bad = "//tests/errors:errors_test", {"status": ready.NOT_RUN}, {"status": "FAILED"}
        for first, second, good in (
            (("20", bad), ("30", PASSED), True),
            (("20", PASSED), ("30", bad), False),
            (("30", PASSED),) * 2 + (False,),
        ):
            for uploads in ((first, second), (second, first)):
                github = copy.deepcopy(self.good)
                for number in (1, 2):
                    [(file, results)] = github.artifacts[TESTS][f"part-{number}"].items()
                    github.artifacts[TESTS][f"part-{number}"] = {file: {**results, label: left}}
                listed, kept = github.all, github.bytes
                own = [
                    {"id": f"own:{n}", "name": ready.REST, "expired": False, "created_at": f"2027-01-01T00:{at}:00Z"}
                    for n, (at, _) in enumerate(uploads)
                ]
                files = {f"own:{n}": zipped({"results-rest-of-1.json": {label: how}}) for n, (_, how) in enumerate(uploads)}
                github.all = lambda path, key=None, listed=listed, own=own: [
                    *listed(path, key),
                    *(own if f"/{TESTS}/artifacts" in path else ()),
                ]
                github.bytes = lambda path, kept=kept, files=files: files.get(path.split("/")[2]) or kept(path)
                self.assertEqual(not self.judged(github)[0], good, uploads)
                taken = uploads.index(max(uploads, key=lambda it: it[0]))
                same_time = first[0] == second[0]
                self.assertEqual(
                    github.last_job["upload"], None if same_time else {"id": f"own:{taken}", "created_at": own[taken]["created_at"]}
                )

    def test_one_last_job_decides(self):
        for how in ("success", "skipped"):
            github = copy.deepcopy(self.good)
            github.jobs[TESTS].append({"name": "all tests", "conclusion": how})
            self.assertIn("has 2 jobs `all tests`", self.judged(github)[1])

    def test_all_good(self):
        github = copy.deepcopy(self.good)
        missing, text = self.judged(github)
        self.assertEqual(missing, {})
        self.assertIn("as fast as light", text)
        self.assertIn("| 7 | measurements |", text)  # a comma in a count must not cut this off
        self.assertIn("- **A1:** A limit", text)
        self.assertNotIn("](../", text)
        twice = "12 jobs of macos.yml passed both in Run 3 (release.yml) and in run 70 (macos.yml) on main"
        only = "antt-build, antt-tests (1), antt-tests (2), antt-tests (3), pack-macos (1), pack-macos (2)"
        only += ", tests (programs 1/2), tests (programs 2/2)"
        self.assertIn(f"{twice}, and only in the first {only};", text)
        self.assertIn("2 tests without proofs on macOS passed", text)
        self.assertIn("2 interpreter tests on macOS passed", text)
        self.assertIn("4 tests that run a program on macOS passed", text)
        self.assertIn(f"`counter` has a verdict and ran on macOS 15 and 26, SHA-256 `{COUNTER}`", text)
        self.assertIn(f"a verdict on ARM64 Linux, SHA-256 `{MIDPOINT}`", text)
        self.assertEqual(github.fresh, ["arm64 / compiler", "macos / compiler"])
        self.assertIn("5 systems installed the files and proved and ran programs offline", text)
        self.assertEqual(github.offline, sorted(job["name"] for job in github.jobs[RELEASE] if job["name"].startswith("try ")))
        self.assertLessEqual({"70", "71"}, github.kept)
        paths = (*ready.merge.TESTED, MACOS, ARM)
        self.assertEqual(github.asked, [("diff", "--name-only", OTHER, COMMIT, "--", *paths)] * 2)

    def test_what_nothing_computes_yet_is_missing(self):
        missing, _ = self.judged(copy.deepcopy(self.good), later=True)
        self.assertEqual(missing, ready.LATER)
        # Whoever takes one away names the computation that replaces it.
        # on_mac reads the results for condition 2. Condition 5 still lacks tests that run no program.
        # For condition 3, mac_counter and arm_midpoint check two verdicts. The ordered compilers still need a checkout.
        # For condition 4, row_4 now requires both ARM64 rechecks in the release itself.
        self.assertEqual({number: len(later) for number, later in ready.LATER.items()}, {3: 1, 5: 2, 6: 1, 8: 2})
        self.assertTrue(all("Phase" in one for troubles in missing.values() for one in troubles))

    def test_each_arm_recheck_step_must_have_run_in_the_release(self):
        jobs = ["recheck-tools", "prove-arm64", "recheck-arm64"]
        expected = {f"{job} ({target})" for job in jobs[1:] for target in ("aarch64-linux", "aarch64-macos")}
        self.assertEqual(ready.ARM_RECHECK.keys(), expected | {"recheck-tools"})
        for name in ready.ARM_RECHECK:
            for mode in ("skipped step", "failed job", "absent"):
                with self.subTest(name=name, mode=mode):
                    github = copy.deepcopy(self.good)
                    item = next(job for job in github.jobs[RELEASE] if job["name"] == name)
                    if mode == "skipped step":
                        item["steps"][0]["conclusion"] = "skipped"
                    elif mode == "failed job":
                        item["conclusion"] = "failure"
                    else:
                        github.jobs[RELEASE].remove(item)
                    missing, text = self.judged(github)
                    self.assertTrue(any(name in why for why in missing[4]))
                    self.assertNotIn("both kernels rechecked the small compiler and cat", text)

    def test_the_arm_recheck_identifies_the_actual_compiler_and_program(self):
        for target in ready.ARM_TARGETS:
            name = f"recheck-{target}"
            record = self.good.artifacts[RELEASE][name]["record"]
            for change in (
                {"record": ""},
                {"record": record.replace(COMMIT, OTHER)},
                {"record": record.replace(target, "another-target")},
                {"record": record + record},
                {"verified": "changed compiler"},
                {"cat": "changed program"},
                {"cat": "", "record": record.replace(CAT, hashlib.sha256(b"").hexdigest())},
                None,
            ):
                github = copy.deepcopy(self.good)
                # Even the right line elsewhere in the logs can't stand in for the recheck job's files.
                github.logs[RELEASE] += f"2027-01-01 {record}"
                if change is None:
                    del github.artifacts[RELEASE][name]
                else:
                    github.artifacts[RELEASE][name].update(change)
                missing, text = self.judged(github)
                self.assertIn("lacks unambiguous hashes", missing[4][0])
                self.assertNotIn("both kernels rechecked the small compiler and cat", text)

    def test_an_unreadable_release_log_is_reported_as_missing(self):
        github = copy.deepcopy(self.good)

        def logs(number, attempt=None):
            if number == RELEASE:
                raise NotImplementedError("unknown zip method")
            return self.good.log(number, attempt)

        with mock.patch.object(github, "log", side_effect=logs):
            missing, _ = self.judged(github)
        self.assertIn("lacks a readable log", missing[4][0])

    def test_a_damaged_arm_archive_does_not_count_as_a_recheck(self):
        github = copy.deepcopy(self.good)
        name = "recheck-aarch64-macos"
        damaged = zipped(github.artifacts[RELEASE][name]).replace(b"smaller compiler", b"smaller compile!")
        with mock.patch.object(
            github, "bytes", side_effect=lambda path: damaged if path.endswith(f":{name}/zip") else self.good.bytes(path)
        ):
            missing, _ = self.judged(github)
        self.assertIn("lacks unambiguous hashes", missing[4][0])
        for problem in (ready.zlib.error, EOFError, NotImplementedError):
            with self.subTest(problem=problem):
                run = ready.Run.__new__(ready.Run)
                run.arm_files = []
                with mock.patch.object(run, "download", side_effect=problem("incomplete")):
                    run.read_recheck("aarch64-linux", COMMIT, {})
                self.assertFalse(run.arm_files)

    def test_a_draft_only_retry_uses_the_original_build_logs_and_rechecked_files(self):
        github = copy.deepcopy(self.good)
        github.retry_draft()
        github.initial_jobs.append({"name": "unused", "conclusion": "skipped", "completed_at": "earlier"})
        github.jobs[RELEASE].append({"name": "unused", "conclusion": "skipped", "completed_at": "later"})
        self.assertNotIn(COMPILER, github.logs[RELEASE])
        missing, text = self.judged(github)
        self.assertFalse(missing)
        self.assertEqual(github.log_attempts, [1, 2])
        self.assertIn("both kernels rechecked the small compiler and cat with plain loads", text)

    def test_a_partial_rebuild_cannot_supply_an_old_compiler_hash(self):
        for change in ({"started_at": "later"}, {"completed_at": None}, {"conclusion": "failure"}, {"name": "different"}):
            github = copy.deepcopy(self.good)
            github.retry_draft()
            next(job for job in github.initial_jobs if job["name"] == "prove").update(change)
            missing, _ = self.judged(github)
            self.assertIn(4, missing)
            self.assertEqual(github.log_attempts, [])

    def test_a_partial_release_with_all_the_hashes_still_cannot_hide_a_carried_jobs_compiler(self):
        github = copy.deepcopy(self.good)
        github.retry_draft()
        github.logs[RELEASE] = self.good.logs[RELEASE]
        github.logs[RELEASE, 1] += f"2027-01-01 {ORDERED}  build/rattle\n"
        next(job for job in github.jobs[RELEASE] if job["name"] == "macos / compiler").update(
            started_at="2027-01-02T00:00:00Z", completed_at="2027-01-02T00:01:00Z"
        )
        missing, _ = self.judged(github)
        self.assertIn("mixes jobs", missing[4][0])

    def test_a_full_retry_and_its_own_draft_retries_count_without_old_logs(self):
        for attempt in (2, 3, 4):
            github = copy.deepcopy(self.good)
            github.runs[RELEASE].update(run_attempt=2, run_started_at="2027-01-01T00:00:00Z")
            if attempt > 2:
                github.retry_draft(3)
            if attempt == 4:
                github.runs[RELEASE].update(run_attempt=4)
                github.previous_jobs[3] = github.previous_jobs[2]
                github.attempts[3] = {"run_started_at": "2027-01-01T02:00:00Z"}
                github.logs[RELEASE, 3] = "Signing failed again\n"
            missing, _ = self.judged(github)
            self.assertFalse(missing)
            self.assertEqual(github.log_attempts, list(range(2, attempt + 1)))

    def test_a_failed_draft_in_the_middle_cannot_hide_another_compiler(self):
        github = copy.deepcopy(self.good)
        github.retry_draft(3)
        github.previous_jobs[1] = github.previous_jobs[2]
        github.attempts[2] = {"run_started_at": "2027-01-01T02:00:00Z"}
        github.logs[RELEASE, 1] = self.good.logs[RELEASE]
        github.logs[RELEASE, 2] = f"2027-01-01 {ORDERED}  build/rattle\n"
        missing, _ = self.judged(github)
        self.assertEqual(github.log_attempts, [1, 2, 3])
        self.assertIn(4, missing)

    def test_the_recheck_files_must_be_from_the_job_we_counted(self):
        for created in ("2026-12-31T23:59:59Z", "2027-01-01T01:00:01Z", None):
            github = copy.deepcopy(self.good)
            github.uploaded["recheck-aarch64-macos"] = created
            missing, _ = self.judged(github)
            self.assertIn("lacks unambiguous hashes", missing[4][0])

    def test_a_draft_retry_cannot_hide_another_compiler(self):
        github = copy.deepcopy(self.good)
        github.retry_draft()
        github.logs[RELEASE] += f"2027-01-01 {ORDERED}  build/rattle\n"
        missing, _ = self.judged(github)
        self.assertIn(4, missing)

    def test_the_arm_recheck_blocks_the_draft_and_builds_its_own_tools(self):
        workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        tools, rest = workflow.split("\n  recheck-tools:\n")[1].split("\n  prove-arm64:\n")
        prove, rest = rest.split("\n  recheck-arm64:\n")
        check, draft = rest.split("\n  draft:\n")
        for name, steps in ready.ARM_RECHECK.items():
            job = {"prove-arm64": prove, "recheck-arm64": check, "recheck-tools": tools}[name.split()[0]]
            for label in steps:
                self.assertIn(f"- name: {label}\n", job)
        self.assertNotIn("continue-on-error", tools)
        self.assertNotIn("download-artifact", tools)
        self.assertNotIn("get-compiler", tools + check)
        self.assertIn("tools/ci/recheck tools ", tools)
        for job, verb in [(prove, "prove"), (check, "check")]:
            self.assertIn("target: [aarch64-linux, aarch64-macos]", job)
            self.assertIn(f"tools/ci/recheck-arm64 {verb} ", job)
            self.assertNotIn("continue-on-error", job)
        self.assertIn("needs: [recheck-tools, prove-arm64]", check)
        self.assertIn("needs: [try, same-compiler, read-twice, recheck, recheck-arm64]", draft)

    def test_both_linux_builds_have_to_finish_before_the_release_counts(self):
        for machine in (1, 2):
            for part in ("compiler", "native", "cross", "linux"):
                github = copy.deepcopy(self.good)
                name = f"pack-{part} ({machine})"
                github.jobs[RELEASE] = [job for job in github.jobs[RELEASE] if job["name"] != name]
                missing, _ = self.judged(github)
                self.assertTrue(any(name in why for why in missing[4]))

    def test_a_release_needs_a_fresh_build_for_each_arm_target(self):
        workflows = ROOT / ".github/workflows"
        release = (workflows / "release.yml").read_text(encoding="utf-8")
        for name, job, built in (("macos", "macos / compiler", "get"), ("arm64-linux", "arm64 / compiler", "build")):
            call = f"uses: ./.github/workflows/{name}.yml\n    with:\n      from_nothing: true\n"
            self.assertIn(call, release)
            text = (workflows / f"{name}.yml").read_text(encoding="utf-8").partition("\n  compiler:\n")[2]
            check = text.partition(f"- name: {ready.FRESH}\n")[2].partition("\n      - ")[0]
            self.assertIn("if: inputs.from_nothing", check)
            self.assertIn("TAKEN: ${{ steps." + built + ".outputs.mode }}", check)
            self.assertIn('run: test -z "$TAKEN"', check)
            for missing in (True, False):
                with self.subTest(job=job, missing=missing):
                    github = copy.deepcopy(self.good)
                    trial = next(it for it in github.jobs[RELEASE] if it["name"] == job)
                    if missing:
                        trial.pop("steps")
                    else:
                        trial["steps"][0]["conclusion"] = "skipped"
                    failed, _ = self.judged(github)
                    self.assertEqual(set(failed), {2, 3, 5} if name == "macos" else {3, 5})
                    self.assertTrue(any(job in reason for reason in failed[5]))

    def test_every_system_has_to_prove_programs_with_the_release_it_installed(self):
        for name in ready.OFFLINE:
            self.assertIn("rattle-run", step("release", name))
        release = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        self.assertIn("system: [ubuntu-22.04, ubuntu-24.04, ubuntu-24.04-arm, macos-15, macos-26]", release)
        self.assertIn(f"- name: {ready.VERDICT}\n        if: startsWith(matrix.system, 'ubuntu-24.04')", release)
        self.assertEqual(
            {job for job, steps in ready.TRIALS.items() if ready.VERDICT in steps}, {"try (ubuntu-24.04)", "try (ubuntu-24.04-arm)"}
        )
        for job, steps in ready.TRIALS.items():
            for skip in (*steps, None):
                with self.subTest(job=job, skip=skip):
                    github = copy.deepcopy(self.good)
                    trial = next(it for it in github.jobs[RELEASE] if it["name"] == job)
                    if skip:
                        next(it for it in trial["steps"] if it["name"] == skip)["conclusion"] = "skipped"
                    else:
                        github.jobs[RELEASE].remove(trial)
                    missing, _ = self.judged(github)
                    self.assertEqual(set(missing), {3, 4, 6} if job == "try (ubuntu-24.04-arm)" else {4, 6})
                    self.assertNotIn(job, github.offline)
                    for row in missing.values():
                        self.assertTrue(any(job in reason for reason in row), row)

    def test_the_arm_trial_keeps_the_program_it_ran_and_the_verdict_it_matched(self):
        text = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        name = "Keep the guide's verdict for ARM64 Linux"
        proof = step("release", ready.VERDICT)
        self.assertIn('grep -Fx "executable: $kept, SHA-256 $(sha256sum made', proof)
        self.assertIn('cmp made "$kept"', proof)
        offline = step("release", "Prove and run the first guide's program, with no network")
        self.assertIn('said=$("$GITHUB_WORKSPACE/alone" ./made)', offline)
        kept = step("release", name)
        self.assertIn("git -C midpoint rev-parse HEAD > source", kept)
        self.assertIn("cp midpoint/build/verdicts/midpoint.verdict/midpoint.verdict.statement statement", kept)
        saved = text.partition(f"- name: {name}\n")[2].partition("\n  arm64:\n")[0]
        self.assertEqual(saved.count("if: matrix.system == 'ubuntu-24.04-arm'"), 2)
        self.assertIn("name: arm64-midpoint", saved)
        for file in ("source", "statement", "made"):
            self.assertIn("${{ runner.temp }}/guide/" + file, saved)

    def test_both_runs_have_to_finish_the_native_work(self):
        for number, prefix in ((70, "macos / "), (71, "arm64 / ")):
            for name in self.good.last_jobs[number]:
                for release in (False, True):
                    if release and name == "same-library":
                        continue  # Only a run outside the release has this job.
                    with self.subTest(name=name, release=release, number=number):
                        github = copy.deepcopy(self.good)
                        if release:
                            job = next(it for it in github.jobs[RELEASE] if it["name"] == prefix + name)
                            job["conclusion"] = "skipped"
                        else:
                            github.last_jobs[number].remove(name)
                        failed, _ = self.judged(github)
                        needed = {"compiler": {2, 3, 5}, "all-tests": {2, 5}} if release and number == 70 else {}
                        if release and (prefix + name in ready.MAC_VERDICT or prefix + name == "arm64 / compiler"):
                            needed[name] = {3, 5}
                        self.assertEqual(set(failed), needed.get(name, {5}))
                        self.assertTrue(any(name in reason for reason in failed[5]))
        github = copy.deepcopy(self.good)
        github.last_jobs[70].append("antt-tests (1)")
        failed, _ = self.judged(github)
        self.assertTrue(any("antt-tests (3)" in reason for reason in failed[5]))
        for name in ("same-library", "verdict", "run-proved (macos-15)", "run-proved (macos-26)"):
            with self.subTest(skipped=name):
                github = copy.deepcopy(self.good)
                github.skipped = name
                failed, _ = self.judged(github)
                self.assertEqual(set(failed), {5})
                self.assertTrue(any(name in reason for reason in failed[5]))

    def test_no_mac_test_needs_a_word_that_it_cannot_need(self):
        """As with the results of the other systems."""
        for word in (None, "FAILED"):
            github = copy.deepcopy(self.good)
            github.artifacts[RELEASE]["mac-tests-programs-1-2"]["results-programs-1.json"][CHECKS]["hoped"] = word
            with self.subTest(word), self.assertRaisesRegex(SystemExit, f"json says that {CHECKS} needs {word!r}, and not one of"):
                self.judged(github)

    def test_each_mac_part_has_the_passing_runs_it_says_it_has(self):
        for trouble, words in [
            ("skipped", "macos / tests (programs 1/2)"),
            ("gone", "lacks a part"),
            ("expired", "any more"),
            ("no list", "lacks the list"),
            ("no results", "lacks the list"),
            ("bad file", "unreadable results"),
            ("bad results", "unreadable results"),
            ("a list of results", "unreadable results"),
            ("no result for a name", "unreadable results"),
            ("two results of one name", "unreadable results"),
            ("no refusals listed", "lacks the list"),
            ("other", "another part's list"),
            ("other group", "another part's list"),
            ("different", "divides different tests"),
            ("listed twice", "lists a Mac test twice"),
            ("extra", "other results"),
            ("missing", "other results"),
            ("twice", "each Mac test once"),
            ("unaccounted", "each Mac test once"),
            ("zero", "no passing run"),
            ("no count", "no passing run"),
            ("built", "no passing run"),
            ("failed", "no passing run"),
        ]:
            with self.subTest(trouble=trouble):
                github = copy.deepcopy(self.good)
                name = "mac-tests-programs-1-2"
                part = github.artifacts[RELEASE][name]
                ran, results = part["ran-programs-1.json"], part["results-programs-1.json"]
                if trouble == "skipped":
                    next(job for job in github.jobs[RELEASE] if "tests (programs 1/2)" in job["name"])["conclusion"] = "skipped"
                elif trouble == "gone":
                    del github.artifacts[RELEASE][name]
                elif trouble == "expired":
                    github.artifacts[RELEASE][name] = None
                elif trouble == "no list":
                    del part["ran-programs-1.json"]
                elif trouble == "no results":
                    del part["results-programs-1.json"]
                elif trouble == "bad file":
                    part["ran-programs-1.json"] = "{"
                elif trouble == "bad results":
                    part["results-programs-1.json"] = "{"
                elif trouble == "a list of results":
                    part["results-programs-1.json"] = [results]
                elif trouble == "no result for a name":
                    results[CHECKS] = None
                elif trouble == "two results of one name":
                    good = json.dumps(results)
                    part["results-programs-1.json"] = f'{{"{CHECKS}": {{"status": "FAILED"}}, {good[1:]}'
                elif trouble == "no refusals listed":
                    del ran["refused"]
                elif trouble == "other":
                    ran["part"] = "2/2"
                elif trouble == "other group":
                    ran["group"] = "others"
                elif trouble == "different":
                    ran["all"].pop()
                elif trouble == "listed twice":
                    for i in (1, 2):
                        other = github.artifacts[RELEASE][f"mac-tests-programs-{i}-2"]
                        other[f"ran-programs-{i}.json"]["all"].append(CHECKS)
                elif trouble == "extra":
                    results[INTERPRETED[0]] = PASSED | {"runs": 1}
                elif trouble == "missing":
                    del results[CHECKS]
                elif trouble == "twice":
                    ran["once"].append(INTERPRETED[0])
                    results[INTERPRETED[0]] = PASSED | {"runs": 1}
                elif trouble == "unaccounted":
                    ran["never"].clear()
                elif trouble == "zero":
                    results[CHECKS]["runs"] = 0
                elif trouble == "no count":
                    del results[CHECKS]["runs"]
                else:
                    results[CHECKS]["status"] = trouble.upper()
                missing, _ = self.judged(github)
                self.assertEqual(set(missing), {2, 5})
                for row in missing.values():
                    self.assertTrue(any(words in reason for reason in row), row)

    def test_other_tests_on_a_mac_cannot_stand_in_for_its_memory_checks(self):
        for labels in ([CHECKS], [PERMISSION], INTERPRETED):
            with self.subTest(labels=labels):
                github = copy.deepcopy(self.good)
                i = 2 if labels == INTERPRETED else 1
                part = github.artifacts[RELEASE][f"mac-tests-programs-{i}-2"]
                ran, results = part[f"ran-programs-{i}.json"], part[f"results-programs-{i}.json"]
                for label in labels:
                    ran["once"].remove(label)
                    ran["never"].append(label)
                    del results[label]
                if not results:
                    other = ran["refused"].pop()
                    ran["once"].append(other)
                    results[other] = PASSED | {"runs": 1}
                missing, _ = self.judged(github)
                self.assertEqual(set(missing), {2})
                wanted = "interpreter tests" if labels == INTERPRETED else labels[0]
                self.assertTrue(any(wanted in reason for reason in missing[2]), missing)

    def test_linux_ordered_loads_also_require_the_processor_feature(self):
        target = "aarch64-linux"
        page = threaded(target)["output"]
        with tempfile.TemporaryDirectory() as folder:
            report = ready.Report(copy.deepcopy(self.good), COMMIT, PROBLEMS, Path(folder), None, None, [RELEASE])

            def accepts(statement):
                return report.matches(
                    ready.Row(3),
                    report.runs[0],
                    statement,
                    "//tests/programs/counter:counter",
                    target,
                    ORDERED,
                    COUNTER,
                    ordered=True,
                )

            self.assertFalse(accepts(page))
            self.assertTrue(accepts(page.replace("start threads\n", "start threads, and it needs a processor with FEAT_LRCPC2\n")))

    def test_the_mac_verdict_matches_the_whole_program_and_both_runs(self):
        def missing(github, words):
            with tempfile.TemporaryDirectory() as folder:
                report = ready.Report(github, COMMIT, PROBLEMS, Path(folder), None, None, [TESTS, RELEASE])
                row = ready.Row(3)
                report.row_3(row)
            self.assertTrue(any(words in reason for reason in row.missing), row.missing)
            self.assertFalse(any("counter" in fact for fact in row.facts), row.facts)

        for job, steps in ready.MAC_VERDICT.items():
            for name in steps:
                with self.subTest(job=job, name=name):
                    workflow = (ROOT / MACOS).read_text(encoding="utf-8")
                    self.assertIn(f"- name: {name}\n", workflow)
                    github = copy.deepcopy(self.good)
                    trial = next(it for it in github.jobs[RELEASE] if it["name"] == job)
                    next(it for it in trial["steps"] if it["name"] == name)["conclusion"] = "skipped"
                    missing(github, job)

        for key, old, new in [
            ("output", "counter:counter", "hello:hello"),
            ("output", COMMIT, OTHER),
            ("output", ORDERED, COMPILER),
            ("output", "aarch64-macos", "aarch64-linux"),
            ("output", COUNTER, "0" * 64),
            ("output", "both kernels", "one kernel"),
            ("output", "axioms: none", "axioms: something"),
            ("output", "axioms: none", "axioms: none\naxioms: something"),
            ("output", "loads in order", "might load in order"),
            ("output", "start threads", "start threads, and it needs a processor with FEAT_LRCPC2"),
            ("output", "baseline generator", "optimizing generator"),
            ("output", "covered: ", "left out: "),
            ("output", "axioms: none", "axioms: none\nnote: this is no verdict"),
            ("counter", "program", "other one"),
            ("status", "200", "0"),
        ]:
            with self.subTest(field=key, changed=old):
                github = copy.deepcopy(self.good)
                files = github.artifacts[RELEASE]["threaded"]
                self.assertIn(old, files[key])
                files[key] = files[key].replace(old, new)
                missing(github, "matching verdict")

        for key in ("counter", "status", "output"):
            github = copy.deepcopy(self.good)
            del github.artifacts[RELEASE]["threaded"][key]
            missing(github, "in `threaded`")
        github = copy.deepcopy(self.good)
        files = github.artifacts[RELEASE]["threaded"]
        files["output"] = files["output"].replace("Apple's loader", "A loader")
        missing(github, "lacks assumptions")
        for changed in ("", f"{ORDERED}  rattle.ordered\n{COMPILER}  rattle.ordered"):
            github = copy.deepcopy(self.good)
            github.logs[RELEASE] = github.logs[RELEASE].replace(f"{ORDERED}  rattle.ordered", changed)
            missing(github, "one compiler with ordered loads")

    def test_a_whole_arm64_verdict_needs_the_guide_and_the_installed_release(self):
        def missing(github, words):
            with tempfile.TemporaryDirectory() as folder:
                report = ready.Report(github, COMMIT, PROBLEMS, Path(folder), None, None, [TESTS, RELEASE])
                row = ready.Row(3)
                report.row_3(row)
            self.assertTrue(any(words in reason for reason in row.missing), row.missing)
            self.assertFalse(any("midpoint" in fact for fact in row.facts), row.facts)
            self.assertTrue(any("counter" in fact for fact in row.facts), row.facts)

        for key, old, new in [
            ("statement", "//:midpoint", "//:other"),
            ("statement", GUIDE, OTHER),
            ("statement", COMMIT, OTHER),
            ("statement", ARM_COMPILER, COMPILER),
            ("statement", "aarch64-linux", "x86_64-linux"),
            ("statement", MIDPOINT, "0" * 64),
            ("statement", "both kernels", "one kernel"),
            ("statement", "axioms: none", "axioms: something"),
            ("statement", "baseline generator", "optimizing generator"),
            ("statement", "axioms: none", "axioms: none\nleft out: some functions"),
            ("statement", "axioms: none", "axioms: none\nnote: this verdict is for smaller limits"),
            ("source", GUIDE, "invalid"),
            ("source", GUIDE, COMMIT),
            ("made", "program", "other one"),
        ]:
            with self.subTest(field=key, changed=old):
                github = copy.deepcopy(self.good)
                files = github.artifacts[RELEASE]["arm64-midpoint"]
                self.assertIn(old, files[key])
                files[key] = files[key].replace(old, new)
                missing(github, "matching verdict")
        for key in ("source", "made", "statement"):
            github = copy.deepcopy(self.good)
            del github.artifacts[RELEASE]["arm64-midpoint"][key]
            missing(github, "in `arm64-midpoint`")
        for changed in ("", f"{COMPILER}  build/whole\n{ARM_COMPILER}  whole"):
            github = copy.deepcopy(self.good)
            github.logs[RELEASE] = f"{COMPILER}  build/rattle\n{ORDERED}  rattle.ordered\n{changed}"
            missing(github, "one ARM64 Linux compiler")

    def test_each_trouble_is_named_in_its_rows(self):
        def change(kind, number, *place, **values):
            def changed(it):
                it = getattr(it, kind)[number]
                for step in place:
                    it = it[step]
                it.update(values)

            return changed

        def new_finding(it, number=NIGHT):
            found = {"what": "another output", "known": "", "seed": 1, "case": 2}
            it.artifacts[number]["random-0"]["result.json"][-1][3].append(found)

        def in_the_faults(it):
            results = it.artifacts[NIGHT]["random-0"]["result.json"]
            next(one for one in results if one[0] == "faults")[3].append({"what": "a crash", "known": "", "seed": 1, "case": 2})

        def failed(it):
            it.artifacts[TESTS]["part-2"]["results-2-of-2.json"] = {"//a:a_test": {"status": "FAILED"}}

        def without_antt(it):
            it.jobs[TESTS][2] = it.jobs[TESTS][2] | {"steps": [{"name": ready.GATE, "conclusion": "skipped"}]}

        def gate_says(it, *rows):
            """These stand in the place of one of its jobs."""
            job = it.jobs[TESTS].pop(3)
            its = lambda ran: [{"name": ready.GATE, "conclusion": how} for how in ran]  # noqa: E731
            it.jobs[TESTS] += [job | {"conclusion": how, "steps": its(ran)} for how, ran in rows]

        def night_that_is_gone(it):
            listed = it.all

            def expired(path, key=None):
                return [
                    one | {"expired": path.split("/")[2] == str(NIGHT)} if "expired" in one else one for one in listed(path, key)
                ]

            it.all = expired

        def empty_on_arm(it):
            it.artifacts[RELEASE]["others-1-1"]["results-others-1-1.json"] = {}

        def arm_shares(it, *ran):
            """In place of its one part. Each number says which share such a part ran: 0 if it doesn't say, -1 if it was red.

            None is for a part that ran only other tests.
            """
            its = it.artifacts[RELEASE]
            [results] = its.pop("variants-1-1").values()
            del results[ready.VARIANTS]
            for part, share in enumerate(ran, 1):
                its[f"variants-{part}-{len(ran)}"] = {"results-variants-1.json": dict(results)}
                if share is not None:
                    shards = {"shards": kept(f"{share}/{len(ran)}")} if share > 0 else {}
                    result = {"status": "FAILED" if share < 0 else "PASSED"} | shards
                    its[f"variants-{part}-{len(ran)}"]["results-variants-1.json"][ready.VARIANTS] = result

        def arm_share_twice(it):
            arm_shares(it, 1, 2, 3)
            second = it.artifacts[RELEASE]["variants-2-3"]
            second["results-variants-2.json"] = copy.deepcopy(second["results-variants-1.json"])

        def empty_night(it):
            for machine in it.artifacts[NIGHT].values():
                machine["result.json"].clear()

        def empty(kind, name, file):
            return lambda it: it.artifacts[kind][name].update({file: {}})

        def not_drafted(it):
            next(job for job in it.jobs[RELEASE] if job["name"] == "draft")["conclusion"] = "skipped"

        def released(files):
            """Another release, with a draft that fits."""

            def changed(it):
                sums = "".join(f"{digest}  ./{name}\n" for name, digest in files.items())
                it.artifacts[RELEASE]["sums-2"]["SHA256SUMS"] = sums
                assets = files | {"SHA256SUMS": hashlib.sha256(sums.encode()).hexdigest()}
                it.releases[0]["assets"] = [{"name": name, "digest": f"sha256:{digest}"} for name, digest in assets.items()]

            return changed

        def no_faults_on_a_mac(it):
            it.jobs[FAULTS] = [job for job in it.jobs[FAULTS] if "macos" not in job["name"]]
            it.logs[FAULTS] = "\n".join(line for line in it.logs[FAULTS].splitlines() if "macos" not in line)

        without_mac = released({name: digest for name, digest in FILES.items() if "macos" not in name})
        without_archives = released({name: digest for name, digest in FILES.items() if not name.startswith("rattled-")})

        def without(number):
            return {"runs": [run for run in RUNS if run != number]}

        nothing, tests = lambda it: None, {2, 3, 5, 9}
        for name, trouble, given, rows, words in [
            ("no complete run", nothing, without(TESTS), tests, "No runs of tests.yml"),
            ("no release run", nothing, without(RELEASE), {2, 3, 4, 5, 6, 9}, "No runs of release.yml"),
            ("no night", nothing, {"runs": RUNS[:6]}, {2, 7}, "No night was given"),
            ("a night too few", nothing, without(NIGHT), {7}, "it takes 9,000,000"),
            ("a night twice, for one too few", nothing, {"runs": [*without(NIGHT)["runs"], NIGHT + 1]}, {7}, "it takes 9,000,000"),
            ("a run that isn't there", nothing, {"runs": [*RUNS, 999]}, {0}, "no run 999"),
            ("two runs", lambda it: it.add(9, "tests", "all tests"), {"runs": [*RUNS, 9]}, tests, "2 runs of tests.yml"),
            ("a red run", change("runs", TESTS, conclusion="failure"), {}, tests, "is red: failure"),
            (
                "a library from main",
                lambda it: it.jobs[TESTS][7]["steps"].append({"name": ready.SHARED, "conclusion": "success"}),
                {},
                tests,
                "asked for earlier library proofs",
            ),
            (
                "the test jobs handed each other proofs",
                lambda it: it.jobs[TESTS][7]["steps"][-1].update(conclusion="success"),
                {},
                tests,
                "shared proofs between its jobs",
            ),
            (
                "no word on whether they did",
                lambda it: it.jobs[TESTS][7]["steps"].pop(),
                {},
                tests,
                "lacks a record of fresh proofs for the compiler job",
            ),
            (
                "one part looked for compiler theorems",
                lambda it: it.jobs[TESTS][8]["steps"][1].update(conclusion="success"),
                {},
                tests,
                "asked for earlier compiler proofs",
            ),
            (
                "a missing compiler theorem check in one part",
                lambda it: it.jobs[TESTS][9]["steps"].pop(),
                {},
                tests,
                "lacks a record of fresh proofs for each x86-64 part",
            ),
            (
                "the compiler looked for library proofs",
                lambda it: it.jobs[TESTS][7]["steps"][-2].update(conclusion="success"),
                {},
                tests,
                "asked for earlier library proofs",
            ),
            (
                "no library lookup in the compiler job",
                lambda it: it.jobs[TESTS][7]["steps"].pop(),
                {},
                tests,
                "lacks a record of fresh proofs for the compiler job",
            ),
            (
                "a missing library check in one x86-64 part",
                lambda it: it.jobs[TESTS][8]["steps"].clear(),
                {},
                tests,
                "lacks a record of fresh proofs for each x86-64 part",
            ),
            (
                "a missing x86-64 job with its results still present",
                lambda it: it.jobs[TESTS].pop(9),
                {},
                tests,
                "lacks a successful fresh proof job for part-2",
            ),
            (
                "an unsuccessful x86-64 job with a skipped lookup",
                lambda it: it.jobs[TESTS][8].update(conclusion="cancelled"),
                {},
                tests,
                "lacks a successful fresh proof job for part-1",
            ),
            (
                "a repeated library check in one x86-64 part",
                lambda it: it.jobs[TESTS][8]["steps"].extend(it.jobs[TESTS][9]["steps"]),
                {},
                tests,
                "lacks a record of fresh proofs for each x86-64 part",
            ),
            (
                "ARM64 proofs from main",
                lambda it: it.jobs[TESTS][-1]["steps"][0].update(conclusion="success"),
                {},
                tests,
                "asked for earlier ARM64 proofs",
            ),
            (
                "no record of the ARM64 proof choice",
                lambda it: it.jobs[TESTS][-1]["steps"].clear(),
                {},
                tests,
                "lacks a record of fresh proofs for each ARM64 build",
            ),
            (
                "one ARM64 job missing",
                lambda it: it.jobs[TESTS].pop(),
                {},
                tests,
                "lacks a record of fresh proofs for each ARM64 build",
            ),
            (
                "one ARM64 job repeated",
                lambda it: it.jobs[TESTS][-1].update(name=it.jobs[TESTS][-2]["name"]),
                {},
                tests,
                "lacks a record of fresh proofs for each ARM64 build",
            ),
            ("a run that goes on", change("runs", PROJECTS, status="in_progress", conclusion=None), {}, {8}, "hasn't finished"),
            ("another commit's run", change("runs", RELEASE, head_sha=OTHER), {}, {2, 3, 4, 5, 6, 9}, "another commit, dddddddddd"),
            ("another commit's night", change("runs", NIGHT, head_sha=OTHER), {}, {2, 7}, "another commit, dddddddddd"),
            (
                "a finished compiler",
                lambda it: it.jobs[TESTS][7]["steps"][0].update(conclusion="skipped"),
                {},
                tests,
                "started with a compiler or an AnTT that an earlier run finished, or didn't keep its own",
            ),
            (
                "an earlier run's AnTT",
                lambda it: it.jobs[TESTS][7]["steps"][1].update(conclusion="skipped"),
                {},
                tests,
                "started with a compiler or an AnTT that an earlier run finished, or didn't keep its own",
            ),
            (
                "no word on the compiler",
                lambda it: it.jobs[TESTS][7]["steps"][0].update(name="Keep it"),
                {},
                tests,
                "doesn't say which compiler and AnTT it started with",
            ),
            (
                "no word on AnTT",
                lambda it: it.jobs[TESTS][7]["steps"].pop(1),
                {},
                tests,
                "doesn't say which compiler and AnTT it started with",
            ),
            ("an outside run", change("runs", SPEED, event="pull_request"), {}, {0}, "isn't one of our own"),
            ("a night started again", change("runs", NIGHT, run_attempt=2), {}, {2, 7}, "was started again"),
            ("an artifact that is gone", lambda it: it.artifacts[TESTS].update({"part-2": None}), {}, tests, "`part-2` any more"),
            ("a part without results", lambda it: it.artifacts[TESTS].pop("part-2"), {}, tests, "lacks the results of a part"),
            ("a night's artifact is gone", lambda it: it.artifacts[NIGHT].update({"random-1": None}), {}, {2, 7}, "`random-1`"),
            ("no checksums", lambda it: it.artifacts[RELEASE].pop("sums-2"), {}, {4, 6, 9}, "`sums-2` any more"),
            ("no Mac verdict", lambda it: it.artifacts[RELEASE].pop("threaded"), {}, {3}, "`threaded` any more"),
            ("no ARM verdict", lambda it: it.artifacts[RELEASE].pop("arm64-midpoint"), {}, {3}, "`arm64-midpoint` any more"),
            ("no speed", lambda it: it.artifacts[SPEED].pop("speed"), {}, {0}, "`speed` any more"),
            ("a part of ARM64's", lambda it: it.artifacts[RELEASE].pop("others-1-1"), {}, {2, 5}, "lacks tests"),
            ("no run for Macs on main", lambda it: it.last.update({MACOS: None}), {}, {5}, "No run of macos.yml has ended"),
            ("a red one on main", lambda it: it.last[ARM].update(counts="failure"), {}, {5}, "yml) on main, isn't"),
            ("code since then", lambda it: setattr(it, "changed", "antt/a\n"), {}, {5}, "has changed, such as antt/a"),
            (
                "a release without AnTT's tests on a Mac",
                lambda it: it.jobs.update({RELEASE: [job for job in it.jobs[RELEASE] if "antt-tests" not in job["name"]]}),
                {},
                {5},
                "lacks the job `macos / antt-tests`",
            ),
            (
                "a release that skipped them",
                lambda it: next(job for job in it.jobs[RELEASE] if "antt-tests" in job["name"]).update(conclusion="skipped"),
                {},
                {5},
                "lacks the job `macos / antt-tests`",
            ),
            (
                "a release without the word on all of a Mac's tests",
                lambda it: it.jobs.update({RELEASE: [job for job in it.jobs[RELEASE] if job["name"] != "macos / all-tests"]}),
                {},
                {2, 5},
                "lacks the job `macos / all-tests`",
            ),
            ("a failed test", failed, {}, tests, "1 of 5 targets"),
            ("a run of some tests", lambda it: it.jobs[TESTS].pop(0), {}, tests, "didn't run all tests"),
            ("a run without AnTT's tests", without_antt, {}, {5}, "left out some of AnTT's own tests"),
            (
                "no job with AnTT's tests",
                lambda it: it.jobs[TESTS].__delitem__(slice(1, 7)),
                {},
                {5},
                "left out some of AnTT's own tests",
            ),
            ("one job of AnTT's gate is missing", lambda it: it.jobs[TESTS].pop(3), {}, {5}, "left out some of AnTT's own tests"),
            *(
                (f"a gate's job that {what}", lambda it, rows=rows: gate_says(it, *rows), {}, {5}, "more than one thing of them")
                for what, *rows in (
                    ("ran twice", ("success", ["success"]), ("success", ["success"])),
                    ("also skipped its tests", ("success", ["success"]), ("success", ["skipped"])),
                    ("also failed in them", ("success", ["success"]), ("failure", ["failure"])),
                    ("also failed before them", ("success", ["success"]), ("failure", [])),
                    ("was also skipped", ("success", ["success"]), ("skipped", [])),
                    ("has its step twice", ("success", ["success", "skipped"])),
                    ("is red after them", ("failure", ["success"])),
                )
            ),
            ("empty results of ARM64's", empty_on_arm, {}, {2, 5}, "an empty result in `others-1-1`"),
            ("three shares of ARM64's longest test", lambda it: arm_shares(it, 1, 2, 3), {}, set(), ""),
            ("a share of it that ran twice", lambda it: arm_shares(it, 1, 1, 3), {}, {2, 5}, "share 2/3 ran as 1/3"),
            ("a share of it from before shards were counted", lambda it: arm_shares(it, 0, 0, 0), {}, set(), ""),
            ("another test in place of a share", lambda it: arm_shares(it, 1, None, 3), {}, {2, 5}, "0 results of"),
            ("the same with old results", lambda it: arm_shares(it, 0, None, 0), {}, {2, 5}, "`variants-2-3`, and it takes one"),
            ("no share of it at all", lambda it: arm_shares(it, None), {}, {2, 5}, "0 results of"),
            ("a part with two results of it", arm_share_twice, {}, {2, 5}, "2 results of"),
            ("a red share of it before good ones", lambda it: arm_shares(it, -1, 2, 3), {}, {2, 5}, ready.VARIANTS),
            (
                "an empty table",
                lambda it: it.artifacts[SPEED]["speed"].update({"speed.md": "# Speed\n"}),
                {},
                {0},
                "an empty table",
            ),
            ("a night that nobody gave and that is gone", night_that_is_gone, without(NIGHT), {7}, "what it found is gone"),
            ("no problems", nothing, {"problems": []}, {1}, "The list of problems is empty"),
            ("an unknown status", nothing, {"problems": [PROBLEMS[1] | {"status": "Open"}]}, {1}, "nobody knows: A2"),
            ("empty results", empty(TESTS, "part-1", "results-1-of-2.json"), {}, tests, "an empty result in `part-1`"),
            (
                "empty results of the crates",
                empty(TESTS, "arm64-aarch64-macos-ordered", "results-1-of-1.json"),
                {},
                {3},
                "in `arm64-aarch64-macos-ordered`",
            ),
            ("an empty night", empty_night, {}, {7}, "116 of 120 machines compared anything"),
            ("another compiler", lambda it: it.logs.update({SPEED: f"{'b' * 64}  build/rattle"}), {}, {0}, "another compiler"),
            (
                "not from source",
                lambda it: it.jobs[COMPILED][0]["steps"][0].update(conclusion="skipped"),
                {},
                {4},
                "didn't start from source",
            ),
            ("built another", lambda it: it.logs.update({COMPILED: f"{COMPILER}  build/rattle"}), {}, {4}, "built another commit"),
            ("no draft job", not_drafted, {}, {4}, "The job `draft`"),
            (
                "only one Mac made the library",
                lambda it: next(job for job in it.jobs[RELEASE] if job["name"] == "macos / pack-macos (2)").update(
                    conclusion="skipped"
                ),
                {},
                {4},
                "The job `macos / pack-macos (2)`",
            ),
            ("another file", lambda it: it.releases[0]["assets"][0].update(digest="sha256:3"), {}, {4, 6}, "aren't those of"),
            (
                "one more file",
                lambda it: it.releases[0]["assets"].append({"name": "x", "digest": ""}),
                {},
                {4, 6},
                "aren't those of",
            ),
            ("no draft", lambda it: it.releases.pop(0), {}, {4, 6}, "no draft or release v1.0.0"),
            ("no version", nothing, {"version": None}, {4, 6}, "No version was given"),
            ("a finding", new_finding, {}, {7}, "another output"),
            (
                "a finding in a night that wasn't given",
                new_finding,
                without(NIGHT),
                {7},
                "wasn't given, and it found something new",
            ),
            ("a finding in the faults", in_the_faults, {}, {2, 7}, "a crash"),
            ("lost projects", lambda it: setattr(it, "expected", False), {}, {8}, "differs from the list"),
            (
                "an open row",
                nothing,
                {"problems": [*PROBLEMS, PROBLEMS[1] | {"id": "A3", "status": "open"}]},
                {1},
                "block production: A3",
            ),
            (
                "a harmless one",
                nothing,
                {"problems": [*PROBLEMS, PROBLEMS[0] | {"id": "A4", "status": "open"}]},
                {1},
                "don't block it: A4",
            ),
            ("no reason", nothing, {"problems": [PROBLEMS[0] | {"closed_by": ""}]}, {1}, "have no reason: A1"),
            ("no faults", nothing, without(FAULTS), {9}, "No runs of faults.yml"),
            ("faults that were found", change("runs", FAULTS, conclusion="failure"), {}, {9}, "(faults.yml) is red"),
            ("a target too few", no_faults_on_a_mac, {}, {9}, "on aarch64-macos: the faults, 5 hours of load, the release's own"),
            ("a job left out", change("jobs", FAULTS, 2, conclusion="skipped"), {}, {9}, "this on aarch64-linux: the faults"),
            (
                "too short a load",
                change("jobs", FAULTS, 3, name="load for 30 minutes on aarch64-linux"),
                {},
                {9},
                "this on aarch64-linux: 5 hours of load",
            ),
            (
                "faults in another release",
                lambda it: it.logs.update({FAULTS: it.logs[FAULTS].replace("4" * 64, "5" * 64)}),
                {},
                {9},
                "this on aarch64-linux: the release's own archive",
            ),
            ("faults started again", change("runs", FAULTS, run_attempt=2), {}, {9}, "was started again"),
            ("no archive", without_archives, {}, {4, 6, 9}, "no archive for any target"),
            ("neither manifest nor draft has the Mac archive", without_mac, {}, {4, 6}, "lacks the Mac archive"),
            ("no exercise", nothing, {"issue": None}, {9}, "No issue was given"),
            ("not fixed", lambda it: it.issue.update(state="open"), {}, {9}, "still open"),
            (
                "fixed before it was filed",
                lambda it: setattr(it, "fixed", "2026-12-31T00:00:00Z"),
                {},
                {9},
                "No commit names issue 9",
            ),
            ("released without the fix", lambda it: setattr(it, "contains", "ahead"), {}, {9}, "No commit names issue 9"),
        ]:
            with self.subTest(name):
                github = copy.deepcopy(self.good)
                trouble(github)
                missing, _ = self.judged(github, **given)
                self.assertEqual(set(missing), rows, missing)
                for row in rows:
                    self.assertTrue(any(words in one for one in missing[row]), missing[row])

    def test_the_script_ends_with_an_error(self):
        for holds in (True, False):
            with (
                tempfile.TemporaryDirectory() as folder,
                mock.patch.object(ready, "git", return_value=COMMIT),
                mock.patch.object(ready, "Report"),
                mock.patch.object(ready, "page", return_value=("# text\n", holds, [], [])),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(ready.main(COMMIT, f"{folder}/new", "1"), not holds)

    def test_a_mistake_of_the_script_is_no_answer(self):
        for ended, wanted in ((True, 1), (False, 0), (KeyError("x"), 2), (SystemExit("error: GitHub didn't answer"), 2)):
            effect = {"side_effect": ended} if isinstance(ended, BaseException) else {"return_value": ended}
            with mock.patch.object(ready, "main", **effect), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(ready.status(), wanted)

    def test_when_the_workflow_is_red(self):
        for version, status, page, red in [
            ("0.2.0", 0, True, False),
            ("0.2.0", 1, True, False),
            ("0.2.0", 1, False, True),  # as if Python couldn't even start the script
            ("0.2.0", 2, True, True),
            ("0.2.0", 137, False, True),
            ("1.0.0", 0, True, False),
            ("1.0.0", 1, True, True),
            ("1.0.0", 2, False, True),
            ("10.0.0", 1, True, True),
        ]:
            with self.subTest(version=version, status=status, page=page), tempfile.TemporaryDirectory() as folder:
                script = Path(folder, "tools/ci/ready.py")
                script.parent.mkdir(parents=True)
                write = "mkdir -p ready/evidence; echo '# text' > ready/READY.md; " if page else ""
                script.write_text(f"#!/bin/sh\n{write}exit {status}\n", encoding="utf-8")
                script.chmod(0o755)
                files = {name: f"{folder}/{name}" for name in ("GITHUB_OUTPUT", "GITHUB_STEP_SUMMARY")}
                given = {"PATH": os.environ["PATH"], "VERSION": version, "COMMIT": COMMIT, "RUNS": "1 2", "ISSUE": ""} | files

                def ran(name, given=given, folder=folder, **more):
                    command = ["bash", "-e", "-o", "pipefail", "-c", step("ready", name)]  # as GitHub starts it
                    return subprocess.run(command, cwd=folder, env=given | more, capture_output=True).returncode == 0

                green = ran("Compute the page")
                if green:
                    said = Path(files["GITHUB_OUTPUT"]).read_text(encoding="utf-8").strip().partition("status=")[2]
                    green = ran("Say whether it is ready", STATUS=said)
                    summary = Path(files["GITHUB_STEP_SUMMARY"]).read_text(encoding="utf-8")
                    self.assertEqual("is not ready" in summary, status == 1)
                self.assertEqual(green, not red)

    def test_a_target_without_a_verdict_for_threads_has_to_say_so(self):
        script = step("faults", "Prove the two programs, or see that it says why it can't, and build them without proofs")
        for says, proves, refused, built in [
            ("proved", True, "", ["proved", "proved"]),
            ("a proof fails", False, "", []),
            ("`x` starts a thread, which", False, "starts a thread", ["unproved", "unproved"]),
            ("proved", True, "starts a thread", ["proved"]),  # nobody told the row
            ("a proof fails", False, "starts a thread", []),
        ]:
            with self.subTest(says=says, refused=refused), tempfile.TemporaryDirectory() as folder:
                bin_folder = Path(folder, ".local/bin")
                bin_folder.mkdir(parents=True)
                proved = f'echo "{says}" >&2; {"echo proved > $2" if proves else "exit 1"}'.replace("`", "\\`")
                run = f'#!/bin/bash\nif [ "$1" = --unproved ]; then echo unproved > "$3"; else {proved}; fi\n'
                (bin_folder / "rattle-run").write_text(run, encoding="utf-8")
                (bin_folder / "rattle-run").chmod(0o755)
                given = {"PATH": os.environ["PATH"], "HOME": folder, "REFUSED": refused}
                command = ["bash", "-e", "-o", "pipefail", "-c", script]
                done = subprocess.run(command, cwd=folder, env=given, capture_output=True, text=True)
                there = [Path(folder, name) for name in ("service", "words")]
                self.assertEqual([it.read_text(encoding="utf-8").strip() for it in there if it.exists()], built, done)
                self.assertEqual(done.returncode == 0, len(built) == 2, done)

    def test_github_that_does_not_answer_is_no_result(self):
        for said, error in (("gh: Not Found (HTTP 404)", ready.Gone), ("rate limit exceeded (HTTP 403)", SystemExit)):
            done = mock.Mock(returncode=1, stderr=said.encode())
            with mock.patch.object(ready.subprocess, "run", return_value=done), self.assertRaises(error):
                ready.GitHub().get("actions/runs/1")

    @unittest.skipUnless(shutil.which("sha256sum"), "GitHub's machines have it")
    def test_a_published_release_needs_its_own_page(self):
        since = re.search(
            r"^  PAGE_SINCE: (\S+)", (ROOT / ".github/workflows/published.yml").read_text(encoding="utf-8"), re.MULTILINE
        )[1]
        both, none = {"READY.md", "evidence.tar.gz"}, set()
        for version, there, title, commit, unsigned, wanted in [
            ("0.1.0", none, "", "", none, ""),
            ("0.1.0", none, "", "", {"other"}, "no signature covers other"),
            ("0.2.0", none, "", "", none, "has no READY.md"),
            ("0.2.0", {"READY.md"}, "0.2.0: not ready", COMMIT, none, "has no evidence.tar.gz"),
            ("0.2.0", {"evidence.tar.gz"}, "", "", none, "has no READY.md"),
            ("0.2.0", both, "0.2.0: not ready", COMMIT, none, ""),
            ("0.2.0", both, "0.2.0: ready", COMMIT, none, ""),
            ("0.10.0", none, "", "", none, "has no READY.md"),
            ("1.0.0", none, "", "", none, "has no READY.md"),
            ("1.0.0", both, "1.0.0: ready", COMMIT, none, ""),
            ("1.0.0", both, "1.0.0: not ready", COMMIT, none, "isn't one that this version may have"),
            ("1.0.0", both, "0.9.0: ready", COMMIT, none, "isn't one that this version may have"),
            ("1.0.0", both, "1.0.0: ready", OTHER, none, "of another commit"),
            ("1.0.0", both, "1.0.0: ready", COMMIT, {"signed"}, "no signature covers signed"),
            ("1.0.0", both, "1.0.0: ready", COMMIT, {"READY.md"}, "refused READY.md"),
            ("1.0.0", both, "1.0.0: ready", COMMIT, {"evidence.tar.gz"}, "refused evidence.tar.gz"),
            ("1.0.0", both, "1.0.0: ready", COMMIT, {"antt"}, "refused antt"),
        ]:
            with self.subTest(version=version, title=title, unsigned=unsigned), tempfile.TemporaryDirectory() as folder:
                files = Path(folder, "files")
                files.mkdir()
                names = ["antt", "antt-core", "checked.tar.gz", "install.sh", "x86_64.tar.zst", "aarch64.tar.zst", "macos.tar.xz"]
                for name in {*names, *there, *unsigned}:
                    (files / name).write_text("x", encoding="utf-8")
                sums = "".join(f"{hashlib.sha256(b'x').hexdigest()}  ./{name}\n" for name in names)
                (files / "SHA256SUMS").write_text(sums, encoding="utf-8")
                if "READY.md" in there:
                    page = f"# Rattled {title} for production\n\nIt made this page for commit `{commit}`.\n"
                    (files / "READY.md").write_text(page, encoding="utf-8")
                refused = "|".join(unsigned) or "nothing"
                # Each file has to be verified with the workflow that made it.
                gh = f"""#!/bin/bash
case "$3" in {refused}) echo "refused $3"; exit 1 ;; READY.md|evidence.tar.gz) by=ready ;; *) by=release ;; esac
[[ "$*" = *"/$by.yml" ]] || {{ echo "$3 isn't by $by"; exit 1; }}
"""
                Path(folder, "gh").write_text(gh, encoding="utf-8")
                Path(folder, "gh").chmod(0o755)
                given = {"PATH": f"{folder}:{os.environ['PATH']}", "GITHUB_REPOSITORY": ready.REPOSITORY}
                given |= {"VERSION": version, "COMMIT": COMMIT, "PAGE_SINCE": since}
                command = ["bash", "-e", "-o", "pipefail", "-c", step("published", "Check each file and its signature")]
                done = subprocess.run(command, cwd=folder, env=given, capture_output=True, text=True)
                self.assertEqual(done.returncode == 0, not wanted, done.stdout + done.stderr)
                self.assertIn(wanted, done.stdout)

    def test_the_evidence_has_what_github_deletes(self):
        with tempfile.TemporaryDirectory() as folder:
            report = ready.Report(copy.deepcopy(self.good), COMMIT, PROBLEMS, Path(folder), None, None, [TESTS, FAULTS, RELEASE])
            report.row_3(ready.Row(3))
            kept, faults, release = (
                json.loads(Path(folder, f"evidence/{run}/run.json").read_text(encoding="utf-8")) for run in (TESTS, FAULTS, RELEASE)
            )
            counter = json.loads(Path(folder, f"evidence/{RELEASE}/counter.json").read_text(encoding="utf-8"))
            guide = json.loads(Path(folder, f"evidence/{RELEASE}/midpoint.json").read_text(encoding="utf-8"))
        self.assertEqual((kept["run"]["head_sha"], kept["jobs"]["all tests"], kept["compilers"]), (COMMIT, "success", [COMPILER]))
        lookups = [
            step
            for step in kept["proof_checks"]
            if step["step"] in (ready.LOOKUP, ready.SHARING, ready.SHARED, ready.COMPILER_PROOFS, ready.TARGET_PROOFS)
        ]
        names = [
            *(["compiler"] * 2),
            *(["test (1)", "test (2)"] * 2),
            *(f"arm64 (aarch64-{s}, {order} loads)" for s, order in ready.ARM_BUILDS),
        ]
        self.assertCountEqual([step["job"] for step in lookups], names)
        self.assertEqual({step["conclusion"] for step in lookups}, {"skipped"})
        self.assertEqual(faults["archives"], {name: [digest] for name, digest in FILES.items() if name.startswith("rattled-")})
        self.assertEqual((release["ordered"], release["mac_verdict"]), ([ORDERED], sorted(ready.MAC_VERDICT)))
        self.assertEqual(counter, {"sha256": COUNTER, "status": "200", "verdict": threaded()["output"]})
        self.assertEqual(release["whole"], [ARM_COMPILER])
        self.assertEqual(release["arm_recheck"], sorted(ready.ARM_RECHECK))
        self.assertEqual(
            release["arm_files"],
            [
                {
                    "target": target,
                    "commit": COMMIT,
                    "verified": VERIFIED,
                    "cat": CAT,
                    "job": {
                        "name": f"recheck-arm64 ({target})",
                        "started_at": "2027-01-01T00:00:00Z",
                        "completed_at": "2027-01-01T01:00:00Z",
                    },
                    "upload": {"id": f"{RELEASE}:recheck-{target}", "created_at": "2027-01-01T00:30:00Z"},
                }
                for target in ready.ARM_TARGETS
            ],
        )
        self.assertEqual(guide, {"sha256": MIDPOINT, "source": GUIDE, "verdict": midpoint()["statement"]})

    def test_a_row_that_nothing_speaks_for_is_no_yes(self):
        with mock.patch.object(ready.Report, "row_8", lambda self, row: None):
            missing, _ = self.judged(copy.deepcopy(self.good))
        self.assertEqual(missing, {8: ["No run showed anything for this"]})

    def test_the_runs_that_nobody_gave_are_named(self):
        github = copy.deepcopy(self.good)
        github.runs[50] = github.runs[TESTS] | {"id": 50, "conclusion": "cancelled"}
        github.runs[51] = github.runs[TESTS] | {"id": 51}
        _, text = self.judged(github)
        self.assertIn("tests.yml: not given, and it says `cancelled`", text)
        self.assertNotIn("[51]", text)

    def test_on_a_large_machine_one_job_is_the_whole_of_antts_gate(self):
        github = copy.deepcopy(self.good)
        skipped = [job for job in github.jobs[TESTS] if job["name"] in ready.GATES]
        [at_once] = ready.GATE_AT_ONCE
        whole = skipped[0] | {"name": at_once}
        for job in skipped:
            job.update(conclusion="skipped", steps=[])
        github.jobs[TESTS].append(whole)
        self.assertEqual(self.judged(github), self.judged(self.good))
        skipped[0].update(whole | {"name": skipped[0]["name"]})
        self.assertIn("more than one thing of them", self.judged(github)[1])

    def test_the_steps_that_it_looks_for_have_their_names(self):
        gate = (ROOT / ".github/workflows/antt.yml").read_text(encoding="utf-8")
        jobs = re.findall(r"(?ms)^  ([a-z]+):\n(.*?)(?=^  [a-z]+:\n|\Z)", gate.partition("\njobs:\n")[2])
        found = set()
        for name, job in jobs:
            if name != "needed":
                self.assertEqual(job.count(f"      - name: {ready.GATE}\n"), 1, name)
                parts = re.search(r"\n        part: .*(\[\d.*?\])", job)
                found |= {f"antt / {name} ({part})" for part in json.loads(parts[1])} if parts else {f"antt / {name}"}
        self.assertEqual(found, ready.GATES)
        tested = (ready.LOOKUP, ready.SHARING, ready.SHARED, ready.COMPILER_PROOFS, ready.TARGET_PROOFS, *ready.KEEPS)
        for file, name in (*(("tests.yml", it) for it in tested), ("compiler.yml", ready.SOURCE)):
            text = (ROOT / ".github/workflows" / file).read_text(encoding="utf-8")
            self.assertEqual(text.count(f"      - name: {name}\n"), 1)
        text = (ROOT / ".github/workflows/faults.yml").read_text(encoding="utf-8")
        name = "format('load for {0} minutes', inputs.minutes) || 'faults' }} on ${{ matrix.target.name }}\n"
        self.assertEqual(text.count(name), 1)

    def test_arm64_names_and_load_orders_match_the_full_workflow(self):
        workflow = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        job = workflow.split("\n  arm64:\n", 1)[1].split("\n    runs-on:", 1)[0]
        names = [line.partition("#")[0].strip() for line in job.splitlines() if line.strip().startswith("name:")]
        self.assertEqual(names, ["name: arm64 (${{ matrix.target }}, ${{ matrix.loads }} loads)"])
        matrix = re.findall(r"^ +- target: aarch64-(\w+)\n +loads: (\w+)$", job, re.MULTILINE)
        self.assertEqual(len(matrix), len(re.findall(r"^ +- ", job, re.MULTILINE)))
        self.assertCountEqual(ready.ARM_BUILDS, matrix)

    def test_the_conditions_are_those_of_the_roadmap(self):
        part = (ROOT / "ROADMAP.md").read_text(encoding="utf-8").partition("## What 1.0 means\n")[2].partition("\n## ")[0]
        wanted = {int(number): claim for number, claim in re.findall(r"^(\d+)\. (.+)$", part, re.MULTILINE)}
        text = (ROOT / "docs/READY.md").read_text(encoding="utf-8")
        self.assertEqual({int(number): claim for number, claim in re.findall(r"^### (\d)\n\n(.+)$", text, re.MULTILINE)}, wanted)
        self.assertEqual(len(wanted), 9)


if __name__ == "__main__":
    unittest.main()
