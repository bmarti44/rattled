# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""runaway.py NAME THREADS [PREFIX...]: makes the planted proofs of `endless` long, and runs its theorem as Bazel does.

Meanwhile it starts a small program every half second and notes how long each took.
"""

import json
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

RATTLE = Path(__file__).resolve().parent.parent / "rattle"
FILE = RATTLE / "tests/programs/endless/proofs/Runaway.antt"
SHORT, LONG = "long = pow2 (more (more none))\n", "long = pow2 " + "(more " * 40 + "none" + ")" * 40 + "\n"
MAC = sys.platform == "darwin"


def say(*words):
    print("[runaway]", *words, flush=True)


def answers(ended, took):
    while not ended.wait(0.5):
        begin = time.monotonic()
        subprocess.run(["/bin/ls", "/"], stdout=subprocess.DEVNULL, check=False)
        took.append(time.monotonic() - begin)


def watched(name, words, **more):
    """Runs a command, and says how it ended and how the machine answered."""
    ended, took = threading.Event(), []
    other = threading.Thread(target=answers, args=(ended, took))
    other.start()
    begin = time.monotonic()
    timed = ["/usr/bin/time", "-l" if MAC else "-v", *words]
    done = subprocess.run(timed, capture_output=True, text=True, errors="replace", check=False, **more)
    seconds = time.monotonic() - begin
    ended.set()
    other.join()
    peak = re.findall(r"(\d+)  peak memory footprint", done.stderr) if MAC else re.findall(r"Maximum resident.*: (\d+)", done.stderr)
    peak = [round(int(it) / 2 ** (20 if MAC else 10)) for it in peak]
    say(name, "status", done.returncode, "after", round(seconds, 1), "s, peak", peak, "MiB, `ls` took at most",
        round(max(took, default=0), 2), "s in", len(took), "calls")
    if max(took, default=0) > 30:
        WRONG.append(name + ": another command waited")
    for line in [it for it in done.stderr.splitlines() if not it.startswith(("\t", "  "))][:12] + done.stdout.splitlines()[:5]:
        print("    " + line[:400], flush=True)
    return done


WRONG = []
WATCH = "of memory and swap, over nine tenths of what it can have"
LIMITS = (WATCH, "stopped at the step limit", "outgrew the memory limit")


def expect(name, done, status, *said):
    """Notes a wrong ending: another status, as after a kill by the system, or none of these texts among the errors."""
    if done.returncode != status or (said and not any(it in done.stderr for it in said)):
        WRONG.append(name)
        say("WRONG ENDING:", name, "status", done.returncode, "instead of", status, *([" and none of", said] if said else []))


def finish():
    say("wrong endings:", WRONG or "none")
    sys.exit(1 if WRONG else 0)


def bazel(*words):
    return subprocess.run(["bazelisk", *words], cwd=RATTLE, capture_output=True, text=True, check=False)


def command():
    built = bazel("build", "--noshow_progress", "//tests/programs/endless:all")
    # A verdict for macOS refuses a program that starts a thread, and its theorem is there by then.
    refused = [it for it in built.stderr.splitlines() if it.startswith("error:")]
    if built.returncode and not (MAC and refused and all("starts a thread" in it for it in refused)):
        sys.exit(built.stderr[-4000:])
    root = bazel("info", "execution_root").stdout.strip()
    asked = bazel("aquery", "--output=jsonproto", "--include_param_files", 'mnemonic("RattleTheorem$", //tests/programs/endless:all)')
    action = json.loads(asked.stdout)["actions"][0]
    for it in action.get("paramFiles", []):
        file = Path(root, it["execPath"])
        file.parent.mkdir(parents=True, exist_ok=True)
        if not file.exists():
            file.write_text("\n".join(it.get("arguments", [])) + "\n")
    return root, action["arguments"]


def theorem(name, threads, prefix=()):
    root, words = command()
    text = FILE.read_text()
    assert SHORT in text
    with tempfile.TemporaryDirectory() as folder:
        place, old = words.index("--output") + 1, None
        old = str(Path(words[place]).parent) + "/"
        words = [folder + "/" + Path(it).name if n and words[n - 1].startswith("--") and it.startswith(old) and words[n - 1] in ("--output", "--layouts", "--passed-on", "--records") else it for n, it in enumerate(words)]
        words[words.index("--threads") + 1] = threads
        try:
            expect(name + " as it is", watched(name + " as it is", [*prefix, *words], cwd=root), 0)
            FILE.write_text(text.replace(SHORT, LONG))
            done = watched(name + " without end", [*prefix, *words], cwd=root)
            # Few threads may each meet the limit of one task before the watch has to end them all.
            expect(name + " without end", done, 1, *(LIMITS if int(threads) < 12 else (WATCH,)))
        finally:
            FILE.write_text(text)


if __name__ == "__main__":
    theorem(sys.argv[1], sys.argv[2], sys.argv[3:])
    finish()
