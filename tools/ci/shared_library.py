# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Ordinary x86-64 test jobs can start with a copy of the library while one of them checks it from scratch.

Only a full green run whose commit is in main can supply copies. No trial, tag, release or run on a large
machine takes them here. The final job requires every step taken to have the same inputs and the same
output bytes as a fresh step of this very run. A missing or different step fails the run. All tests run as usual.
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

# Part 4 runs variants_test. It already checks the logic and the standard library that the programs use.
MAKER = 4
RATTLE = kept_proofs.RATTLE
FOLDER = "build/shared-library"
STOP = "library-disagreement"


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


def complete(run):
    """Even on main a run of named targets can be green. Only 'all tests' counts."""
    if run["head_repository_id"] != run["repository_id"]:
        return False
    path = f"runs/{run['id']}"
    info = json.loads(earlier.get(path))
    if not (
        info["path"] == ".github/workflows/tests.yml"
        and info["event"] == "workflow_dispatch"
        and info["head_sha"] == run["head_sha"]
        and info["head_branch"] == run["head_branch"]
        and info["conclusion"] == "success"
        and info["run_attempt"] == 1
    ):
        return False
    jobs = json.loads(earlier.get(path + "/jobs?per_page=100"))["jobs"]
    return [job["conclusion"] for job in jobs if job["name"] == "all tests"] == ["success"] and in_main(run["head_sha"])


def find():
    """Select once for all the parts. Without a suitable archive, leave the build as it was."""
    try:
        copies = earlier.artifacts(name())
        if not copies:
            return
        # These notices live longer than the proofs. If the list is unavailable, use nothing.
        after = max((item["created_at"] for item in earlier.artifacts(STOP)), default="")
    except kept_proofs.WRONG as why:
        earlier.tell(f"No library to compare from main. Each part will check its own. {why}")
        return
    # Bound the number of lookups, but keep one place for main itself even after a busy day of branch runs.
    main = next((item for item in copies if item.get("workflow_run", {}).get("head_branch") == "main"), None)
    choices = copies[:10]
    if main and main not in choices:
        choices[-1] = main
    for item in choices:
        try:
            if item["created_at"] <= after or item["size_in_bytes"] > kept_proofs.MOST_BYTES:
                continue
            if complete(run := item["workflow_run"]):
                picked = {"id": int(item["id"]), "digest": item["digest"], "run": int(run["id"])}
                output("library", json.dumps(picked))
                earlier.tell(f"Checking the library from run {run['id']} at {run['head_sha']} against fresh proofs of this commit.")
                break
        except kept_proofs.WRONG as why:
            earlier.tell(f"Couldn't check this copy, trying the next one. {why}")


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


def get():
    """No partial download goes into the build."""
    try:
        picked = json.loads(os.environ["LIBRARY"])
        with tempfile.TemporaryDirectory(dir=RATTLE / "build") as work:
            folder = Path(work)
            archive = download(picked, folder)
            entries = folder / "entries"
            entries.mkdir()
            kept_proofs.unpack(archive, entries)
            entries.rename(RATTLE / kept_proofs.KEPT)
    except kept_proofs.WRONG as why:
        earlier.tell(f"Couldn't take the earlier library. Checking it here. {why}")
        return
    output("checked", "share")


def digest(file):
    total = hashlib.sha256()
    with file.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            total.update(block)
    return total.hexdigest()


def collect(part):
    """Keep each step's input hash from checked.sh and the digest of its deterministic tar file."""
    root = RATTLE / "bazel-out"
    fresh = int(part) == MAKER
    steps = {}
    for folder in sorted(root.glob("*/bin/**/*.record")):
        if not folder.is_dir():
            continue
        [entry] = folder.iterdir()
        step = str(Path(*folder.relative_to(root).parts[2:]))
        if not re.fullmatch(r"[0-9a-f]{64}\.(tar|taken)", entry.name):
            raise ValueError(f"unknown library record {entry}")
        if fresh:
            if entry.suffix != ".tar":
                raise ValueError(f"part {part} used a stored proof for {folder}")
        elif entry.suffix == ".taken":
            entry = RATTLE / kept_proofs.KEPT / entry.with_suffix(".tar").name
        else:
            continue  # This part ran the step itself.
        if step in steps:
            raise ValueError(f"more than one configuration made {step}")
        steps[step] = [entry.stem, digest(entry)]
    if fresh and not steps:
        raise ValueError(f"part {part} did not record a fresh library")
    Path(f"library-{part}.json").write_text(json.dumps(steps, sort_keys=True), encoding="utf-8")
    earlier.tell(f"Part {part} {'checked' if fresh else 'took'} {len(steps)} library steps.")


def pack():
    """The report has already been written. Failing to pack a copy for a future run can't spoil it."""
    steps = json.loads(Path(f"library-{MAKER}.json").read_text(encoding="utf-8"))
    made = {}
    for step, (key, _) in steps.items():
        [entry] = (RATTLE / "bazel-out").glob(f"*/bin/{step}/{key}.tar")
        made[entry.name] = entry
    kept_proofs.archive(RATTLE / FOLDER, made, "name", name())


def compare(folder):
    """A failure may itself be due to a bad copy. Look for disagreements even if another report is missing."""
    folder = Path(folder)
    reports = {int(file.stem.split("-")[1]): file for file in folder.glob("library-*.json")}
    if MAKER not in reports:
        raise ValueError("no fresh library to compare with")
    made = json.loads(reports[MAKER].read_text(encoding="utf-8"))
    if not made:
        raise ValueError("empty report for the fresh library")
    times = 0
    for part, file in reports.items():
        if part == MAKER:
            continue
        for step, item in json.loads(file.read_text(encoding="utf-8")).items():
            if step not in made or item != made[step]:
                why = f"part {part} took {step} but no fresh step matches it. Run all jobs again from scratch"
                Path(f"{STOP}.txt").write_text(why + "\n", encoding="utf-8")
                raise ValueError(why)
            times += 1
    # Check completeness after looking at all the available reports, including ones from failed test jobs.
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


if __name__ == "__main__":
    _, action, *args = sys.argv
    {"find": find, "get": get, "collect": collect, "pack": pack, "compare": compare}[action](*args)
