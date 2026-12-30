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
    elif mode in ("record", "keep", "share"):
        expected = [(CORE, "Rattle" + kind) for kind in ("Contracts", "Theorem", "Typing")]
        expected.append((CORE + ".tests", "RattleTheorem"))
        expected.extend((label, "RattleLogic") for label in LOGIC)
    if mode == "keep":
        expected.append((LARGE, "RattleTheorem"))
    if sorted(steps) != sorted(expected):
        sys.exit(f"error: checked={mode} expected {expected} to use checked.sh, got {steps}")
    print(f"checked={mode} uses checked.sh for {steps}")


if __name__ == "__main__":
    for choice in ("off", "keep", "record", "take", "share"):
        check(choice)
