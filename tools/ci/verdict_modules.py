# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Complete proof steps for the two in-tree verdict tests, from two makers in this run.

Each maker measures its own files when its ordinary proof step finishes. Only the first packs.
The scheduler supplies primary/ and other/ together or neither. This is separate from run-steps,
whose entries intentionally omit the modules. checked.sh itself checks the input key and every
output again in the verdict's checkout. A miss there just builds locally.
"""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import receipts

STEPS = tuple(f"library/{name}/{name}.{kind}" for name in ("core", "std") for kind in ("contracts", "theorem"))


def digest(file):
    if file.is_symlink() or not file.is_file():
        raise ValueError(f"expected an ordinary file at {file}")
    total = hashlib.sha256()
    with file.open("rb") as source:
        for block in iter(lambda: source.read(1 << 20), b""):
            total.update(block)
    return total.hexdigest()


def module_hash(folder):
    """The directory hash of checked.sh, including long names, run-N and any other files."""
    paths = []

    def visit(path):
        if path.is_symlink() or not path.is_dir():
            raise ValueError(f"expected a directory at {path}")
        for item in path.iterdir():
            if item.is_dir():
                visit(item)
            else:
                paths.append(item.relative_to(folder).as_posix())

    visit(folder)
    if "no-module-files" in paths or not any(
        name.endswith(".oantt") and Path(name).parent in (Path(), Path("long")) for name in paths
    ):
        raise ValueError(f"{folder} has no modules")
    result = hashlib.sha256()
    for name in sorted(paths, key=os.fsencode):
        if any(c in name for c in "\\\n\r"):
            raise ValueError(f"unexpected module name in {folder}")
        result.update(os.fsencode(f"{digest(folder / name)}  ./{name}\n"))
    return result.hexdigest()


def contents(key, outputs):
    return "\n".join([key, *(f"{value}  {name}" for name, value in outputs.items())]) + "\n"


def pack(bin_dir, entry, key, outputs):
    """Write the existing compressed format with the module folder as one more output."""
    with tempfile.TemporaryDirectory() as temp:
        Path(temp, "key").write_text(contents(key, outputs), encoding="ascii")
        subprocess.run(
            [
                "tar",
                "-I",
                "zstd -T1 -1",
                "--sort=name",
                "--mtime=@0",
                "--owner=0",
                "--group=0",
                "--numeric-owner",
                "--mode=u=rwX,go=rX,a-st",
                "--hard-dereference",
                "-cf",
                entry,
                "-C",
                bin_dir.resolve(),
                *outputs,
                "-C",
                temp,
                "key",
            ],
            check=True,
        )
    return digest(entry)


def make(rattle, steps, dest, run, maker, *, primary):
    """Use only this job's own made, keyed, filed steps. Preserve the action's output order."""
    dest.mkdir(parents=True)
    files = {}
    for it in steps:
        if it.step not in STEPS or it.what != "made" or not it.key or it.modules != "filed":
            continue
        receipts.checked(it)
        if it.step in files:
            raise ValueError(f"ambiguous maker of {it.step}")
        bin_dir = rattle / it.configuration
        for name, expected in it.outputs.items():
            if digest(bin_dir / name) != expected:
                raise ValueError(f"{name} changed after it was made")
        cache = it.step + ".cache"
        outputs = it.outputs | {cache: module_hash(bin_dir / cache)}
        data = files[it.step] = {"key": it.key, "outputs": outputs}
        if primary:
            data["packed"] = pack(bin_dir, dest / (it.key + ".tar"), it.key, outputs)
    report = {"run": run, "maker": maker, "files": files}
    (dest / "manifest.json").write_text(json.dumps(report, indent=2), encoding="ascii")


def install(source, cache, run):
    """A missing step costs time. A disagreement fails the job before the tests start."""
    primary, other = (json.loads((source / name / "manifest.json").read_text(encoding="ascii")) for name in ("primary", "other"))
    if not run or run != primary["run"] or run != other["run"] or primary["maker"] == other["maker"]:
        raise ValueError("need two independent makers from this attempt")
    for step in STEPS:
        if step not in primary["files"] or step not in other["files"]:
            continue
        data = primary["files"][step]
        key, packed = data["key"], data.pop("packed")
        if data != other["files"][step] or not receipts.HASH.fullmatch(key) or step + ".cache" not in data["outputs"]:
            raise ValueError(f"verdict module makers disagree about {step}")
        archive = source / "primary" / (key + ".tar")
        if digest(archive) != packed:
            raise ValueError(f"damaged archive of {step}")
        actual = subprocess.check_output(["tar", "--zstd", "-xOf", archive, "key"])
        if actual != contents(key, data["outputs"]).encode("ascii"):
            raise ValueError(f"{step} packed different files")
        folder = cache / "modules" / step
        folder.mkdir(parents=True)
        shutil.copyfile(archive, folder / archive.name)
        print(f"Offering {step} with modules ({archive.stat().st_size} bytes)")
