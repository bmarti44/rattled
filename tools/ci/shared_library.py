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
        copies = earlier.artifacts(name())[:10]
        if not copies:
            return
        # Don't use ANY earlier set of proofs after a disagreement. These notices live longer than the proofs.
        after = max((item["created_at"] for item in earlier.artifacts(STOP)), default="")
        for item in copies:
            if item["created_at"] <= after or item["size_in_bytes"] > kept_proofs.MOST_BYTES:
                continue
            if complete(run := item["workflow_run"]):
                picked = {"id": int(item["id"]), "digest": item["digest"], "run": int(run["id"])}
                output("library", json.dumps(picked))
                earlier.tell(f"Checking the library from run {run['id']} at {run['head_sha']} against fresh proofs of this commit.")
                break
    except kept_proofs.WRONG as why:
        earlier.tell(f"No library to compare from main. Each part will check its own. {why}")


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
    picked = json.loads(os.environ["LIBRARY"])
    with tempfile.TemporaryDirectory(dir=RATTLE / "build") as work:
        folder = Path(work)
        try:
            archive = download(picked, folder)
            entries = folder / "entries"
            entries.mkdir()
            kept_proofs.unpack(archive, entries)
        except kept_proofs.WRONG as why:
            earlier.tell(f"Couldn't take the library from run {picked['run']}. Checking it here. {why}")
            return
        entries.rename(RATTLE / kept_proofs.KEPT)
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
    made, steps = {}, {}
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
            made[entry.name] = entry
        elif entry.suffix == ".taken":
            entry = RATTLE / kept_proofs.KEPT / entry.with_suffix(".tar").name
        else:
            continue  # This part ran the step itself.
        if step in steps:
            raise ValueError(f"more than one configuration made {step}")
        steps[step] = [entry.stem, digest(entry)]
    if fresh and not made:
        raise ValueError(f"part {part} did not record a fresh library")
    if fresh and os.environ["GITHUB_RUN_ATTEMPT"] == "1":
        kept_proofs.archive(RATTLE / FOLDER, made, "name", name())
    Path(f"library-{part}.json").write_text(json.dumps(steps, sort_keys=True), encoding="utf-8")
    earlier.tell(f"Part {part} {'checked' if fresh else 'took'} {len(steps)} library steps.")


def compare(folder):
    """Every part reports, even if it took nothing. Read each report beside the test results it belongs to."""
    folder = Path(folder)
    count = len(list(folder.glob("results-*-of-*.json")))
    reports = {}
    for part in range(1, count + 1):
        if not (folder / f"results-{part}-of-{count}.json").is_file():
            raise ValueError(f"missing results for part {part}")
        reports[part] = json.loads((folder / f"library-{part}.json").read_text(encoding="utf-8"))
    made = reports.pop(MAKER, None)
    if not made:
        raise ValueError("no fresh library to compare with")
    times = 0
    for part, taken in reports.items():
        for step, item in taken.items():
            if step not in made or item != made[step]:
                raise ValueError(f"part {part} took {step} but no fresh step matches it. Run all jobs again from scratch")
            times += 1
    earlier.tell(f"All {times} library steps taken matched fresh proofs in part {MAKER}.")


if __name__ == "__main__":
    _, action, *args = sys.argv
    {"find": find, "get": get, "collect": collect, "compare": compare}[action](*args)
