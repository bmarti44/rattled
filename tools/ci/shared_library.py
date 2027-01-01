# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Ordinary x86-64 test jobs can start with a copy of the library while one of them checks it from scratch.

Only a full green run whose commit is in main can supply copies. No trial, tag, release or run on a large
machine takes them here. The final job requires every step taken to have the same inputs and the same
output bytes as a fresh step of this very run. A missing or different step fails the run. So does one that a part began and
didn't end. If it was proved elsewhere with the same key, that is a disagreement too. All tests run as usual.

Each proof step leaves a receipt (receipts.py), also in a part that takes nothing. So the final job also compares what several
parts made at the same path, whether or not the step has a key.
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
from pathlib import Path

import earlier
import kept_proofs
import receipts

# Part 4 runs variants_test. It already checks the logic and the standard library that the programs use.
MAKER = 4
RATTLE = kept_proofs.RATTLE
FOLDER = "build/shared-library"
# Beside its steps, whose names all end in .record, a report has these: the keys of steps that didn't come to an end, and of those
# that an earlier run proved; each key and hash that any configuration made or took; the hash of each file that a step made here;
# and each step that didn't come to an end, by its path.
UNENDED, PROVED, COPIES, FILES, OPEN = "unended", "proved", "copies", "files", "open"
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
    """Keep each step's input hash and archive digest, even when another step failed partway through."""
    fresh = int(part) == MAKER
    steps, errors, more = {}, [], {UNENDED: {}, PROVED: {}, COPIES: {}}
    found, wrong = receipts.read(RATTLE)
    wrong += receipts.astray(RATTLE, found)
    for it in receipts.unended(found):
        if it.key:
            more[UNENDED].setdefault(f"{it.step}.record", []).append(it.key)
            if (RATTLE / kept_proofs.KEPT / f"{it.key}.tar").exists():
                more[PROVED].setdefault(f"{it.step}.record", []).append(it.key)
        wrong.append(f"part {part}: {receipts.said(it)}")
    for it in found:
        # The theorems of the compiler have a comparison of their own (target_proofs.py).
        if it.what == "began" or not it.key or it.step.startswith("compiler/"):
            continue
        step = f"{it.step}.record"
        digests = more[COPIES].setdefault(step, {}).setdefault(it.key, [])
        digests += [it.archive] if it.archive not in digests else []
        if fresh and it.what == "taken":
            wrong.append(f"the fresh build used a stored proof for {step}")
        elif fresh or it.what == "taken":  # what another part made besides is compared, but it took none of that
            if step in steps:
                wrong.append(f"more than one configuration made {step}")
            steps.setdefault(step, [it.key, it.archive])
    more |= {FILES: receipts.files_of(found), OPEN: sorted({f"{it.configuration}/{it.step}" for it in receipts.unended(found)})}
    errors += map(ValueError, wrong)
    if fresh and not steps and not more[UNENDED]:
        errors.append(ValueError(f"part {part} did not record a fresh library"))
    # A partial report can't supply a future run. It can still show a conflict with a step in this one.
    if tested != "success":
        errors.append(ValueError(f"part {part} did not finish successfully"))
    suffix = "-partial" if errors else ""
    report = Path(f"library-{part}{suffix}.json")
    temporary = report.with_suffix(".tmp")
    temporary.write_text(json.dumps(steps | more, sort_keys=True), encoding="utf-8")
    temporary.replace(report)
    earlier.tell(f"Part {part} {'checked' if fresh else 'took'} {len(steps)} library steps.")
    if errors:
        raise errors[0]  # A partial report may show a discrepancy, but can never earn a pass.


def pack():
    """The report has already been written. Failing to pack a copy for a future run can't spoil it."""
    steps = json.loads(Path(f"library-{MAKER}.json").read_text(encoding="utf-8"))  # a whole one, so all ended
    made = {}
    for step, (key, archive) in [it for it in steps.items() if it[0].endswith(".record")]:
        [entry] = (RATTLE / "bazel-out").glob(f"*/bin/{step}/{key}.tar")
        if digest(entry) != archive:
            raise ValueError(f"{entry} isn't what its step made")
        made[entry.name] = entry
    kept_proofs.archive(RATTLE / FOLDER, made, "name", name())


def keys_in(lists, name, file, errors):
    """The step and key of each entry of such a list. One that can't be read hides no other."""
    its = lists.get(name, {})
    for step, keys in its.items() if isinstance(its, dict) else [(None, None)]:
        for key in keys if isinstance(keys, (list, dict)) else [None]:
            if isinstance(key, str) and receipts.HASH.fullmatch(key):
                yield step, key
            else:
                errors.append(ValueError(f"unreadable list {name} in {file}"))


def compare(folder):
    """A failure may itself be due to a bad copy. Look for disagreements even if another report is missing."""
    folder = Path(folder)
    reports, lists, errors, partial, unended, proved, copies = {}, {}, [], set(), {}, {}, {}
    maker_error = None
    # A complete report takes precedence for comparisons. A duplicate still fails the run.
    files = sorted(folder.glob("library-*.json"), key=lambda f: (f.name.endswith("-partial.json"), f.name))
    for file in files:
        try:
            match = re.fullmatch(r"library-([1-9][0-9]*)(-partial)?\.json", file.name)
            if not match:
                raise ValueError(f"unexpected report {file.name}")
            part = int(match[1])
            if part in reports:
                raise ValueError(f"more than one library report for part {part}")
            steps = json.loads(file.read_text(encoding="utf-8"))
            if not isinstance(steps, dict):
                raise ValueError(f"expected steps by name in {file.name}")
            if match[2]:
                partial.add(part)
                errors.append(ValueError(f"partial library report for part {part}"))
            lists[part] = {name: steps.pop(name) for name in (UNENDED, PROVED, COPIES, FILES, OPEN) if name in steps}
            unended |= dict.fromkeys(keys_in(lists[part], UNENDED, file.name, errors), f"part {part}")
            proved |= dict.fromkeys(keys_in(lists[part], PROVED, file.name, errors), f"part {part}")
            for step, key in keys_in(lists[part], COPIES, file.name, errors):
                its = lists[part][COPIES][step]
                digests = its[key] if isinstance(its, dict) else None
                if not receipts.are_hashes(digests):
                    errors.append(ValueError(f"unreadable list {COPIES} in {file.name}"))
                    continue
                for digest in digests:
                    copies.setdefault((step, key), {}).setdefault(digest, f"part {part}")
            for step, pair in steps.items():
                if not (
                    isinstance(pair, list)
                    and len(pair) == 2
                    and all(isinstance(item, str) and re.fullmatch("[0-9a-f]{64}", item) for item in pair)
                ):
                    errors.append(ValueError(f"missing or invalid hashes for {step} in {file.name}"))
                    partial.add(part)
                    steps[step] = None
            reports[part] = steps
        except (OSError, ValueError) as why:
            if file.name in (f"library-{MAKER}.json", f"library-{MAKER}-partial.json") and MAKER not in reports:
                maker_error = maker_error or ValueError(f"couldn't read {file.name}: {why}")
            errors.append(why)
    proved |= {which: next(iter(its.values())) for which, its in copies.items()}
    proved |= {(step, item[0]): f"part {part}" for part, steps in reports.items() for step, item in steps.items() if item}
    for (step, key), part in unended.items():
        if (step, key) in proved:
            receipts.disagree(f"{part} began {step} and didn't end it, but {proved[step, key]} has a proof with its key {key}")
    made, times = reports.get(MAKER), 0
    for part, taken in reports.items() if made else ():
        if part == MAKER:
            continue
        for step, item in taken.items():
            # A damaged report fails the run. Only contrary evidence stops the next run from reusing proofs.
            if item is None or (step in made and made[step] is None):
                continue
            if step not in made and MAKER in partial:
                continue
            if step not in made or item != made[step]:
                receipts.disagree(f"part {part} took {step} but no fresh step matches it")
            times += 1
    for (step, key), its in copies.items():
        if len(its) > 1:
            receipts.disagree(f"{' and '.join(sorted({*its.values()}))} had different files for {step} with the key {key}")
    twice, unread = receipts.compare_files(lists)
    errors += map(ValueError, unread)
    if not made:
        why = "no fresh library to compare with"
        if errors:
            first = maker_error or errors[0]
            raise ValueError(f"{why}: {first}") from first
        raise ValueError(why)
    # Check completeness after looking at all the available reports, including ones from failed test jobs.
    if errors:
        raise maker_error or errors[0]
    [results] = folder.glob(f"results-{MAKER}-of-*.json")
    count = int(results.stem.rsplit("-", 1)[1])
    for part in range(1, count + 1):
        if not (folder / f"results-{part}-of-{count}.json").is_file():
            raise ValueError(f"missing results for part {part}")
        if part not in reports:
            raise ValueError(f"missing library report for part {part}")
    if len(reports) != count or len(list(folder.glob("results-*-of-*.json"))) != count:
        raise ValueError("reports and results must come from the same parts")
    earlier.tell(f"All {times} library steps taken matched fresh proofs in part {MAKER}.")
    earlier.tell(f"{len(twice)} files of proof steps were made by two parts or more, with equal bytes.")


if __name__ == "__main__":
    _, action, *args = sys.argv
    actions = {"find": find, "get": get, "collect": collect, "pack": pack, "settled": settled, "compare": compare}
    actions[action](*args)
