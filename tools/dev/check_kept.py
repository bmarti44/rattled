#!/usr/bin/env python3
"""Ask Bazel which actions can take or record proofs, without building a compiler or running a proof."""

import json
import subprocess
import sys
from pathlib import Path

import pinned

RATTLE = Path(__file__).resolve().parents[2] / "rattle"
LARGE = "//compiler/resolve:resolve"
CORE = "//library/core:core"
LOGIC = ("//bazel:checked_logic", "//bazel:checked_linux_logic")
TARGETS = f"{LARGE} {LARGE}.tests {LARGE}_verdict //compiler/base/memo {CORE} {CORE}.tests //tests/library/whole {' '.join(LOGIC)}"


def check(mode):
    command = [pinned.path("bazelisk"), "aquery", "--noshow_progress", "--output=jsonproto", "--include_commandline=false"]
    command += [f"--define=checked={mode}", f'inputs("bazel/checked[.]sh$", set({TARGETS}))']
    graph = json.loads(subprocess.check_output(command, cwd=RATTLE))
    labels = {target["id"]: target["label"] for target in graph.get("targets", [])}
    steps = [(labels[action["targetId"]], action["mnemonic"]) for action in graph.get("actions", [])]
    expected = []
    if mode == "take":
        expected = [(label, "RattleTake") for label in (CORE, CORE, CORE, CORE + ".tests", *LOGIC)]
    elif mode in ("record", "keep", "share", "compiler+share"):
        expected = [(CORE, "Rattle" + kind) for kind in ("Contracts", "Theorem", "Typing")]
        expected.append((CORE + ".tests", "RattleTheorem"))
        expected.extend((label, "RattleLogic") for label in LOGIC)
    if mode == "keep":
        expected.append((LARGE, "RattleTheorem"))
    if mode in ("compiler", "compiler+share"):
        # The test and verdict targets may keep a theorem. The verdict itself still has to run.
        for label in (LARGE, LARGE + ".tests", LARGE + "_verdict", "//compiler/base/memo:memo"):
            expected.append((label, "RattleTheorem"))
    if mode == "targets":
        # Even a rule whose name ends in _verdict may have contracts and a theorem. Its verdict must run.
        libraries = [CORE, LARGE, "//compiler/base/memo:memo"]
        programs = [LARGE + "_verdict", "//tests/library/whole:whole"]
        for label in libraries + programs:
            expected.extend((label, "Rattle" + kind) for kind in ("Contracts", "Theorem"))
        expected.extend((label, "RattleTyping") for label in libraries)
        expected.extend((label + ".tests", "RattleTheorem") for label in (CORE, LARGE))
    if sorted(steps) != sorted(expected):
        sys.exit(f"error: checked={mode} expected {expected} to use checked.sh, got {steps}")
    print(f"checked={mode} uses checked.sh for {steps}")


if __name__ == "__main__":
    missing = subprocess.run(
        ["/bin/bash", "bazel/checked.sh", "--compress"], cwd=RATTLE, env={"PATH": ""}, text=True, capture_output=True
    )
    if not missing.returncode or "--compress requires zstd" not in missing.stderr:
        sys.exit("error: a compressed proof step must report a missing zstd")
    for choice in ("off", "keep", "record", "take", "share", "targets", "compiler", "compiler+share"):
        check(choice)
