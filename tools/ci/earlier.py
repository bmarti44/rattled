#!/usr/bin/env python3
"""What an earlier run of ours kept as an artifact, under a name with a hash of all that it was made from.

    earlier.py NAME FOLDER [FILE...]    unpacks the newest of that name into the folder, and fails if there is none

With names of files it writes only these, as plain files whatever else is there. It fails if one is missing, is there twice
or is larger than any that we keep.

It needs GH_TOKEN and GITHUB_REPOSITORY. A run for an outside pull request can keep a thing under any name, but it belongs to
another repository. So can a run on a branch of ours that has outside code, and that one does count here, for a week. So no
result of a trial lets anything into main.
"""

import hashlib
import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

LARGEST = 300_000_000  # bytes of one file


def get(path):
    path = f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/{path}"
    return subprocess.run(["gh", "api", path], check=True, stdout=subprocess.PIPE).stdout


def listing(path, field):
    """When a missing item would let us reuse a proof, require a complete list from GitHub."""
    first = json.loads(get(path))
    items = first[field]
    total = first["total_count"]
    if type(total) is not int or total < 0 or not isinstance(items, list):
        raise ValueError("invalid count or list from GitHub")
    for page in range(2, (total + 99) // 100 + 1):
        more = json.loads(get(f"{path}&page={page}"))
        if (
            type(more["total_count"]) is not int
            or more["total_count"] != total
            or not isinstance(more[field], list)
            or not more[field]
        ):
            raise ValueError("GitHub's list changed during the lookup")
        items.extend(more[field])
    if len(items) != total or len({item["id"] for item in items}) != total:
        raise ValueError("incomplete or repeated results from GitHub")
    return items


def artifacts(name, *, complete=False):
    """Those of our own runs, the newest first. GitHub sets each one's `workflow_run`, and no run can choose that."""
    path = f"artifacts?name={name}&per_page=100"
    found = listing(path, "artifacts") if complete else json.loads(get(path))["artifacts"]
    runs = [(it, it["workflow_run"]) for it in found if not it["expired"]]
    return [it for it, run in runs if run["head_repository_id"] == run["repository_id"]]


def fetch(artifact, folder, *files):
    content = get(f"artifacts/{artifact['id']}/zip")
    if artifact["digest"] != f"sha256:{hashlib.sha256(content).hexdigest()}":
        raise ValueError(f"artifact {artifact['id']} hasn't the digest that GitHub gives for it")
    with zipfile.ZipFile(io.BytesIO(content)) as file:
        for name in files:
            if file.namelist().count(name) != 1 or file.getinfo(name).file_size > LARGEST:
                raise ValueError(f"artifact {artifact['id']} hasn't one {name} of a plausible size")
            Path(folder, name).write_bytes(file.read(name))
        if not files:
            file.extractall(folder)


def tell(*lines):
    """Also on the run's page."""
    print(*lines, sep="\n", flush=True)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as file:
            file.write("\n".join(lines) + "\n")


def main(name, folder, *files):
    try:
        if not (found := artifacts(name)):
            return f"No earlier run has {name}"
        tell(f"Taking {name} from run {found[0]['workflow_run']['id']}")
        return fetch(found[0], folder, *files)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError, zipfile.BadZipFile) as error:
        return f"error: {error}"


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]) if len(sys.argv) > 2 else __doc__)
