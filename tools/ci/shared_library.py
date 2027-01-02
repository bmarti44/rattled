# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Ordinary x86-64 test jobs can start with a copy of the library while one of them checks it from scratch.

Only a full green run whose commit is in main can supply copies. No trial, tag, release or run on a large
machine takes them here. The final job requires every step taken to have the same inputs and the same
output bytes as a fresh step of this very run. A missing or different step fails the run. All tests run as usual.

Each proof step leaves a receipt, also in a part that takes nothing. So the final job also compares all that several parts made
or took, the theorems of the compiler too, and what one began and didn't end (receipts.py).
"""

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

import earlier
import kept_proofs
import receipts

# Part 4 runs variants_test. It already checks the logic and the standard library that the programs use.
MAKER = 4
RATTLE = kept_proofs.RATTLE
FOLDER = "build/shared-library"
STOP = receipts.STOP
# Keep reading the original notice as well as the one from each part. Two parts can disagree in the same run.
# In tests.yml, parts 1, 2, 3 and 13 look for earlier compiler theorems. Before, 9, 11 and 12 did too. A notice lives for 14
# days, so those three can go 14 days after the last run of a branch with the older workflow.
COMPILER_PARTS = (1, 2, 3, 9, 11, 12, 13)
STOPS = [STOP, "disagreement-x86_64-compiler", *(f"disagreement-x86_64-compiler-{part}" for part in COMPILER_PARTS)] + [
    f"disagreement-aarch64-{system}-{loads}" for system in ("linux", "macos") for loads in ("plain", "ordered")
]


def last_disagreement():
    """These notices live longer than the proofs. If any list is unavailable, use no earlier proof."""
    return max((item["created_at"] for notice in STOPS for item in earlier.artifacts(notice, complete=True)), default="")


def settled(since):
    """Fail if any attempt of this run left a notice since all jobs were started, which was in the attempt `since`, or in the first
    if that isn't known. GitHub lists the artifacts of all attempts with their times, also those of a job that ran again since,
    and expired ones. Without a complete list there is no answer, and that fails too."""
    run = f"runs/{int(os.environ['GITHUB_RUN_ID'])}"
    began = json.loads(earlier.get(f"{run}/attempts/{int(since or 1)}"))["run_started_at"]
    kept = earlier.listing(f"{run}/artifacts?per_page=100", "artifacts")
    if notices := sorted({item["name"] for item in kept if "disagreement" in item["name"] and item["created_at"] >= began}):
        raise ValueError(f"an earlier attempt left {', '.join(notices)}. Run all jobs again from scratch, not only the failed ones")
    earlier.tell("No attempt of this run found a disagreement since all its jobs were started.")


def name():
    return "library-" + kept_proofs.name(RATTLE)


def output(key, value):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
        print(f"{key}={value}", file=stream)


def in_main(commit):
    """A branch name doesn't tell us whether the commit reached main. Ask for the common ancestor."""
    if not re.fullmatch("[0-9a-f]{40}", commit):
        return False
    path = f"repos/{os.environ['GITHUB_REPOSITORY']}/compare/{commit}...main?per_page=1"
    data = json.loads(subprocess.check_output(["gh", "api", path]))
    return data["merge_base_commit"]["sha"] == commit


def complete(run, numbers=None):
    """Even on main a run of named targets can be green. Only 'all tests' counts."""
    if run["head_repository_id"] != run["repository_id"]:
        return False
    path = f"runs/{run['id']}"
    info = json.loads(earlier.get(path))
    if not (
        isinstance(info["path"], str)
        and info["path"].partition("@")[0] == ".github/workflows/tests.yml"
        and info["event"] == "workflow_dispatch"
        and info["head_sha"] == run["head_sha"]
        and info["head_branch"] == run["head_branch"]
        and info["conclusion"] == "success"
        and info["run_attempt"] == 1
        and (numbers is None or info["run_number"] in numbers)
    ):
        return False
    jobs = earlier.listing(path + "/jobs?per_page=100", "jobs")
    return [job["conclusion"] for job in jobs if job["name"] == "all tests"] == ["success"] and in_main(run["head_sha"])


def usable(item, after, limit):
    """Ignore incomplete metadata before using up one of the lookups for a run."""
    try:
        return (
            item["created_at"] > after
            and isinstance(item["workflow_run"]["head_branch"], str)
            and type(item["id"]) is int
            and item["id"] > 0
            and type(item["size_in_bytes"]) is int
            and 0 < item["size_in_bytes"] <= limit
            and re.fullmatch("sha256:[0-9a-f]{64}", item["digest"]) is not None
        )
    except (KeyError, TypeError):
        return False


def find():
    """Select once for all the parts. Without a suitable archive, leave the build as it was."""
    try:
        copies = earlier.artifacts(name())
        if not copies:
            return
        after = last_disagreement()
        # Reserve lookups for main after a busy day of branch runs. Skip stale and overlarge copies before counting.
        recent = [item for item in copies if usable(item, after, kept_proofs.MOST_BYTES)]
        others = sorted(recent[8:], key=lambda item: item["workflow_run"]["head_branch"] != "main")
    except (*kept_proofs.WRONG, TypeError) as why:
        earlier.tell(f"No library to compare from main. Each part will check its own. {why}")
        return
    for item in recent[:8] + others[:2]:
        try:
            if not complete(run := item["workflow_run"]):
                continue
            picked = {"id": int(item["id"]), "digest": item["digest"], "run": int(run["id"])}
        except (*kept_proofs.WRONG, TypeError) as why:
            earlier.tell(f"Couldn't check this copy, trying the next one. {why}")
            continue
        output("library", json.dumps(picked))
        earlier.tell(f"Checking the library from run {run['id']} at {run['head_sha']} against fresh proofs of this commit.")
        return


def download(picked, folder):
    """The zip holds just one file, larger than earlier.fetch allows for a compiler."""
    raw = earlier.get(f"artifacts/{picked['id']}/zip")
    if picked["digest"] != "sha256:" + hashlib.sha256(raw).hexdigest():
        raise ValueError("the library doesn't have the digest that GitHub gives")
    path = folder / "checked.tar.zst"
    with zipfile.ZipFile(io.BytesIO(raw)) as files:
        if files.namelist() != [path.name] or files.getinfo(path.name).file_size > kept_proofs.MOST_PACKED:
            raise ValueError("expected just a packed library")
        with files.open(path.name) as source, path.open("xb") as target:
            shutil.copyfileobj(source, target, 1 << 20)
    return path


def destination(root, relative=kept_proofs.KEPT):
    """Under proof-lookup the parent alone moves the directory into the build, after the timeout ends."""
    where = root / relative
    stage = os.environ.get("PROOF_STAGE")
    return Path(stage) / where.name if stage else where


def get():
    """No partial download goes into the build."""
    try:
        picked = json.loads(os.environ["LIBRARY"])
        where = destination(RATTLE)
        with tempfile.TemporaryDirectory(dir=where.parent) as work:
            folder = Path(work)
            archive = download(picked, folder)
            entries = folder / "entries"
            entries.mkdir()
            kept_proofs.unpack(archive, entries)
            entries.rename(where)
    except (*kept_proofs.WRONG, RuntimeError, EOFError) as why:
        earlier.tell(f"Couldn't take the earlier library. Checking it here. {why}")
        return
    output("checked", "share")


def digest(file):
    total = hashlib.sha256()
    with file.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            total.update(block)
    return total.hexdigest()


def collect(part, tested="success"):
    """Keep what each step said, even when another step failed partway through."""
    fresh, offered = int(part) == MAKER, []
    steps, errors = receipts.read(RATTLE)
    errors += receipts.faults(RATTLE, steps)
    for it in steps:
        stored = RATTLE / kept_proofs.KEPT / f"{it.key}.tar"
        try:
            if it.what == "began" and it.key and stored.exists():  # so an earlier run proved it
                offered.append([it.step, it.key, digest(stored)])
        except OSError as why:
            errors.append(f"unreadable copy of {it.step}. {why!r}")
    # What another part made besides is compared, but it took none of that.
    count = Counter(it.step for it in of_library(steps) if fresh or it.what == "taken")
    errors += [f"more than one configuration made {step}" for step in count if count[step] > 1]
    if fresh:
        errors += [f"the fresh build used a stored proof for {it.step}" for it in of_library(steps) if it.what == "taken"]
        if not count and not any(it.what == "began" for it in steps):
            errors.append("it did not record a fresh library")
    # A partial report can't supply a future run. It can still show a conflict with a step in this one.
    if tested != "success":
        errors.append("it did not finish successfully")
    receipts.report(f"library-{part}.json", int(part), tested, steps, errors, offered)
    earlier.tell(f"Part {part} {'checked' if fresh else 'took'} {len(count)} library steps.")
    if errors:
        raise ValueError(f"part {part}: {errors[0]}")  # A partial report may show a discrepancy, but can never earn a pass.


def of_library(steps):
    """Those that this part can hand on. The theorems of the compiler have a sample of their own (target_proofs.py)."""
    return [it for it in steps if it.key and it.what != "began" and not it.step.startswith("compiler/")]


def pack():
    """The report has already been written. Failing to pack a copy for a future run can't spoil it."""
    data, made = receipts.reports(".", "library")[0][MAKER], {}
    if not data["whole"]:
        raise ValueError("a partial report supplies no library")
    for it in of_library(data["steps"]):
        entry = RATTLE / it.place(f"{it.step}.record") / f"{it.key}.tar"
        if digest(entry) != it.archive:
            raise ValueError(f"{entry} isn't what its step made")
        made[entry.name] = entry
    kept_proofs.archive(RATTLE / FOLDER, made, "name", name())


def compare(folder):
    """A failure may itself be due to a bad copy. Look for disagreements even if another report is missing."""
    folder = Path(folder)
    reports, errors = receipts.reports(folder, "library")
    twice, times = receipts.compare(reports), 0
    made = [it for it in of_library(reports[MAKER]["steps"]) if it.what == "made"] if MAKER in reports else []
    fresh, names = {(it.step, it.key) for it in made}, {it.step for it in made}
    for part, data in reports.items() if made else ():
        for it in of_library(data["steps"]):
            if it.what != "taken" or part == MAKER:
                continue
            times += 1
            # A damaged report fails the run. Only contrary evidence stops the next run from reusing proofs.
            if (it.step, it.key) not in fresh and (it.step in names or reports[MAKER]["whole"]):
                receipts.disagree(f"part {part} took {it.step} with the key {it.key}, but no fresh step matches it")
    if not made:
        errors.insert(0, f"no fresh library to compare with in part {MAKER}")
    # Check completeness after looking at all the available reports, including ones from failed test jobs.
    if errors:
        raise ValueError(f"{len(errors)} faults in the reports. {'. '.join(errors[:2])}")
    [results] = folder.glob(f"results-{MAKER}-of-*.json")
    count = int(results.stem.rsplit("-", 1)[1])
    for part in range(1, count + 1):
        if not (folder / f"results-{part}-of-{count}.json").is_file():
            raise ValueError(f"missing results for part {part}")
        if part not in reports:
            raise ValueError(f"missing library report for part {part}")
    if len(reports) != count or len(list(folder.glob("results-*-of-*.json"))) != count:
        raise ValueError("reports and results must come from the same parts")
    if os.environ.get("USE_ANSWERS") != "on":
        earlier.tell(f"All {times} library steps taken matched fresh proofs in part {MAKER}.")
    earlier.tell(f"{len(twice)} files of proof steps were made by two parts or more, with equal bytes.")


if __name__ == "__main__":
    _, action, *args = sys.argv
    actions = {"find": find, "get": get, "collect": collect, "pack": pack, "settled": settled, "compare": compare}
    actions[action](*args)
