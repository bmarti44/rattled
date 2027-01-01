# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Asks Bazel what the comparison of proofs takes for granted, and breaks each rule once that only Bazel can show.

1. The small compiler of an ARM64 job needs no proof step, so its build can run before the receipts are on.
2. check_kept.py notices a checked logic without its ending, one without a receipt, and a take without the hashes of its files.
3. How fast this machine hashes.
"""

import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RATTLE = ROOT / "rattle"
sys.path[:0] = [str(ROOT / "tools/dev"), str(ROOT / "tools/ci")]
import check_kept  # noqa: E402
import pinned  # noqa: E402
import receipts  # noqa: E402

bad = []


def needed(label, *options):
    """Each step that the files of this target need: from them down through the inputs."""
    command = [pinned.path("bazelisk"), "aquery", "--noshow_progress", "--output=jsonproto", "--include_commandline=false"]
    graph = json.loads(subprocess.check_output([*command, *options, f"deps({label})"], cwd=RATTLE))
    parts = {it["id"]: it for it in graph["pathFragments"]}

    def path(number):
        names = []
        while number:
            names.append(parts[number]["label"])
            number = parts[number].get("parentId")
        return "/".join(reversed(names))

    files = {it["id"]: path(it["pathFragmentId"]) for it in graph["artifacts"]}
    sets = {it["id"]: it for it in graph["depSetOfFiles"]}
    targets = {it["id"]: it["label"] for it in graph["targets"]}
    maker = {output: number for number, it in enumerate(graph["actions"]) for output in it.get("outputIds", ())}
    wait = [it for it, name in files.items() if name.endswith("/bin/" + label[2:].replace(":", "/"))]
    print("asked for", [files[it] for it in wait])
    steps, seen = {}, set()
    while wait:
        number = maker.get(wait.pop())
        if number is None or number in steps:
            continue
        action = graph["actions"][number]
        steps[number] = (action["mnemonic"], targets[action["targetId"]], [files[it] for it in action["outputIds"]])
        todo = [*action.get("inputDepSetIds", ())]
        while todo:
            it = todo.pop()
            if it not in seen:
                seen.add(it)
                wait += sets[it].get("directArtifactIds", ())
                todo += sets[it].get("transitiveDepSetIds", ())
    print("the whole graph", Counter(it["mnemonic"] for it in graph["actions"]).most_common(12))
    return [*steps.values()]


label = "//targets/aarch64-linux/tests:compiler"
steps = needed(label, "--define=target=aarch64-linux")
kinds = Counter(kind for kind, *_ in steps)
print("needed", kinds.most_common(), flush=True)
made = [file for *_, files in steps for file in files]
proofs = [it for it in made if receipts.PROOF.fullmatch(Path(it).name) or receipts.LOGIC.fullmatch(Path(it).name)]
if proofs or not any(kind.startswith("Rattle") for kind in kinds):
    bad.append(f"the small compiler needs {len(proofs)} proofs: {proofs[:5]}")
print(f"{len(steps)} steps with {len(made)} files, and {len(proofs)} of them are proofs", flush=True)


def notices(name, file, old, new, check):
    path = RATTLE / file
    text = path.read_text()
    if text.count(old) != 1:
        bad.append(f"{name}: the text is there {text.count(old)} times")
        return
    path.write_text(text.replace(old, new))
    try:
        check()
        bad.append(f"{name}: nobody noticed")
    except (SystemExit, subprocess.CalledProcessError, ValueError, AssertionError) as why:
        print(f"noticed  {name}: {str(why)[:500]}", flush=True)
    finally:
        path.write_text(text)


check_kept.check_logic()
notices("the folder has the name of the target", "bazel/proofs.bzl", 'declare_directory(ctx.label.name + ".logic")',
        "declare_directory(ctx.label.name)", check_kept.check_logic)
notices("only the logics that ship leave a receipt", "bazel/checked.bzl", "(not extension or extension in _PROOFS)",
        '((not extension and ctx.label.package == "bazel") or extension in _PROOFS)', check_kept.check_logic)
notices("a checked logic leaves no receipt", "bazel/checked.bzl", "(not extension or extension in _PROOFS)", "(extension in _PROOFS)",
        check_kept.check_logic)
began = time.monotonic()
check_kept.check_unended()
print(f"check_unended took {time.monotonic() - began:.0f} s", flush=True)
notices("a take has no hashes of its files", "bazel/checked.sh", '[ "$1" = began ] || digest=', '[ "$1" != made ] || digest=',
        check_kept.check_unended)


def shell():
    subprocess.run(["bash", "tests/config/checked.sh"], cwd=RATTLE, check=True)


shell()
print("the test of checked.sh passed", flush=True)
notices("a take has no hashes of its files, in the shell test", "bazel/checked.sh", '[ "$1" = began ] || digest=', '[ "$1" != made ] || digest=', shell)

print(next(line for line in Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("model name")),
      "sha_ni", " sha_ni " in Path("/proc/cpuinfo").read_text(), flush=True)
big = Path(os.environ["RUNNER_TEMP"], "big")
with big.open("wb") as file:
    for _ in range(4096):
        file.write(os.urandom(1 << 20))
for _ in range(3):
    began = time.monotonic()
    subprocess.run(["sha256sum", big], check=True, stdout=subprocess.DEVNULL)
    print(f"sha256sum of 4 GiB took {time.monotonic() - began:.1f} s", flush=True)
big.unlink()
sys.exit("\n".join(bad) or 0)
