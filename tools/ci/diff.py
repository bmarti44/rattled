#!/usr/bin/env python3
"""Says which functions' MIR differs between main's compiler and this checkout's.

    diff.py MAIN TARGET    MAIN is a checkout of main, and both have their compiler in rattle/build/rattle

Each compiler builds the MIR of the Bazel target, and of all below it, from this checkout's sources. The folder
difference/ gets a summary and, if any MIR differs, all of it as text and what changed in that.
"""

import difflib
import filecmp
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RATTLE = Path(__file__).resolve().parents[2] / "rattle"
# How a file of MIR is written. A compiler can read another's files only if they agree on this.
FORMAT = [
    "compiler/mir/src",
    "compiler/encoding/src",
    "compiler/backend/bodies/src/foreign.rt",
    "compiler/backend/codegen/src/unit.rt",
    "compiler/limits/src",
]


def run(*command):
    return subprocess.run(command, cwd=RATTLE, check=True, stdout=subprocess.PIPE, text=True).stdout


def build(compiler, target, folder):
    """The target's files of MIR, copied to the folder. Only the compiler differs between two calls."""
    shutil.copy(compiler, RATTLE / "build/rattle")
    options = ["--noshow_progress", "--output_groups=mir", target]
    run("bazelisk", "build", "--norun_validations", *options)
    files = run("bazelisk", "cquery", "--output=files", *options).splitlines()
    for file in files:
        (folder / file).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(RATTLE / file, folder / file)  # which leaves out that Bazel's file is read-only
    return sorted(folder / file for file in set(files))


def parts(file):
    """The line that names the compiler that wrote a file, and the rest."""
    line, _, rest = file.read_bytes().partition(b"\n")
    return line + b"\n", rest


def agree(main):
    return not any(subprocess.run(["diff", "-rq", main / path, RATTLE / path]).returncode for path in FORMAT)


def functions(text):
    """The lines of each function, by its path. Those of two programs may share one."""
    found = {}
    for function in ("\n" + text).split("\nfn ")[1:]:
        path, *lines = function.splitlines()
        found.setdefault(path, []).extend(lines)
    return found


def differences(old, new):
    """What `diff` would say of each function that isn't the same in the two texts, by its path, and how many there are."""
    old, new = functions(old), functions(new)
    paths = list({**new, **old})
    changed = {path: (old.get(path, []), new.get(path, [])) for path in paths if old.get(path) != new.get(path)}
    return {path: list(difflib.unified_diff(*sides, "main", "edited", lineterm="")) for path, sides in changed.items()}, len(paths)


def summary(target, changed, count):
    """At most 36 lines."""
    lines = [f"{len(changed)} of {count} functions differ in {target} and all below it"]
    if not changed:
        return [*lines, "  Something else in their crates differs, such as a type's layout or a static"]
    lines += [f"  {path}" for path in list(changed)[:8]]
    if len(changed) > 8:
        lines.append(f"  and {len(changed) - 8} more")
    path, first = next(iter(changed.items()))
    return [line[:200] for line in [*lines, f"== {path}", *first][:36]]


def compare(main, target, out, work):
    compilers = {side: work / f"{side}-rattle" for side in ("main", "edited")}
    shutil.copy(main / "build/rattle", compilers["main"])
    shutil.copy(RATTLE / "build/rattle", compilers["edited"])
    old = build(compilers["main"], target, work / "main")
    # An edit of a document or a test leaves the compiler as it is.
    same = filecmp.cmp(*compilers.values(), shallow=False)
    new = old if same else build(compilers["edited"], target, work / "edited")
    if not new:
        raise SystemExit(f"error: {target} has no crate")
    if [parts(file)[1] for file in old] == [parts(file)[1] for file in new]:
        return [
            f"No difference: {target} and all below it have the same {len(new)} files of MIR, byte for byte",
            "  This doesn't compare what comes after MIR, such as optimizations",
        ]
    if agree(main):
        # The edited compiler explains both, so that a change to `explain` is no difference.
        compilers["main"] = compilers["edited"]
        for file in old:
            file.write_bytes(parts(new[0])[0] + parts(file)[1])
    for side, files in (("main", old), ("edited", new)):
        run(compilers[side], "explain", "--crate-name", "any", "--output", out / f"{side}.txt", *files)
    changed, count = differences(*((out / f"{side}.txt").read_text(encoding="utf-8") for side in compilers))
    texts = ["\n".join([f"== {path}", *lines, ""]) for path, lines in changed.items()]
    (out / "changes.diff").write_text("".join(texts), encoding="utf-8")
    return summary(target, changed, count)


def main(checkout, target):
    out = Path("difference").resolve()
    out.mkdir()
    with tempfile.TemporaryDirectory() as work:
        lines = compare(Path(checkout).resolve() / "rattle", target, out, Path(work))
    (out / "summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]) if len(sys.argv) == 3 else __doc__)
