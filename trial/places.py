"""By the Rattled project. Does a test job end sooner if Bazel gives out twice as many places as the machine has processors?

    places.py run      on GitHub's machine: part 2 of 17 four times, A B B A, each time from an empty Bazel
    places.py report   compares what there is, also after a failure
    places.py check    tries the verdict on made-up runs

A is Bazel as tests.yml calls it, which gives out one place for each processor. A compiler crate's theorem asks for five
places and kept 1.6 processors busy on average in run 52916903613, and its other steps ask for up to eight. B gives out
HOST_CPUS*2. A step that waits for places holds one of Bazel's jobs, and there are only as many of those as processors, so B
doubles them too, as EVERYTHING in tests.py does for a large machine. Memory has a limit of its own, which stays. Each run
proves the share of part 2, takes what the other parts of run 52916903613 made, and then runs all tests of part 2, as in a
run of all tests.

The rule, written before the start. B is a gain only if
  - every result, every step's key and hash, who made and who took it, and every other file's hash are the same in all runs,
  - prove + test is shorter in B in both pairs, and each time by more than the two A runs differ and the two B runs differ,
  - tasks were all waiting for memory in at most 2% more of the time than in A.
The time to take the steps isn't counted, since it is GitHub's network. One part on one machine says nothing about the others,
so a run of all tests has to follow before this goes into main.
"""

import gzip
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/ci"))
import tests  # noqa: E402

RATTLE, OUT = ROOT / "rattle", ROOT / "times"
PART, PARTS, SOURCE, TAKEN = "2", "17", "52916903613", 152  # what part 2 took there
ORDER = ("A1", "B1", "B2", "A2")
PLACES = {"A": "", "B": "--jobs=HOST_CPUS*2 --local_resources=cpu=HOST_CPUS*2"}
KEEP = ("steps-2.json", "results-2-of-17.json", "prove-2.json", "part-2.json", "proofs-2.json.gz")
KEEP += ("profile-share-2.gz", "profile-2.gz")
MOST = 315 * 60  # seconds for all runs
SWAP = "/mnt/more-swap"


def call(*words, check=True, **more):
    print("+", *words, flush=True)
    return subprocess.run(words, check=check, **more).returncode


def clean():
    call("bazelisk", "clean", "--expunge", cwd=RATTLE)
    for folder in ("build/run-steps", "build/given-steps"):
        shutil.rmtree(RATTLE / folder, ignore_errors=True)
    for name in (*KEEP, f"share-{PART}.json", "events.json", "targets"):
        (ROOT / name).unlink(missing_ok=True)
    # make-room doesn't name its file in /etc/fstab, so `swapon -a` would leave it off.
    again = f"set -e; sync; echo 3 > /proc/sys/vm/drop_caches; swapoff {SWAP}; swapon {SWAP}; swapon --show"
    call("sudo", "bash", "-c", again)
    if SWAP not in Path("/proc/swaps").read_text(encoding="utf-8"):
        raise SystemExit(f"error: {SWAP} is off, so this isn't the machine that a part has")


def warm():
    """Fetch what Bazel downloads, so that the first run isn't the only one that waits for it."""
    import shares

    rules = tests.all_targets([])
    labels = {*tests.group_of(rules.keys(), tests.users(rules.keys()), int(PART), int(PARTS)), *shares.mine(PART, PARTS)}
    names = OUT / "targets"
    names.write_text("\n".join(sorted(labels)), encoding="utf-8")
    call("bazelisk", "build", "--nobuild", "--keep_going", "--noshow_progress", f"--target_pattern_file={names}", cwd=RATTLE)


def one(name):
    clean()
    flag = PLACES[name[0]]
    environment = os.environ | {"TRIAL_PLACES": flag}
    environment.pop("GH_TOKEN", None)
    times = {}
    began = time.monotonic()
    measure, shares = str(ROOT / "tools/ci/measure.py"), str(ROOT / "tools/ci/shares.py")
    call(measure, f"prove-{PART}", "python3", shares, "prove", PART, PARTS, cwd=ROOT, env=environment)
    times["prove"], began = time.monotonic() - began, time.monotonic()
    call("python3", shares, "take", PART, PARTS, cwd=ROOT, env=os.environ | {"GITHUB_RUN_ID": SOURCE})
    times["take"], began = time.monotonic() - began, time.monotonic()
    words = [str(ROOT / "tools/ci/tests.py"), PART, PARTS, "--define=checked=run", *flag.split()]
    status = call(measure, f"part-{PART}", *words, cwd=ROOT, env=environment, check=False)
    times["test"] = time.monotonic() - began
    reported = call("python3", shares, "report", PART, "failure" if status else "success", cwd=ROOT, env=environment, check=False)
    folder = OUT / name
    folder.mkdir()
    for file in KEEP:
        if (ROOT / file).exists():
            shutil.copy(ROOT / file, folder)
    (folder / "times.json").write_text(json.dumps(times | {"tests": status, "report": reported}), encoding="utf-8")
    taken = len(json.loads((folder / "steps-2.json").read_text(encoding="utf-8"))["taken"])
    print(name, times, "status", status, "taken", taken, flush=True)
    if taken < TAKEN:
        raise SystemExit(f"error: {name} took {taken} steps and not {TAKEN}, so this isn't the work of a sharing part")


def run():
    OUT.mkdir(exist_ok=True)
    warm()
    began, longest = time.monotonic(), 0
    for name in ORDER:
        start = time.monotonic()
        if start - began + 1.1 * longest > MOST:
            raise SystemExit(f"error: no time is left for {name}")
        one(name)
        longest = max(longest, time.monotonic() - start)


def load(folder):
    """All that must be the same, and the times."""
    same = {}
    results = json.loads((folder / "results-2-of-17.json").read_text(encoding="utf-8"))
    same |= {("result", label): result["status"] for label, result in results.items()}
    steps = json.loads((folder / "steps-2.json").read_text(encoding="utf-8"))
    for kind in ("made", "taken"):
        same |= {(kind, step, key): digest for step, keys in steps[kind].items() for key, digest in keys.items()}
    same["whole"] = steps["whole"]
    proofs = json.loads(gzip.decompress((folder / "proofs-2.json.gz").read_bytes()))
    same |= {("file", path): tuple(item) for path, item in proofs["outputs"].items()}
    left = set(proofs["left"])  # files that proof_costs.py had no time to hash
    times = json.loads((folder / "times.json").read_text(encoding="utf-8"))
    meters = [json.loads((folder / name).read_text(encoding="utf-8")) for name in ("prove-2.json", "part-2.json")]
    times["memory"] = max(meter["memory_gib"] for meter in meters)
    times["stalled"] = max(meter["waited_percent"].get("memory_full", 0) for meter in meters)
    times["left"] = sorted(left)
    return same, times


def judge(runs):
    """The verdict on {name: (what must be the same, times)}, by the rule above."""
    said = []
    if missing := [name for name in ORDER if name not in runs]:
        return "nothing", [f"no complete {', '.join(missing)}"]
    first = runs["A1"][0]
    for name in ORDER[1:]:
        other = runs[name][0]
        left = {("file", path) for run in ("A1", name) for path in runs[run][1].get("left", ())}
        wrong = [key for key in sorted((first.keys() | other.keys()) - left, key=str) if first.get(key) != other.get(key)]
        said += [f"{name} differs from A1 in {len(wrong)}: {key}: {first.get(key)} | {other.get(key)}" for key in wrong[:20]]
    if said:
        return "refused", said
    if bad := [name for name in ORDER if runs[name][1]["tests"] or runs[name][1]["report"]]:
        return "refused", [f"not all is green in {', '.join(bad)}"]
    whole = {name: runs[name][1]["prove"] + runs[name][1]["test"] for name in ORDER}
    noise = max(abs(whole["A1"] - whole["A2"]), abs(whole["B1"] - whole["B2"]))
    saved = [whole["A1"] - whole["B1"], whole["A2"] - whole["B2"]]
    for step in ("prove", "test", "take"):
        said.append(f"{step}: " + ", ".join(f"{name} {runs[name][1][step] / 60:.1f} min" for name in ORDER))
    said.append("memory and swap: " + ", ".join(f"{name} {runs[name][1]['memory']} GiB" for name in ORDER))
    said.append(f"prove + test: {saved[0] / 60:.1f} and {saved[1] / 60:.1f} min saved, equal runs differ by up to {noise / 60:.1f}")
    stalled = {arm: max(runs[name][1]["stalled"] for name in ORDER if name[0] == arm) for arm in "AB"}
    if stalled["B"] > stalled["A"] + 2:
        return "refused", [*said, f"all tasks waited for memory in {stalled['B']}% of B and {stalled['A']}% of A"]
    if min(saved) > noise:
        return "gain", said
    return "loss" if max(saved) < -noise else "unresolved", said


def report():
    runs = {}
    for name in ORDER:
        try:
            runs[name] = load(OUT / name)
        except (OSError, ValueError, KeyError) as why:
            print(f"{name}: {why!r}")
    verdict, said = judge(runs)
    text = "\n".join([f"Verdict: {verdict}", *said])
    (OUT / "verdict.txt").write_text(text + "\n", encoding="utf-8")
    print(text)
    return verdict in ("nothing", "refused")


def check():
    def made(prove=(30, 25, 25, 30), test=(25, 20, 20, 25), **changed):
        runs = {}
        for name, a, b in zip(ORDER, prove, test, strict=True):
            times = {"prove": a * 60, "test": b * 60, "take": 180, "tests": 0, "report": 0, "memory": 13.0, "stalled": 0}
            runs[name] = ({"whole": True, ("result", "//a"): "PASSED", ("file", "x"): ("h", 1)}, times)
        for name, change in changed.items():
            runs[name][0].update(change.get("same", {}))
            runs[name][1].update(change.get("times", {}))
        return runs

    cases = {
        "a gain": ("gain", made()),
        "one pair only": ("unresolved", made(test=(25, 20, 26, 25), prove=(30, 25, 30, 30))),
        "less than equal runs differ": ("unresolved", made(prove=(30, 28, 28, 34), test=(25, 25, 25, 25))),
        "slower": ("loss", made(prove=(30, 36, 36, 30))),
        "another hash": ("refused", made(B2={"same": {("file", "x"): ("i", 1)}})),
        "a file more": ("refused", made(B1={"same": {("file", "y"): ("h", 1)}})),
        "a file that one run didn't hash": ("gain", made(B1={"same": {("file", "x"): None}, "times": {"left": ["x"]}})),
        "a failed test": ("refused", made(B1={"same": {("result", "//a"): "FAILED"}, "times": {"tests": 1}})),
        "all failed alike": ("refused", made(**{name: {"times": {"tests": 1}} for name in ORDER})),
        "no memory left": ("refused", made(B1={"times": {"stalled": 3}})),
        "a run is missing": ("nothing", {name: run for name, run in made().items() if name != "A2"}),
    }
    for name, (wanted, runs) in cases.items():
        got = judge(runs)
        if got[0] != wanted:
            raise SystemExit(f"error: {name} is {got}, not {wanted}")
    print(len(cases), "made-up cases have the right verdict")


if __name__ == "__main__":
    sys.exit({"run": run, "report": report, "check": check}[sys.argv[1]]())
