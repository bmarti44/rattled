# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Run actual contracts steps on both sides of the stack and memory boundaries."""

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

from compare import actions, need

STACK = re.compile(r"1024 MiB of stack|stack ran out on a first reading")
MEMORY = re.compile(r"holds [0-9.]+ GiB of memory and swap, over nine tenths")
BAD = re.compile(r"panicked|fault of the compiler|bug in antt|aborted|stack overflow", re.I)


def classify(status, diagnostic, made):
    need(not BAD.search(diagnostic), diagnostic[-500:])
    if status == 0:
        need(made and not STACK.search(diagnostic) and not MEMORY.search(diagnostic), "false success")
        return "pass"
    need(status == 1 and not made, f"unclean exit {status}, output {made}")
    found = [kind for kind, pattern in (("stack", STACK), ("memory", MEMORY)) if pattern.search(diagnostic)]
    need(len(found) == 1, "no unique resource refusal: " + diagnostic[-500:])
    return found[0]


def fixture(work, arm):
    # Mirror effort.sh's contracts invocation, taking the checked logic of this exact compiler.
    src = work / arm / "base/execroot/_main"
    args, _ = actions(json.loads((work / arm / "actions.json").read_bytes()))["interfaces"]
    here = work / arm / "boundary"
    here.mkdir(exist_ok=True)
    if not (here / "rattle").exists():
        shutil.copy(work / arm / "rattle", here / "rattle")
        shutil.copy("rattle/tests/outside/src/main.rt", here / "app.rt")
    command = ["./rattle", "contracts", "--crate-name", "app", "--threads", "1"]
    for i, flag in enumerate(args):
        if flag not in ("--logic", "--logic-hashes", "--checked-logic"):
            continue
        value = args[i + 1]
        source = Path(value.split("=", 1)[-1])
        need(not source.is_absolute() and ".." not in source.parts, source)
        dest = here / source
        if not dest.exists():
            dest.parent.mkdir(exist_ok=True, parents=True)
            if (src / source).is_dir():
                shutil.copytree(src / source, dest, dirs_exist_ok=True)
            else:
                shutil.copy(src / source, dest)
        command += [flag, value]
    need(all(x in command for x in ("--logic", "--logic-hashes", "--checked-logic")), command)
    return here, command


def run(work, out, arm, depth, limit=0, image=None):
    here, command = fixture(work, arm)
    tag = f"{arm}-{depth}-{limit}"
    dest = here / tag
    dest.mkdir()
    # The same nested applications as in the gate's 200,000-deep elaborator case.
    text = "from Prim.Native.Nat use \u2115, zero\nidn : \u2115 → \u2115\nidn n = n\n\npub t : \u2115\nt = "
    (dest / "Lib.antt").write_text(text + "idn (" * depth + "zero" + ")" * depth + "\n", encoding="utf-8")
    command += ["--antt", f"Lib.antt={tag}/Lib.antt", "--output", f"{tag}/contracts", "app.rt"]
    if limit:
        # An empty container with only the fixture mounted. Same physical runner, no swap or network.
        command = [
            "docker",
            "run",
            "--rm",
            "--network=none",
            "--cap-drop=ALL",
            "--read-only",
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "-v",
            f"{here}:/case",
            "-w",
            "/case",
            f"--memory={limit}m",
            f"--memory-swap={limit}m",
            image,
            *command,
        ]
    log = out / f"{tag}.log"
    with log.open("wb") as f:
        result = subprocess.run(
            ["/usr/bin/time", "-f", "%M", "-o", dest / "rss", *command], cwd=here, stdout=f, stderr=subprocess.STDOUT, timeout=100
        )
    rss = int((dest / "rss").read_text().splitlines()[-1])
    diagnostic = log.read_text(errors="replace")
    print(tag, "exit", result.returncode, "KiB outside Docker", rss, diagnostic[-450:], flush=True)
    kind = classify(result.returncode, diagnostic, (dest / "contracts").exists())
    with (out / "boundary.tsv").open("a") as f:
        print(arm, depth, limit, rss, result.returncode, kind, sep="\t", file=f)
    return kind, rss


def stack(work, out):
    left, right = 16384, 262144
    for depth, expected in ((left, "pass"), (right, "stack")):
        for arm in "AD":
            need(run(work, out, arm, depth)[0] == expected, (arm, depth))
    # Frame sizes can differ. Report both brackets and every disagreement, without assuming monotonicity.
    for arm in "AD":
        lo, hi = left, right
        for _ in range(6):
            depth = (lo + hi) // 2
            answer, _ = run(work, out, arm, depth)
            need(answer in ("pass", "stack"), answer)
            if answer == "pass":
                lo = depth
            else:
                hi = depth
        print(arm, "observed pass / stack", lo, hi, flush=True)


def memory(work, out):
    # Use a term admitted by both. Set the container sizes from the observed process high water marks.
    peaks = []
    for arm in "AD":
        kind, rss = run(work, out, arm, 98304)
        need(kind == "pass" and rss > 262144, (arm, kind, rss))
        peaks.append(rss)
    tar = io.BytesIO()
    with tarfile.open(fileobj=tar, mode="w"):
        pass
    image = subprocess.check_output(["docker", "import", "-"], input=tar.getvalue()).decode().strip()
    try:
        for limit, expected in ((max(peaks) * 5 // 4096, "pass"), (min(peaks) // 1024, "memory")):
            for arm in "AD":
                need(run(work, out, arm, 98304, limit, image)[0] == expected, (arm, limit, expected))
    finally:
        subprocess.run(["docker", "image", "rm", image], check=True)


if __name__ == "__main__":
    mode, where, report = sys.argv[1:]
    {"stack": stack, "memory": memory}[mode](Path(where), Path(report))
