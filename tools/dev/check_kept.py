#!/usr/bin/env python3
"""Ask Bazel which actions can take or record proofs, without building a compiler or running a proof."""

import json
import subprocess
import sys
from pathlib import Path

RATTLE = Path(__file__).resolve().parents[2] / "rattle"
LARGE = "//compiler/resolve:resolve"
TARGETS = f"{LARGE} {LARGE}.tests //compiler/base/memo //library/core"


def check(mode):
    command = ["bazelisk", "aquery", "--noshow_progress", "--output=jsonproto", "--include_commandline=false"]
    command += [f"--define=checked={mode}", f'inputs("bazel/checked[.]sh$", set({TARGETS}))']
    graph = json.loads(subprocess.check_output(command, cwd=RATTLE))
    labels = {target["id"]: target["label"] for target in graph.get("targets", [])}
    steps = [(labels[action["targetId"]], action["mnemonic"]) for action in graph.get("actions", [])]
    library = [kind for label, kind in steps if label == "//library/core:core"]
    compiler = [step for step in steps if step[0].startswith("//compiler/")]
    expected = [(LARGE, "RattleTheorem")] if mode == "keep" else []
    if compiler != expected or bool(library) != (mode != "off"):
        sys.exit(f"error: checked={mode} expected {expected} for compiler crates. All steps using checked.sh: {steps}")
    print(f"checked={mode} uses checked.sh for {steps}")


if __name__ == "__main__":
    for choice in ("off", "keep", "record", "take"):
        check(choice)
