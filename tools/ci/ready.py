#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Says whether a commit is ready for production, by what runs on GitHub found.

    ready.py COMMIT FOLDER [version=VERSION] [issue=NUMBER] RUN...    writes FOLDER/READY.md and FOLDER/evidence

It takes docs/READY.md, which has the claim and its nine conditions, computes a result for each, and adds the speed and
every limit. Nothing is filled in by hand. Its status is 0 if every condition holds, 1 if not, and 2 if it couldn't tell.
Each RUN has to be green, of exactly this commit, and with the compiler that was built from source. Give one run of each
of these workflows, and as many of Random tests as it takes: compiler.yml (from source), tests.yml, release.yml,
projects.yml, speed.yml and faults.yml (with the files of that run of release.yml). VERSION is that of the draft whose files
are compared, and NUMBER is the issue of the exercise in condition 9. It finds the last runs on main by itself, so the clone
needs the commit's whole history.

It needs `gh`, logged in, and only reads. Only an account that may write sees a draft.

How it is built: `Report.row_N` checks condition N, and LATER has what no check computes yet. Before a row uses a run,
`Run` and `Report.good` have checked that it counts. `page` puts it all together.
"""

import contextlib
import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
import zipfile
import zlib
from collections import Counter
from pathlib import Path, PurePosixPath

import projects
import random_tests
from tests import NOT_RUN, REST, VARIANTS, all_variants, gathered, is_good, lost_shards, own_rest, results_in

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT / "tools/dev"))
import merge  # noqa: E402

REPOSITORY = "bmarti44/rattled"
NIGHTS = 30
LOAD = 300  # minutes
KEPT = (".json", ".md", "SHA256SUMS")  # of an artifact. The rest is large, and nothing here reads it.
GATE = "Run this part of AnTT's own gate"  # a step in each of these jobs of antt.yml, which tests.yml calls
GATES = {
    "antt / programs",
    *(f"antt / {job} ({part})" for job, parts in (("checks", 2), ("tests", 3)) for part in range(1, parts + 1)),
}
GATE_AT_ONCE = {"antt / checks (all)"}  # on a large machine
# The steps of tests.yml, in `compiler` and `compile-antt`, which it skips if it took what an earlier run finished.
KEEPS = ("Keep the compiler", "Keep the AnTT that this run built")
LOOKUP = "Look for library proofs from a full run of a commit in main"
SHARED = "Take the library to compare with fresh proofs"
COMPILER_PROOFS = "Look for compiler theorems from a full run that reached main"
SHARING = "Have the test jobs hand each other proofs, unless two differed lately"
TARGET_PROOFS = "Look for this compiler's target proofs in a full run that reached main"
ARM_BUILDS = [(system, loads) for system in ("linux", "macos") for loads in ("plain", "ordered")]
SOURCE = "Build it from source"  # the step of compiler.yml, which it skips if it starts from an earlier compiler
FRESH = "Check that the release took nothing from earlier runs"  # in the two workflows that a release calls
OFFLINE = {"Prove and run programs, with no network", "Prove and run the first guide's program, with no network"}
VERDICT = "Follow the first guide to its verdict"
TRIALS = {
    f"try ({system})": OFFLINE | ({VERDICT} if system.startswith("ubuntu-24.04") else set())
    for system in ("ubuntu-22.04", "ubuntu-24.04", "ubuntu-24.04-arm", "macos-15", "macos-26")
}
MAC_VERDICT = {
    "macos / verdict": {
        "Ask for a verdict about a program for macOS, and for some that it has to refuse",
        "Ask for a verdict on a program for macOS that starts threads",
    },
    "macos / run-proved (macos-15)": {"Run the program with threads, if it is the file that has the verdict"},
    "macos / run-proved (macos-26)": {"Run the program with threads, if it is the file that has the verdict"},
}
ARM_TARGETS = ("aarch64-linux", "aarch64-macos")
ARM_RECHECK = {
    "recheck-tools": {"Build the listing and the proof checkers from AnTT alone"},
    **{
        f"{job} ({target})": {step}
        for target in ARM_TARGETS
        for job, step in (
            ("prove-arm64", "Prove the smaller compiler and cat"),
            ("recheck-arm64", "Recheck both proofs with both kernels and compare the executable"),
        )
    },
}
OWN_FILES = {"READY.md", "evidence.tar.gz"}  # what ready.yml adds to a draft
# What nothing here can compute yet. Whoever closes one of these puts a computation in its place.
LATER = {
    3: ["Programs with threads have a verdict on macOS and ARM64 Linux only from a checkout (Phase 9)"],
    5: [
        "The tests that run no program, such as those of proofs and errors, don't run on macOS (Phase 6)",
        "No compiler for ARM64 has the optimizing generator (Phase 10, step 1)",
    ],
    6: ["No Mac with System Integrity Protection on has tried the files, and GitHub's have it off (Phase 7)"],
    8: [
        "No public project runs on ARM64 (Phase 11, step 1)",
        "Nothing here reads whether the way to adapt to each breaking change is written down and tested (Phase 11, step 1)",
    ],
}


class Gone(Exception):
    """GitHub says that there is no such thing."""


class GitHub:
    """What GitHub says. Any answer but a clear "no such thing" ends the script, since silence is no evidence."""

    def bytes(self, path, *options):
        done = subprocess.run(["gh", "api", *options, f"repos/{REPOSITORY}/{path}"], capture_output=True, check=False)
        if done.returncode:
            said = done.stderr.decode(errors="replace").strip()
            if re.search(r"HTTP (404|410)", said):
                raise Gone(path)
            sys.exit(f"error: GitHub didn't answer {path}: {said}")
        return done.stdout

    def get(self, path):
        return json.loads(self.bytes(path))

    def all(self, path, key=None):
        """Each thing in a list, which GitHub gives in pages."""
        path += "&per_page=100" if "?" in path else "?per_page=100"
        pages = json.loads(self.bytes(path, "--paginate", "--slurp"))
        return [one for page in pages for one in (page[key] if key else page)]

    def log(self, run, attempt=None):
        which = f"/attempts/{attempt}" if attempt else ""
        with zipfile.ZipFile(io.BytesIO(self.bytes(f"actions/runs/{run}{which}/logs"))) as file:
            return "\n".join(file.read(name).decode(errors="replace") for name in file.namelist())


def only_draft_again(first, latest):
    """GitHub gives a carried job a new id and attempt number but keeps its start and end times."""

    def work(jobs):
        return Counter(
            (job["name"], "skipped", None, None)
            if job["conclusion"] == "skipped"
            else (job["name"], job["conclusion"], job.get("started_at"), job.get("completed_at"))
            for job in jobs
            if job["name"] != "draft"
        )

    before = work(first)
    return (
        [job["conclusion"] for job in first if job["name"] == "draft"] in (["failure"], ["cancelled"], ["timed_out"])
        and [job["conclusion"] for job in latest if job["name"] == "draft"] == ["success"]
        and bool(before)
        and before == work(latest)
        and all(status == "skipped" or (status == "success" and start and end) for _, status, start, end in before)
    )


def release_attempts(github, said, jobs):
    """Find the last full build and each draft-only retry after it. A partial rebuild has incomplete logs."""
    number, attempt = said["id"], said["run_attempt"]
    for current in range(attempt, 1, -1):
        # GitHub reports these times in UTC, to the second. Carried jobs retain their original times.
        start = said.get("run_started_at")
        if start and all(job["conclusion"] == "skipped" or (job.get("started_at") or "") >= start for job in jobs):
            return list(range(current, attempt + 1))
        path = f"actions/runs/{number}/attempts/{current - 1}"
        earlier = github.all(f"{path}/jobs", "jobs")
        if not only_draft_again(earlier, jobs):
            return []
        if current > 2:
            said = github.get(path)
    return list(range(1, attempt + 1))


class Run:
    """A run on GitHub, and what is wrong with it as evidence for this commit."""

    def __init__(self, github, commit, folder, number):
        self.github, self.folder, self.number = github, folder / str(number), number
        said = self.said = github.get(f"actions/runs/{number}")
        self.file, self.attempt = PurePosixPath(said["path"].partition("@")[0]).name, said["run_attempt"]
        self.name, self.jobs, self.artifacts, self.compilers, self.built = f"Run {number} ({self.file})", {}, {}, set(), set()
        self.wrong, self.archives, self.offline, self.fresh = [], {}, set(), set()
        self.mac_verdict, self.ordered, self.whole = set(), set(), set()
        self.arm_recheck, self.arm_files, self.log_attempts = set(), [], []
        self.proof_checks, self.last_job = [], None
        if said["head_sha"] != commit:
            self.wrong.append(f"{self.name} is of another commit, {said['head_sha'][:10]}")
        if said["event"] not in ("workflow_dispatch", "push", "schedule") or said["head_repository"]["full_name"] != REPOSITORY:
            self.wrong.append(f"{self.name} isn't one of our own runs")
        if said["status"] != "completed":
            self.wrong.append(f"{self.name} hasn't finished")
        elif said["conclusion"] != "success":
            self.wrong.append(f"{self.name} is red: {said['conclusion']}")
        if self.wrong:
            return
        release = self.file == "release.yml"
        which = f"/attempts/{self.attempt}" if release else ""
        jobs = github.all(f"actions/runs/{number}{which}/jobs", "jobs")
        self.jobs = {job["name"]: job["conclusion"] for job in jobs}
        self.fresh = {
            job["name"]
            for job in jobs
            if job["conclusion"] == "success"
            and any(step["name"] == FRESH and step["conclusion"] == "success" for step in job.get("steps", ()))
        }

        # A green trial used to mean that rattle-run refused to make a proved program on a Mac.
        def passed(required):
            return {
                job["name"]
                for job in jobs
                if job["name"] in required
                and job["conclusion"] == "success"
                and required[job["name"]].issubset(step["name"] for step in job.get("steps", ()) if step["conclusion"] == "success")
            }

        self.offline, self.mac_verdict = passed(TRIALS), passed(MAC_VERDICT)
        self.arm_recheck = passed(ARM_RECHECK)
        if self.file == "tests.yml":
            self.proof_checks = [
                {"job": job["name"], "step": step["name"], "conclusion": step["conclusion"]}
                for job in jobs
                for step in job.get("steps", ())
                if step["name"] in (LOOKUP, SHARED, SHARING, COMPILER_PROOFS, TARGET_PROOFS, GATE, *KEEPS)
            ]
        gate = [(job, [step["conclusion"] for step in job.get("steps", ()) if step["name"] == GATE]) for job in jobs]
        gate = [(job["name"], job["conclusion"], ran) for job, ran in gate if ran or job["name"] in GATES | GATE_AT_ONCE]
        self.gate = sorted(gate, key=lambda it: it[0])
        kept = {step["name"]: step["conclusion"] for job in jobs for step in job.get("steps", ()) if step["name"] in KEEPS}
        if self.file == "tests.yml" and kept != dict.fromkeys(KEEPS, "success"):
            how = "started with a compiler or an AnTT that an earlier run finished, or didn't keep its own"
            if len(kept) < len(KEEPS):
                how = "doesn't say which compiler and AnTT it started with"
            self.wrong.append(f"{self.name} {how}. Start one on `main` or a tag")
            return
        if self.file == "tests.yml":
            # A missing step says nothing. Check the job names even if all the recorded lookups were skipped.
            parts = [name for name in self.jobs if re.fullmatch(r"test \([1-9][0-9]*\)", name)]
            arm = [f"arm64 (aarch64-{system}, {loads} loads)" for system, loads in ARM_BUILDS]
            for step, expected, kind, where in (
                (LOOKUP, ["compiler"], "library", "the compiler job"),
                (SHARING, ["compiler"], "x86-64", "the compiler job"),
                (SHARED, parts, "library", "each x86-64 part"),
                (COMPILER_PROOFS, parts, "compiler", "each x86-64 part"),
                (TARGET_PROOFS, arm, "ARM64", "each ARM64 build"),
            ):
                checks = [check for check in self.proof_checks if check["step"] == step]
                if any(check["conclusion"] != "skipped" for check in checks):
                    what = "shared proofs between its jobs" if step == SHARING else f"asked for earlier {kind} proofs"
                    self.wrong.append(f"{self.name} {what}. Start one on `main` or a tag")
                    return
                if not expected or sorted(check["job"] for check in checks) != sorted(expected):
                    self.wrong.append(f"{self.name} lacks a record of fresh proofs for {where}")
                    return
        self.source = [step["conclusion"] for job in jobs for step in job.get("steps", ()) if step["name"] == SOURCE]
        # A run that was started again can have two artifacts of one name.
        listed = github.all(f"actions/runs/{number}/artifacts", "artifacts")
        self.artifacts = {it["name"]: it for it in sorted(listed, key=lambda it: it.get("created_at") or "")}
        if self.file == "tests.yml":
            last = [job for job in jobs if job["name"] == merge.ALL] or [{}]
            if len(last) > 1:
                self.wrong.append(f"{self.name} has {len(last)} jobs `{merge.ALL}`, and one has to judge all others")
                return
            # That job uploads part-rest if it repeats tests needing AVX-512. An earlier attempt's doesn't count.
            own = own_rest(jobs, listed)
            self.artifacts.pop(REST, None)
            if own:
                self.artifacts[REST] = own
            self.last_job = {
                "job": {key: last[0].get(key) for key in ("name", "started_at", "completed_at")},
                "upload": own and {key: own[key] for key in ("id", "created_at")},
            }
            # A missing job and its missing lookup could agree above. Each numbered upload needs its own successful job.
            for name in self.artifacts:
                part = re.fullmatch(r"part-([1-9][0-9]*)", name)
                if part and self.jobs.get(f"test ({part[1]})") != "success":
                    self.wrong.append(f"{self.name} lacks a successful fresh proof job for {name}")
                    return
        try:
            if release:
                attempts = release_attempts(github, said, jobs)
                if not attempts:
                    self.wrong.append(f"{self.name} mixes jobs from different builds. Start a full release")
                    return
                log = "\n".join(github.log(number, attempt) for attempt in attempts)
                self.log_attempts = attempts
            else:
                log = github.log(number)
        except (Gone, zipfile.BadZipFile, zlib.error, EOFError, RuntimeError):
            self.wrong.append(f"{self.name} lacks a readable log or the jobs that identify its build")
            return
        self.compilers = set(re.findall(r"\b([0-9a-f]{64})  (?:rattle/)?build/rattle\s*$", log, re.MULTILINE))
        # The Mac job writes this sum beside the ordinary compiler's. ARM64 Linux's file is called whole.ordered.
        self.ordered = set(re.findall(r"\b([0-9a-f]{64})  rattle\.ordered\s*$", log, re.MULTILINE))
        self.whole = set(re.findall(r"\b([0-9a-f]{64})  (?:build/)?whole\s*$", log, re.MULTILINE))
        for digest, name in re.findall(r"\b([0-9a-f]{64})  (rattled-\S+)\s*$", log, re.MULTILINE):
            self.archives.setdefault(name, set()).add(digest)
        self.built = set(re.findall(r"The compiler for commit ([0-9a-f]{40}), with inputs", log))
        if self.file == "release.yml":
            for target in ARM_TARGETS:
                name = f"recheck-arm64 ({target})"
                made = [job for job in jobs if job["name"] == name]
                created = self.artifacts.get(f"recheck-{target}", {}).get("created_at")
                if name in self.arm_recheck and len(made) == 1 and created:
                    start, end = made[0].get("started_at"), made[0].get("completed_at")
                    if start and end and start <= created <= end:
                        self.read_recheck(target, commit, made[0])

    def gate_ran(self, names):
        """Whether AnTT's gate ran in exactly these jobs: each is there once and passed, and so did its step. On a large machine
        the other ones are skipped as a whole."""
        found = [it for it in self.gate if it[0] in names or it[1:] != ("skipped", [])]
        return found == [(name, "success", ["success"]) for name in sorted(names)]

    def read_recheck(self, target, commit, job):
        """The target job keeps the actual files with the record, even if only the draft job runs again."""
        try:
            with self.download(f"recheck-{target}") as archive:
                if any(archive.namelist().count(name) != 1 for name in ("verified", "cat", "record")):
                    return
                if not archive.getinfo("verified").file_size or not archive.getinfo("cat").file_size:
                    return
                verified = hashlib.sha256(archive.read("verified")).hexdigest()
                program = hashlib.sha256(archive.read("cat")).hexdigest()
                record = f"ARM64 recheck {target} commit {commit} verified {verified} cat {program}\n"
                if archive.read("record") == record.encode():
                    upload = self.artifacts[f"recheck-{target}"]
                    self.arm_files.append(
                        {
                            "target": target,
                            "commit": commit,
                            "verified": verified,
                            "cat": program,
                            "job": {key: job[key] for key in ("name", "started_at", "completed_at")},
                            "upload": {"id": upload["id"], "created_at": upload["created_at"]},
                        }
                    )
        except (Gone, zipfile.BadZipFile, zlib.error, EOFError, RuntimeError):
            return  # Condition 4 requires an exact record from each job.

    def download(self, name):
        found = self.artifacts.get(name)
        if not found or found["expired"]:
            raise Gone(f"{self.name} has no artifact `{name}` any more")
        try:
            content = self.github.bytes(f"actions/artifacts/{found['id']}/zip")
        except Gone:
            raise Gone(f"{self.name} has no artifact `{name}` any more") from None
        return zipfile.ZipFile(io.BytesIO(content))

    def artifact(self, name):
        """The folder with what is worth keeping of an artifact."""
        folder = self.folder / name.partition("-")[0] / name
        if not folder.exists():
            with self.download(name) as file:
                folder.mkdir(parents=True)
                for member in file.namelist():
                    if member.endswith(KEPT):
                        file.extract(member, folder)
        return folder


class Row:
    """The result of one condition: what the evidence says, and what is missing."""

    def __init__(self, number):
        self.number, self.facts, self.missing = number, [], list(LATER.get(number, []))

    def needs(self, holds, trouble):
        if not holds and trouble not in self.missing:
            self.missing.insert(0, trouble)
        return bool(holds)


class Report:
    def __init__(self, github, commit, problems, folder, version, issue, numbers):
        self.github, self.commit, self.version, self.issue = github, commit, version, issue
        self.problems, self.evidence = problems, folder / "evidence"
        self.runs, self.lost = [], []
        for number in sorted(set(numbers)):
            try:
                run = Run(github, commit, self.evidence, number)
            except Gone:
                self.lost.append(f"GitHub has no run {number}")
                continue
            self.runs.append(run)
            run.folder.mkdir(parents=True)  # GitHub forgets a run after 90 days
            archives = {name: sorted(digests) for name, digests in run.archives.items()}
            kept = {"run": run.said, "jobs": run.jobs, "compilers": sorted(run.compilers), "archives": archives}
            if run.file == "tests.yml":
                kept["proof_checks"] = run.proof_checks
                kept["last_job"] = run.last_job  # and the results that it added, if it had any to add
            if run.file == "release.yml":
                kept["offline"] = sorted(run.offline)
                kept["fresh"] = sorted(run.fresh)
                kept["mac_verdict"] = sorted(run.mac_verdict)
                kept["arm_recheck"] = sorted(run.arm_recheck)
                kept["arm_files"] = run.arm_files
                kept["log_attempts"] = run.log_attempts
                kept["ordered"] = sorted(run.ordered)
                kept["whole"] = sorted(run.whole)
            (run.folder / "run.json").write_text(json.dumps(kept, indent=1), encoding="utf-8")
        # Those that nobody gave are named, so that none can be left out in silence.
        self.others = [it for it in github.all(f"actions/runs?head_sha={commit}", "workflow_runs") if it["id"] not in numbers]
        source = [run.compilers for run in self.runs if run.file == "compiler.yml" and not run.wrong]
        self.compiler = source[0] if len(source) == 1 and len(source[0]) == 1 else None

    def good(self, row, run):
        """Whether a run counts. If not, the row says why."""
        for trouble in run.wrong:
            row.needs(False, trouble)
        if run.wrong:
            return False
        if run.file == "faults.yml":  # it takes the release's files, and `on_each_target` compares those
            return True
        same = not self.compiler or run.compilers == self.compiler
        return row.needs(same, f"{run.name} had another compiler than the one that was built from source")

    def run(self, row, file):
        """The one run of a workflow, if it counts."""
        found = [run for run in self.runs if run.file == file]
        good = [run for run in found if self.good(row, run)]
        one = row.needs(len(found) == 1, f"{len(found) or 'No'} runs of {file} were given, and it takes one")
        return found[0] if one and good else None

    def results(self, row, run, names, whole=False):
        """The results of all targets in these artifacts of a run. None if any is gone, or has none."""
        found, shares = {}, []
        for name in names:
            folder = run.artifact(name)
            files = list(folder.rglob("results-*.json"))
            if not row.needs(files, f"{run.name} has no results in `{name}`"):
                return None
            number, its = re.fullmatch(r"variants-(\d+)-(\d+)", name), []
            for file in files:
                part = results_in(file)
                row.needs(part, f"{run.name} has an empty result in `{name}`")
                found |= part
                its += [part[VARIANTS]] if VARIANTS in part else []
            if number:  # each of these has the same target
                row.needs(len(its) == 1, f"{run.name} has {len(its)} results of {VARIANTS} in `{name}`, and it takes one")
                shares += [result | {"variants": f"{number[1]}/{number[2]}"} for result in its]
        if shares:
            found[VARIANTS] = all_variants(shares)
            wrong = lost_shards(shares)
            row.needs(not wrong, f"{run.name} lacks a shard of {VARIANTS}, or has one twice: {'; '.join(wrong[:2])}")
        if whole:  # then a test that one part left for lack of AVX-512 has its result in another
            found, complete = gathered(run.folder / "part")
            if not row.needs(complete, f"{run.name} lacks the results of a part"):
                return None
        bad = sorted(label for label, result in found.items() if not is_good(label, result) or result["status"] == NOT_RUN)
        row.needs(not bad, f"{run.name}: {len(bad)} of {len(found)} targets have no good result, such as {', '.join(bad[:3])}")
        return found

    def tests(self, row):
        """The results of all tests on x86-64 Linux."""
        run = self.run(row, "tests.yml")
        if not run or not row.needs(run.jobs.get(merge.ALL) == "success", f"{run.name} didn't run all tests"):
            return {}
        names = sorted(name for name in run.artifacts if name.startswith("part-"))
        row.needs(names, f"{run.name} has no results any more")
        return self.results(row, run, names, whole=True) or {}

    def on_arm(self, row):
        run = self.run(row, "release.yml")
        if not run:
            return {}
        names = sorted(name for name in run.artifacts if re.match(r"(programs|others|variants)-\d+-\d+$", name))
        kinds = {name.partition("-")[0] for name in names}
        row.needs(len(kinds) == 3, f"{run.name} lacks tests: it has only {', '.join(sorted(kinds)) or 'none'}")
        for kind in kinds:
            parts = {int(name.rpartition("-")[2]) for name in names if name.startswith(kind)}
            count = sum(name.startswith(kind) for name in names)
            row.needs(parts == {count}, f"{run.name} lacks a part of `{kind}`")
        return self.results(row, run, names) or {}

    def on_mac(self, row):
        """The programs a release tested on a Mac. Each part says which ones it ran, refused or left out."""
        run = self.run(row, "release.yml")
        if not run:
            return {}
        compiler = "macos / compiler"
        green = row.needs(compiler in run.fresh, f"{run.name} lacks a fresh build in `{compiler}`")
        count = sum(job.startswith("macos / tests (programs ") for job in run.jobs)
        parts = range(1, count + 1)
        for job in ["macos / all-tests", *(f"macos / tests (programs {i}/{count})" for i in parts)]:
            green &= row.needs(run.jobs.get(job) == "success", f"{run.name} lacks the job `{job}`")
        names = {name for name in run.artifacts if name.startswith("mac-tests-programs-")}
        complete = count and names == {f"mac-tests-programs-{i}-{count}" for i in parts}
        if not row.needs(complete, f"{run.name} lacks a part of the tests on macOS") or not green:
            return {}
        found, every, seen = {}, None, Counter()
        for i in parts:
            name = f"mac-tests-programs-{i}-{count}"
            folder = run.artifact(name)
            files = [folder / f"{what}-programs-{i}.json" for what in ("ran", "results")]
            if not row.needs(all(file.is_file() for file in files), f"{run.name} lacks the list or results in `{name}`"):
                return {}
            try:
                ran, results = json.loads(files[0].read_text(encoding="utf-8")), results_in(files[1])
            except (ValueError, TypeError, AttributeError):  # the last two if it isn't a result for each name
                row.needs(False, f"{run.name} has unreadable results in `{name}`")
                return {}
            valid = isinstance(results, dict) and isinstance(ran, dict)
            for kind in ("all", "once", "refused", "never"):
                valid = valid and isinstance(ran.get(kind), list) and all(isinstance(label, str) for label in ran[kind])
            if not row.needs(valid, f"{run.name} lacks the list or results in `{name}`"):
                return {}
            same = ran.get("group") == "programs" and ran.get("part") == f"{i}/{count}"
            if not row.needs(same, f"{run.name} has another part's list in `{name}`"):
                return {}
            if every is None:
                every = ran["all"]
                if not row.needs(len(set(every)) == len(every), f"{run.name} lists a Mac test twice in `{name}`"):
                    return {}
            if not row.needs(every and ran["all"] == every, f"{run.name} divides different tests in `{name}`"):
                return {}
            for kind in ("once", "refused", "never"):
                seen.update(ran[kind])
            if not row.needs(results and set(ran["once"]) == results.keys(), f"{run.name} has other results in `{name}`"):
                return {}
            for label, result in results.items():
                runs = result.get("runs") if isinstance(result, dict) else None
                passed = type(runs) is int and runs > 0 and result.get("status") == "PASSED"
                if not row.needs(passed, f"{run.name} has no passing run of `{label}` in `{name}`"):
                    return {}
            found.update(results)
        if not row.needs(seen == dict.fromkeys(every, 1), f"{run.name} didn't account for each Mac test once"):
            return {}
        return found

    def rounds(self, row, workflow, called, antt):
        """The release ran all jobs of this workflow. Its last run on main has to be green too, with the same code: a test with
        threads or a clock can pass once by luck."""
        run = self.run(row, "release.yml")
        [last] = merge.last_ended(workflow, self.commit)  # only tests.yml has had runs that let a commit in early
        file = PurePosixPath(workflow).name
        if not row.needs(last, f"No run of {file} has ended on main") or not run:
            return
        name, jobs = f"run {last['id']} ({file}) on main", {job["name"]: job["conclusion"] for job in merge.jobs_of(last)}
        kept = self.evidence / str(last["id"]) / "run.json"
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text(json.dumps({"run": last, "jobs": jobs}, indent=1), encoding="utf-8")
        green = row.needs(last["counts"] == "success", f"The last one, {name}, isn't green: {last['counts']}")
        changed = git("diff", "--name-only", last["head_sha"], self.commit, "--", *merge.TESTED, *merge.NATIVE).split()
        same = row.needs(not changed, f"Since {name}, what needs tests has changed, such as {', '.join(changed[:3])}")
        here = {job.removeprefix(called) for job, how in run.jobs.items() if job.startswith(called) and how == "success"}
        compiler = called + "compiler"
        green &= row.needs(compiler in run.fresh, f"{run.name} lacks a fresh build in `{compiler}`")
        there = {job for job, how in jobs.items() if how == "success"}
        mac = workflow == merge.NATIVE[0]
        both = ["compiler", "all-tests", "all-verdicts", "itself"]
        if mac:
            both += ["library", "antt", "antt-changed", "run-threads (macos-15)", "run-threads (macos-26)"]
            both += [job.removeprefix(called) for job in MAC_VERDICT]
            # Both release packers compare the library in condition 4. On main a separate job does it.
            green &= row.needs("same-library" in there, f"{name} lacks the job `same-library`")
        else:
            both += ["antt-accounts"]  # that its parts together ran each of AnTT's tests once
        parts = {f"{antt} ({part})" for part in range(1, 4 if mac else 5)}
        for where, prefix, passed in ((run.name, called, here), (name, "", there)):
            for job in both:
                green &= row.needs(job in passed, f"{where} lacks the job `{prefix}{job}`")
            # A Mac on main may skip AnTT's program tests together if they haven't changed.
            if mac and not prefix and jobs.get("antt-build") == "skipped" and not parts & passed:
                continue
            missing = ", ".join(sorted(parts - passed))
            green &= row.needs(not missing, f"{where} lacks the job `{prefix}{antt}` in full: {missing}")
        if green and same:
            once = f", and only in the first {', '.join(sorted(here - there))}" if here - there else ""
            row.facts.append(f"{len(here & there)} jobs of {file} passed both in {run.name} and in {name}{once}")

    def count(self, row, what, found, wanted):
        """How many tests with such a label passed. Failures are in the row already. On ARM64 a label with words after it is for the
        same test with ordered loads."""
        labels = [label for label in found if re.search(wanted, label) and " " not in label]
        passed = sum(found[label]["status"] == "PASSED" for label in labels)
        if found and row.needs(passed, f"No result is of {what}"):
            row.facts.append(f"{passed} {what} passed")

    def nights(self, row):
        """What all nights compared, in a folder with only the results that count, and how many nights that are."""
        counted = []
        for run in (run for run in self.runs if run.file == "random-tests.yml"):
            if not self.good(row, run) or not row.needs(run.jobs.get("sum") == "success", f"{run.name} is no night"):
                continue
            # The first attempt could have found something, and GitHub may not have that any more.
            if not row.needs(run.attempt == 1, f"{run.name} was started again, with the same programs, so it doesn't count"):
                continue
            names = sorted(name for name in run.artifacts if name.startswith("random-"))
            try:
                counted.append([run.artifact(name) for name in names])
            except Gone as gone:
                row.needs(False, str(gone))
        row.needs(counted, "No night was given that counts")
        return counted

    def packed(self, row, run):
        """The files of the release, each with its hash, and the archive for each target."""
        sums = run.artifact("sums-2") / "SHA256SUMS"  # from the machine whose files aren't in the draft
        text = sums.read_text(encoding="utf-8")
        files = {PurePosixPath(name.lstrip("*")).name: digest for digest, name in (line.split() for line in text.splitlines())}
        targets = {it[1]: it[0] for it in (re.fullmatch(r"rattled-.+-(\w+-\w+)\.tar\.\w+", name) for name in files) if it}
        row.needs(targets, f"{run.name} packed no archive for any target")
        return files | {"SHA256SUMS": hashlib.sha256(sums.read_bytes()).hexdigest()}, targets

    def on_each_target(self, row):
        """Faults and hours of load, with the very files of the release, on each target that it has an archive for."""
        run, release = self.run(row, "faults.yml"), self.run(row, "release.yml")
        if not run or not release:
            return
        # As for a night: the first attempt could have found something.
        row.needs(run.attempt == 1, f"{run.name} was started again, so it doesn't count")
        files, targets = self.packed(row, release)
        passed = {job for job, ended in run.jobs.items() if ended == "success"}
        done = []
        for target, archive in sorted(targets.items()):
            minutes = [re.fullmatch(rf"load for (\d+) minutes on {target}", job) for job in passed]
            shown = {
                "the faults": f"faults on {target}" in passed,
                f"{LOAD // 60} hours of load": any(it and int(it[1]) >= LOAD for it in minutes),
                "the release's own archive": run.archives.get(archive) == {files[archive]},
            }
            lacks = [what for what, holds in shown.items() if not holds]
            if row.needs(not lacks, f"{run.name} lacks this on {target}: {', '.join(lacks)}"):
                done.append(target)
        if done:
            row.facts.append(f"the release's files passed the faults and {LOAD // 60} hours of load on {', '.join(done)}")

    def released(self, row):
        """The run that packed the release. The draft has to have exactly its files."""
        run = self.run(row, "release.yml")
        if not run:
            return None
        wanted, targets = self.packed(row, run)
        for trial in TRIALS:
            row.needs(trial in run.offline, f"{run.name} lacks the proofs with the installed library in `{trial}`")
        if not row.needs(self.version, "No version was given, so no draft's files were compared"):
            return run
        if targets:
            archive = f"rattled-{self.version}-aarch64-macos.tar.xz"
            row.needs(targets.get("aarch64-macos") == archive, f"{run.name} lacks the Mac archive `{archive}`")
        drafts = [it for it in self.github.all("releases") if it["tag_name"] == f"v{self.version}"]
        if row.needs(len(drafts) == 1, f"There is no draft or release v{self.version} that this account can see"):
            has = {asset["name"]: (asset["digest"] or "").removeprefix("sha256:") for asset in drafts[0]["assets"]}
            has = {name: digest for name, digest in has.items() if name not in OWN_FILES}
            same = has == wanted and drafts[0]["target_commitish"] == self.commit
            if row.needs(same, f"The files or the commit of v{self.version} aren't those of {run.name}"):
                row.facts.append(f"the {len(has)} files of v{self.version} have the hashes that the second machine got")
        return run

    def row_1(self, row):
        row.needs(self.problems, "The list of problems is empty")
        odd = [it["id"] for it in self.problems if it["status"] not in ("open", "fixed", "refused", "limit", "split")]
        row.needs(not odd, f"{len(odd)} rows have a status that nobody knows: {', '.join(odd)}")
        still = [problem for problem in self.problems if problem["status"] == "open"]
        for blocks, what in (("no", "are open, though they don't block it"), ("yes", "are open and block production")):
            ids = [problem["id"] for problem in still if (problem["blocks_1.0"] == "yes") == (blocks == "yes")]
            row.needs(not ids, f"{len(ids)} rows {what}: {', '.join(ids)}")
        bare = [it["id"] for it in self.problems if it["status"] == "limit" and not it["closed_by"].strip()]
        row.needs(not bare, f"{len(bare)} limits have no reason: {', '.join(bare)}")
        counts = Counter(problem["status"] for problem in self.problems)
        row.facts.append(", ".join(f"{number} {status}" for status, number in counts.most_common()))

    def row_2(self, row):
        known = r"^//tests/unproved\b|_interpreter_test$"
        self.count(row, "tests without proofs or in the interpreter, on x86-64 Linux,", self.tests(row), known)
        self.count(row, "of them, on ARM64 Linux,", self.on_arm(row), known)
        if found := self.on_mac(row):
            for label in ("//tests/unproved:checks_test", "//tests/unproved:permission_test"):
                row.needs(label in found, f"No result of `{label}` on macOS")
            self.count(row, "tests without proofs on macOS", found, r"^//tests/unproved\b")
            self.count(row, "interpreter tests on macOS", found, r"_interpreter_test$")
        wrong_on_purpose = 0
        for night in self.nights(row):
            for file in (file for folder in night for file in folder.rglob("result.json")):
                results = json.loads(file.read_text(encoding="utf-8"))
                wrong_on_purpose += sum(sum(ways.values()) for topic, ways, _, _ in results if topic == "faults")
                for found in (found for topic, _, _, all_found in results for found in all_found if topic == "faults"):
                    row.needs(found["known"], f"The nights' faults found something new: {found['what']}")
        if row.needs(wrong_on_purpose, "No night compared programs that go wrong on purpose"):
            row.facts.append(f"{wrong_on_purpose:,} comparisons in the nights were of programs that go wrong on purpose")

    def row_3(self, row):
        found = self.tests(row)
        self.count(row, "tests of what a verdict says", found, r"^//tests/verdict\b")
        self.count(row, "tests of programs, the proved ones among them, on x86-64 Linux", found, r"^//tests/programs\b")
        run = self.run(row, "tests.yml")
        # Some targets are in several of these, and count once.
        arm64 = [f"arm64-aarch64-{system}-{loads}" for system, loads in ARM_BUILDS]
        if run and (crates := self.results(row, run, arm64)):
            crates = [label for label in crates if "/verified" not in label]  # a small compiler is a whole program
            row.facts.append(
                f"{len(crates)} targets with the proofs of ARM64's crates passed, and none is the verdict on one program"
            )
        if release := self.run(row, "release.yml"):
            for check in (self.mac_counter, self.arm_midpoint):
                try:
                    check(row, release)
                except Gone as gone:
                    row.needs(False, str(gone))

    def mac_counter(self, row, run):
        """The verdict of verdict.sh from the checkout, and the executable that two Macs ran."""
        green = row.needs("macos / compiler" in run.fresh, f"{run.name} lacks a fresh build in `macos / compiler`")
        for job in MAC_VERDICT:
            green &= row.needs(job in run.mac_verdict, f"{run.name} lacks the verdict test in `{job}`")
        green &= row.needs(len(run.ordered) == 1, f"{run.name} doesn't name one compiler with ordered loads for macOS")
        if not green:
            return
        with run.download("threaded") as file:
            complete = all(file.namelist().count(name) == 1 for name in ("counter", "output", "status"))
            if not row.needs(complete, f"{run.name} lacks the program, verdict or status in `threaded`"):
                return
            digest = hashlib.sha256(file.read("counter")).hexdigest()
            status = file.read("status").decode(errors="replace").strip()
            page = file.read("output").decode(errors="replace")
        # Keep the statement alongside our own hash, without adding a program to the release.
        kept = {"sha256": digest, "status": status, "verdict": page}
        (run.folder / "counter.json").write_text(json.dumps(kept, indent=1), encoding="utf-8")
        ready = status == "200" and self.matches(
            row, run, page, "//tests/programs/counter:counter", "aarch64-macos", next(iter(run.ordered)), digest, ordered=True
        )
        if row.needs(ready, f"{run.name} lacks a matching verdict for `counter` on macOS"):
            row.facts.append(f"from a checkout, `counter` has a verdict and ran on macOS 15 and 26, SHA-256 `{digest}`")

    def arm_midpoint(self, row, run):
        """The ARM64 Linux trial ran this file offline and compared it with the one the verdict names."""
        job = "try (ubuntu-24.04-arm)"
        green = row.needs("arm64 / compiler" in run.fresh, f"{run.name} lacks a fresh build in `arm64 / compiler`")
        green &= row.needs(job in run.offline, f"{run.name} lacks the guide's proof and run in `{job}`")
        green &= row.needs(len(run.whole) == 1, f"{run.name} doesn't name one ARM64 Linux compiler")
        if not green:
            return
        with run.download("arm64-midpoint") as file:
            complete = all(file.namelist().count(name) == 1 for name in ("made", "source", "statement"))
            if not row.needs(complete, f"{run.name} lacks the program, commit or verdict in `arm64-midpoint`"):
                return
            digest = hashlib.sha256(file.read("made")).hexdigest()
            source = file.read("source").decode(errors="replace").strip()
            page = file.read("statement").decode(errors="replace")
        kept = {"sha256": digest, "source": source, "verdict": page}
        (run.folder / "midpoint.json").write_text(json.dumps(kept, indent=1), encoding="utf-8")
        ready = re.fullmatch("[0-9a-f]{40}", source) and self.matches(
            row, run, page, "//:midpoint", "aarch64-linux", next(iter(run.whole)), digest, module=source
        )
        if row.needs(ready, f"{run.name} lacks a matching verdict for `midpoint` on ARM64 Linux"):
            row.facts.append(f"the installed compiler gave `midpoint` a verdict on ARM64 Linux, SHA-256 `{digest}`")

    def matches(self, row, run, page, label, target, compiler, digest, *, module=None, ordered=False):
        """What verdict.sh has to say about an executable. An outside module gives two commits."""
        lines = page.splitlines()

        def field(name):
            values = [line.removeprefix(name) for line in lines if line.startswith(name)]
            return values[0] if len(values) == 1 else ""

        about = (ROOT / f"rattle/targets/{target}/verdict.txt").read_text(encoding="utf-8").splitlines()
        headings = ("page: ", "page with ordered loads: ") if ordered else ("page: ",)
        for heading in headings:
            words = [line.removeprefix(heading) for line in about if line.startswith(heading)]
            if not row.needs(words and "\n".join(words) in page, f"{run.name} lacks assumptions in the {target} verdict"):
                return False
        name = label.rpartition(":")[2]
        checked = "accepted by the compiler with its copy of AnTT, and then by both kernels of antt-core, with all"
        order = "note: the program loads in order, so that it may start threads"
        plain = "note: the baseline generator compiled this program, and no optimization ran"
        # Only ARM64 Linux uses acquire loads. The Mac's ordered compiler uses barriers.
        if target == "aarch64-linux":
            order += ", and it needs a processor with FEAT_LRCPC2"
        notes = [line for line in lines if line.startswith("note:")]
        expected = [order, plain] if ordered else [plain]
        return (
            lines[:1] == [f"VERDICT for {label}"]
            and not any(line.startswith("NO VERDICT") for line in lines)
            and field("source: ") == f"commit {module or self.commit}"
            and (not module or field("library, logic and rules: ") == f"Rattled's, commit {self.commit}")
            and field("compiler: ").startswith(f"SHA-256 {compiler},")
            and field("target: ").startswith(f"{target}, as the compiler says,")
            and field("executable: ").endswith(f"/{name}, SHA-256 {digest}")
            and field("proof: ") == checked
            and field("axioms: ") == "none"
            and sorted(notes) == sorted(expected)
            and not any(line.startswith("left out:") for line in lines)
            and field("covered: ")
            == "at least what the program reaches of each crate. The rest may have no proof, and no list says so."
        )

    def row_4(self, row):
        source = self.run(row, "compiler.yml")
        if source:
            row.needs(source.source == ["success"], f"{source.name} didn't start from source")
            row.needs(source.built == {self.commit}, f"{source.name} built another commit")
            if row.needs(self.compiler, f"{source.name} doesn't say which compiler it built"):
                row.facts.append(f"built from source, the compiler has SHA-256 `{next(iter(self.compiler))}`")
        run = self.released(row)
        if run:
            builders = ("pack-compiler", "pack-native", "pack-cross", "pack-linux", "macos / pack-macos", "pack-arm64")
            jobs = [f"{job} ({machine})" for job in builders for machine in (1, 2)] + ["read-twice", "prove", "recheck", "draft"]
            for job in jobs:
                row.needs(run.jobs.get(job) == "success", f"The job `{job}` of {run.name} didn't pass")
            if all(run.jobs.get(job) == "success" for job in jobs):
                row.facts.append("the recheck passed with both kernels on x86-64 Linux, and the files are signed")
            for job in ARM_RECHECK:
                row.needs(job in run.arm_recheck, f"{run.name} lacks the step of the ARM64 recheck in `{job}`")
            files = [(record["target"], record["commit"]) for record in run.arm_files]
            identified = row.needs(
                files == [(target, self.commit) for target in ARM_TARGETS],
                f"{run.name} lacks unambiguous hashes of the rechecked compiler and cat for each ARM64 target at this commit",
            )
            if identified and run.arm_recheck == ARM_RECHECK.keys():
                row.facts.append(
                    "both kernels rechecked the small compiler and cat with plain loads for ARM64 Linux and macOS on x86-64 Linux"
                )

    def row_5(self, row):
        self.count(row, "tests on x86-64 Linux", self.tests(row), "")
        if run := self.run(row, "tests.yml"):
            whole = f"{run.name} left out some of AnTT's own tests, or says more than one thing of them"
            row.needs(any(map(run.gate_ran, (GATES, GATE_AT_ONCE))), whole)
        self.count(row, "tests on ARM64 Linux", self.on_arm(row), "")
        if found := self.on_mac(row):
            row.facts.append(f"{len(found)} tests that run a program on macOS passed")
        macos, arm64 = merge.NATIVE
        self.rounds(row, macos, "macos / ", "antt-tests")
        self.rounds(row, arm64, "arm64 / ", "antt")

    def row_6(self, row):
        run = self.released(row)
        if run:
            tried = {name for name in run.jobs if name.startswith("try ")}
            if row.needs(tried == run.offline == TRIALS.keys(), f"{run.name} didn't try its files on every system"):
                row.facts.append(
                    f"{len(tried)} systems installed the files and proved and ran programs offline: {', '.join(sorted(tried))}"
                )

    def row_7(self, row):
        nights = self.nights(row)
        for other in self.others:
            # A night that nobody gave may have broken off for any reason, but not have found something.
            if not other["path"].startswith(".github/workflows/random-tests.yml"):
                continue
            name, found = f"Run {other['id']} (random-tests.yml)", Counter()
            for artifact in self.github.all(f"actions/runs/{other['id']}/artifacts", "artifacts"):
                if not artifact["name"].startswith("random-"):
                    continue
                if not row.needs(not artifact["expired"], f"{name} wasn't given, and what it found is gone"):
                    continue
                with zipfile.ZipFile(io.BytesIO(self.github.bytes(f"actions/artifacts/{artifact['id']}/zip"))) as file:
                    results = json.loads(file.read("result.json")) if "result.json" in file.namelist() else []
                found.update(it["what"] for _, _, _, all_found in results for it in all_found if not it["known"])
            row.needs(not found, f"{name} wasn't given, and it found something new: {', '.join(found)}")
        if not nights:
            return
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as said:
            files = [file for night in nights for machine in night for file in machine.rglob("result.json")]
            for number, file in enumerate(files):  # these alone, since a run that doesn't count may have some too
                Path(folder, str(number)).mkdir()
                shutil.copy(file, Path(folder, str(number)))
            os.environ["MINUTES"] = str(random_tests.WHOLE)
            wrong = random_tests.add_up(sum(map(len, nights)), folder)
        verdict = re.search(r"^(PASS|FAIL) ([\d,]+) comparisons.*((?:\n- .*)*)", said.getvalue(), re.MULTILINE)
        row.needs(not wrong, "The nights together: " + "; ".join(re.findall(r"^- (.*)", verdict[3], re.MULTILINE)))
        compared, wanted = int(verdict[2].replace(",", "")), NIGHTS * random_tests.NIGHT
        row.needs(compared >= wanted, f"The nights finished {compared:,} comparisons, and it takes {wanted:,}")
        row.facts.append(f"{compared:,} comparisons, in nights that count: {len(nights)}")

    def row_8(self, row):
        run = self.run(row, "projects.yml")
        if not run:
            return
        names = sorted(name for name in run.artifacts if re.match(r"projects-\d+$", name))
        row.needs(names, f"{run.name} has no results any more")
        for name in names:
            run.artifact(name)
        with contextlib.redirect_stdout(io.StringIO()) as said:
            expected = projects.compare(run.folder / "projects")
        lines = [line for line in said.getvalue().splitlines() if not line.startswith(" ")]
        row.needs(expected, f"{run.name} differs from the list of projects: {lines[-1]}")
        row.facts.append("of the public projects, " + ", ".join(lines[:4]))

    def row_9(self, row):
        self.count(row, "tests of errors", self.tests(row), r"^//tests/errors\b")
        self.on_each_target(row)
        if not row.needs(
            self.issue, "No issue was given of a bug that the project found, fixed and released alone (Phase 11, step 4)"
        ):
            return
        name = f"Issue {self.issue}"
        try:
            issue = self.github.get(f"issues/{self.issue}")
        except Gone:
            row.needs(False, f"There is no issue {self.issue}")
            return
        row.needs("pull_request" not in issue, f"{name} is a pull request")
        row.needs(issue["state"] == "closed", f"{name} is still open")
        events = self.github.all(f"issues/{self.issue}/timeline")
        commits = {it["commit_id"] for it in events if it["event"] in ("referenced", "closed") and it.get("commit_id")}
        versions = [it for it in self.github.all("releases") if it["prerelease"] and re.match(r"v\d", it["tag_name"])]
        for commit in sorted(commits):
            made = self.github.get(f"commits/{commit}")["commit"]["committer"]["date"]
            for version in sorted(versions, key=lambda it: it["published_at"] or "~"):
                put_out = version["published_at"]
                if not put_out or not issue["created_at"] < made < put_out:
                    continue
                if self.github.get(f"compare/{version['tag_name']}...{commit}")["status"] in ("behind", "identical"):
                    row.facts.append(
                        f"issue {self.issue}, by {issue['user']['login']}, is of {issue['created_at']}, commit {commit[:10]} "
                        f"that names it of {made}, and {version['tag_name']} with that commit of {put_out}"
                    )
                    return
        row.needs(False, f"No commit names {name.lower()} and is in a prerelease that came after it")

    def speed(self):
        """The table of the speed, or what is missing."""
        row = Row(0)
        try:
            if run := self.run(row, "speed.yml"):
                text = (run.artifact("speed") / "speed.md").read_text(encoding="utf-8").partition("\n")[2]
                row.needs(text.strip(), f"{run.name} has an empty table")
                return text, row.missing
        except Gone as gone:
            row.needs(False, str(gone))
        return "", row.missing

    def rows(self):
        for number in range(1, 10):
            row = Row(number)
            try:
                getattr(self, f"row_{number}")(row)
            except Gone as gone:
                row.needs(False, str(gone))
            # The last word for all of them: evidence that shows nothing is none.
            row.needs(row.facts or row.missing != LATER.get(number, []), "No run showed anything for this")
            yield row


def result(row):
    facts = "; ".join(row.facts) or "nothing counts"
    lines = [f"- **Result: {'no' if row.missing else 'yes'}.** " + facts[:1].upper() + facts[1:] + "."]
    return "\n".join([*lines, *(f"  - Missing: {trouble}." for trouble in row.missing)])


def absolute(text, commit):
    """The page with links that also lead somewhere from a release."""

    def full(link):
        path = os.path.normpath(f"docs/{link[1]}")
        return f"](https://github.com/{REPOSITORY}/blob/{commit}/{path}"

    return re.sub(r"\]\((?![a-z]+:|#)([^()\s]+)", full, text)


def page(report, template, command, general):
    """The finished page, and whether everything on it holds."""
    speed, slow = report.speed()
    rows = list(report.rows())
    trouble = [*general, *report.lost, *slow]
    ready = not trouble and not any(row.missing for row in rows)
    title = f"# Rattled {report.version or report.commit[:10]}: {'ready' if ready else 'not ready'} for production"
    kinds = re.findall(r"^- \*\*Evidence:\*\* (.*)$", template, re.MULTILINE)
    if len(kinds) != len(rows):
        raise ValueError(f"docs/READY.md has {len(kinds)} lines of evidence for {len(rows)} conditions")
    head = [
        title,
        "",
        f"`tools/ci/ready.py` made this page for commit `{report.commit}`. Do it again:",
        "",
        f"```sh\n{command}\n```",
        "",
        *(f"- Missing: {one}." for one in trouble),
        "",
        "| Condition | Evidence | Holds | Missing |",
        "|---|---|---|--:|",
        *(
            f"| {row.number} | {re.split(r'[.,]', kind)[0]} | {'no' if row.missing else 'yes'} | {len(row.missing)} |"
            for row, kind in zip(rows, kinds)
        ),
        "",
        "## The runs",
        "",
    ]
    address = f"https://github.com/{REPOSITORY}/actions/runs"
    for run in report.runs:
        again = f", started {run.attempt} times" if run.attempt > 1 else ""
        said = "; ".join(trouble.removeprefix(f"{run.name} ") for trouble in run.wrong) or "green"
        head.append(f"- [{run.number}]({address}/{run.number}), {run.file}{again}: {said}")
    for other in report.others:
        file = PurePosixPath(other["path"].partition("@")[0]).name
        if other["conclusion"] not in ("success", "skipped") and file != "ready.yml":
            said = other["conclusion"] or other["status"]
            head.append(f"- [{other['id']}]({address}/{other['id']}), {file}: not given, and it says `{said}`")
    body = template.partition("\n## Scope\n")[2]
    for row in rows:
        before, mark, after = body.partition(f"\n### {row.number}\n")
        own, following, rest = after.partition("\n### ")
        body = f"{before}{mark}{own.rstrip()}\n{result(row)}\n{following}{rest}"
    limits = [problem for problem in report.problems if problem["status"] == "limit"]
    tail = [
        "## Speed",
        "",
        "[What it means and what it doesn't](../rattle/docs/SPEED.md).",
        speed or "\nNothing was measured that counts.\n",
        f"## The {len(limits)} limits",
        "",
        "What stays as it is. [The list](known-problems.csv) has the reason for each.",
        "",
        *(f"- **{problem['id']}:** {' '.join(problem['problem'].split())}" for problem in limits),
    ]
    text = "\n".join([*head, "", "## Scope", absolute(body, report.commit).rstrip(), "", absolute("\n".join(tail), report.commit)])
    return text + "\n", ready, rows, trouble


def git(*words):
    return subprocess.run(["git", *words], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def main(*words):
    named = dict(word.split("=", 1) for word in words if "=" in word)
    plain = [word for word in words if "=" not in word]
    if len(plain) < 2 or named.keys() - {"version", "issue"} or not all(map(str.isdigit, plain[2:])):
        sys.exit(__doc__)
    commit, folder = git("rev-parse", "--verify", f"{plain[0]}^{{commit}}").strip(), Path(plain[1])
    (folder / "evidence").mkdir(parents=True)  # a new one, so nothing in it is from an earlier time
    here = git("rev-parse", "HEAD").strip()
    general = [f"These scripts and lists are those of another commit, {here[:10]}"] if here != commit else []
    problems = list(csv.DictReader(io.StringIO(git("show", f"{commit}:docs/known-problems.csv"))))
    report = Report(GitHub(), commit, problems, folder, named.get("version"), named.get("issue"), [int(it) for it in plain[2:]])
    template = (ROOT / "docs/READY.md").read_text(encoding="utf-8")
    command = " ".join(["tools/ci/ready.py", commit, "ready", *(f"{key}={value}" for key, value in named.items()), *plain[2:]])
    text, ready, rows, trouble = page(report, template, command, general)
    (folder / "READY.md").write_text(text, encoding="utf-8")
    print(text.partition("\n")[0].lstrip("# "))
    for one in trouble:
        print(f"- {one}")
    for row in rows:
        for one in row.missing:
            print(f"- Condition {row.number}: {one}")
    return not ready


def status(*words):
    """0 or 1 only if there is an answer. Python itself would end with 1 after a mistake."""
    try:
        return int(main(*words))
    except SystemExit as ended:
        print(ended.code, file=sys.stderr)
    except Exception:
        traceback.print_exc()
    return 2


if __name__ == "__main__":
    sys.exit(status(*sys.argv[1:]))
