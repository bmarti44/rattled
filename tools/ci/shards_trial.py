#!/usr/bin/env python3
"""Linux trial only. The four shares as a full run has them, then planted faults that each have to be red for their own reason.

Everything is on one machine with the commit's own compiler. Each fault is an edit of variants.sh, which Bazel reads anew.
"""

import contextlib
import hashlib
import io
import json
import re
import shutil
import subprocess
import time
from collections import Counter
from pathlib import Path

import costs
import tests
import variant_shards

SCRIPT = Path("rattle/tests/programs/variants.sh")
GOOD = SCRIPT.read_text()
OUT, PARTS = Path("trial-data"), 17
COMMAND = ["tools/ci/tests.py", "1", "1", "--define=checked=off", "--norun_validations", "--nocache_test_results"]
CASES = "e2861b9ea84d755f00e72469ba03a2fa90271a562d317575e6f67bb871506795"  # sorted, as in runs 53146121848 and 53168256053


def own(name):
    """A run's events, each with a log of its own. Bazel writes the next run's logs in the same place."""
    lines = []
    for event in tests.all_events(Path("events.json")):
        which = event.get("id", {}).get("testResult", {})
        for output in event.get("testResult", {}).get("testActionOutput", []):
            if output["name"] == "test.log":
                log = OUT / name / "-".join(str(which.get(it, 1)) for it in ("run", "shard", "attempt"))
                log.write_text("".join(f"{line}\n" for line in tests.lines_of(output)))
                output["uri"] = log.resolve().as_uri()
        lines.append(json.dumps(event) + "\n")
    (OUT / name / "events.json").write_text("".join(lines))


def run(name, programs, *edits, options=()):
    """Runs these programs with the script edited so. Returns the exit status, the result, and the log of each shard."""
    text = GOOD
    for old, new in edits:
        assert text.count(old) == 1, (name, old, text.count(old))
        text = text.replace(old, new)
    SCRIPT.write_text(text)
    print(f"== {name}: {programs}", flush=True)
    began = time.monotonic()
    ended = subprocess.run([*COMMAND, *options, f"--test_env=VARIANTS={programs}", tests.VARIANTS], check=False).returncode
    SCRIPT.write_text(GOOD)
    folder = OUT / name
    folder.mkdir(parents=True)
    own(name)
    shutil.copy("results-1-of-1.json", folder)
    logs = sorted(tests.variant_logs(folder / "events.json"), key=lambda it: it[0])
    lines = [line for _, its in logs for line in its]
    (folder / "test.log").write_text("".join(f"{line}\n" for line in lines))
    result = json.loads(Path("results-1-of-1.json").read_text())[tests.VARIANTS]
    print(f"{name}: status {ended}, {result['status']}, {time.monotonic() - began:.0f} s by the clock", flush=True)
    return ended, result, lines


def bazels_word():
    """Its summary of all runs and shards."""
    words = [event["testSummary"] for event in tests.all_events(Path("events.json")) if "testSummary" in event]
    assert len(words) == 1, words
    return words[0]


def replayed(name, programs, change):
    """What tests.py says of that run if its events were changed so."""
    events = [json.loads(line) for line in (OUT / name / "events.json").read_text().splitlines()]
    planted = OUT / "planted.json"
    planted.write_text("".join(json.dumps(event) + "\n" for event in change(events)))
    found = tests.own_results(planted, {tests.VARIANTS: "PASSED"}, 0, [f"--test_env=VARIANTS={programs}"])[tests.VARIANTS]
    return found["status"], found.get("log", [""])[0]


def of_result(event, name):
    return event["id"]["testResult"].get(name, 1) if "testResult" in event else None


def full_run(shares, which="whole"):
    """What the last job of a full run and ./dev test say of four parts with these results, and the last job's words."""
    folder = OUT / which / "found"
    folder.mkdir(parents=True)
    parts = [[f"//other:part_{part}", *[tests.VARIANTS] * (part in tests.VARIANTS_PARTS)] for part in range(1, PARTS + 1)]
    listed = folder.parent / "listed.json"
    listed.write_text(json.dumps({"targets": sorted({label for part in parts for label in part}), "parts": parts}))
    for part, labels in enumerate(parts, 1):
        found = {labels[0]: {"status": "PASSED"}}
        if tests.VARIANTS in labels:
            found[tests.VARIANTS] = shares[tests.VARIANTS_PARTS.index(part)]
        (folder / f"results-{part}-of-{len(parts)}.json").write_text(json.dumps(found, indent=1))
    with contextlib.redirect_stdout(io.StringIO()) as said:
        status = tests.counted(folder, listed)
    print(said.getvalue(), flush=True)
    return status == 0, bool(tests.gathered(folder)[1]), said.getvalue()


def good_shares():
    shares, every = [], []
    for number, part in enumerate(tests.VARIANTS_PARTS, 1):
        ended, result, lines = run(f"share-{number}", f"{number}/4")
        assert (ended, result["status"]) == (0, "PASSED"), result
        assert sorted((it["run"], it["shard"], it["attempt"]) for it in result["shards"]) == [(1, n, 1) for n in range(1, 5)]
        shares.append(result | {"variants": f"{number}/4"})
        every += lines
        (OUT / "costs").mkdir(exist_ok=True)
        (OUT / f"costs/variants-{part}.log").write_text("".join(f"{line}\n" for line in lines))

    says = [it["says"] for share in shares for it in share["shards"]]
    assert Counter((it["share"], it["shard"]) for it in says) == {(f"{a}/4", b): 1 for a in range(1, 5) for b in range(1, 5)}
    finished = Counter(program for it in says for program in it["programs"])
    timed = Counter(line.split("\t")[2] for line in every if line.startswith("variants-time-v1\tprogram\t"))
    assert len(finished) == len(timed) == 75 and {*finished.values(), *timed.values()} == {1}
    assert sorted(finished) == sorted(variant_shards.programs())

    cases = sorted(line for line in every if " fails:  " in line or " proves: " in line)
    (OUT / "cases.txt").write_text("".join(f"{case}\n" for case in cases))
    refused = sum(" fails:  " in case for case in cases)
    steps = sum(line.startswith("variants-time-v1\tstep\t") for line in every)
    digest = hashlib.sha256("".join(f"{case}\n" for case in cases).encode()).hexdigest()
    counts = {"programs": len(finished), "shards": len(says), "cases": len(cases), "refused": refused, "steps": steps}
    print(counts, digest, flush=True)
    assert (len(cases), refused, steps, digest) == (845, 726, 1990, CASES)

    assert full_run(shares)[:2] == (True, True)
    problems = []
    assert len(costs.programs([OUT / "costs"], problems)) == 75 and problems == [], problems
    return shares


def red(name, programs, reason, *edits):
    """Bazel has to call it failed, with this reason in the log. All the script's other words are kept in trial-data."""
    ended, result, lines = run(name, programs, *edits)
    assert ended and result["status"] == bazels_word()["overallStatus"] == "FAILED", (ended, result["status"])
    assert reason in lines, (reason, lines[-40:])
    assert f"FAILED: {programs}" in lines
    print(f"{name}: red, and says: {reason}", flush=True)


def repeats():
    """The second build of arena makes nothing, or lacks its last file, though each of its commands says that it passed."""
    move = '    mv "${fixed_files[@]}" "$work/first"\n'
    nothing = (move, f"{move}    RATTLE=true\n")
    red("repeat-makes-nothing", "boxes", "the second build of arena didn't make arena.interface", nothing)
    skips = '    local real=$RATTLE; RATTLE=without_typing\n    without_typing() { [[ $1 == typing ]] || "$real" "$@"; }\n'
    no_typing = (move, move + skips)
    red("repeat-makes-no-typing", "boxes", "the second build of arena didn't make arena.typing", no_typing)
    # As the reviewed commit had it, with a copy of the first files, the same fault isn't seen.
    copied = (move, '    cp "${fixed_files[@]}" "$work/first"\n    RATTLE=true\n')
    back = ("    fixed=$1\n", "    fixed=$1 RATTLE=$rattle\n")
    keep = ("fixed_files=()\ntheorem_options=()\n", "fixed_files=()\ntheorem_options=() rattle=$RATTLE\n")
    ended, result, _ = run("repeat-copied", "boxes", copied, back, keep)
    assert (ended, result["status"]) == (0, "PASSED"), result
    print("repeat-copied: green without the mend, as the review says", flush=True)


def changes():
    """Something of arena changes after the first of its clients, and before the second."""
    after = "    edited=()\n}\n"
    for name, what, change in (
        ("changed-file", "its arena.typing has changed", 'printf x >> "$out/arena.typing"'),
        ("changed-source", "its source has changed", 'echo >> "$here/arena/src/lib.rt"'),
        ("changed-link", "a link to core has changed", 'rm "$out/core.contracts"; cp -L "$built/core.contracts" "$out"'),
    ):
        edit = (after, f"    edited=()\n    {change}\n}}\n")
        red(name, "boxes", f"since arena was built, {what}", edit)
        cases = [line for line in (OUT / name / "test.log").read_text().splitlines() if line.startswith("boxes ") and ": " in line]
        assert len(cases) == 1, cases  # the first client was good


def lost_shards(shares):
    """Bazel's third shard does the work of the second again, and nobody does its own."""
    first = "shards=${TEST_TOTAL_SHARDS-} shard=${TEST_SHARD_INDEX-}\n"
    ended, result, _ = run("shard-twice", "11/18", (first, f"[[ ${{TEST_SHARD_INDEX-}} != 2 ]] || TEST_SHARD_INDEX=1\n{first}"))
    assert ended and bazels_word()["overallStatus"] == "PASSED" and result["status"] == "INCOMPLETE", (ended, bazels_word(), result)
    assert result["log"][0] == "shard 3 of run 1 says that it is 2 of 4", result["log"]
    print("shard-twice: Bazel passed it, and tests.py says", result["log"], flush=True)

    # The same of a real share, by Bazel's own numbers: 1, 2, 2 and 4.
    def twice(events):
        [second] = [event for event in events if of_result(event, "shard") == 2]
        return [second if of_result(event, "shard") == 3 else event for event in events]

    wrong = ["shard 2 of run 1 is there 2 times", "shard 3 of 4 didn't run in run 1"]
    assert replayed("share-2", "2/4", list) == ("PASSED", "")
    assert replayed("share-2", "2/4", twice) == ("INCOMPLETE", wrong[0])

    # And of the results alone, as the last job and ./dev test read them.
    its = {it["shard"]: it for it in shares[1]["shards"]}
    bad = [shares[0], shares[1] | {"shards": [its[1], its[2], its[2], its[4]]}, *shares[2:]]
    counted, whole, said = full_run(bad, "lost")
    assert (counted, whole) == (False, False) and all(f"share 2/4: {it}" in said for it in wrong), said
    lost = its[3]["says"]["programs"]
    assert lost and all(f"{program} ran in no share" in said for program in lost), said
    print("1, 2, 2, 4: red for the part, for the last job and for ./dev test", flush=True)


def lost_runs():
    """Two runs of one short program, and then the same events without some of them."""
    ended, result, _ = run("two-runs", "echo", options=["--runs_per_test=2"])
    word = bazels_word()
    print("Bazel's summary:", {name: value for name, value in word.items() if name.endswith("Count")}, flush=True)
    assert (ended, result["status"], word["runCount"], word["shardCount"]) == (0, "PASSED", 2, 4), (ended, result, word)
    assert len(result["shards"]) == 8

    def silent(events):
        """Another attempt of a shard, of which there is no log."""
        [one] = [event for event in events if (of_result(event, "run"), of_result(event, "shard")) == (1, 1)]
        again = json.loads(json.dumps(one))
        again["id"]["testResult"]["attempt"] = 2
        again["testResult"]["testActionOutput"] = []
        return [*events, again]

    def without(run):
        return lambda events: [event for event in events if of_result(event, "run") != run]

    for programs, change, said in (
        ("echo", list, ("PASSED", "")),
        ("echo", without(2), ("INCOMPLETE", "shard 1 of 4 didn't run in run 2")),
        ("echo", without(1), ("INCOMPLETE", "shard 1 of 4 didn't run in run 1")),
        ("echo", silent, ("INCOMPLETE", "shard 1 of run 1 doesn't say what it finished")),
        ("cat", list, ("INCOMPLETE", "these are the shards of echo in 4, and not of cat in 4")),
    ):
        found = replayed("two-runs", programs, change)
        assert found == said, (found, said)
    for log in (OUT / "two-runs").glob("*-1-1"):  # the shard that has the program finishes nothing
        log.write_text(log.read_text().replace("programs=echo", "programs="))
    assert replayed("two-runs", "echo", list) == ("INCOMPLETE", "echo didn't run in run 1")
    print("a lost run, a lost log and a lost program: red", flush=True)


def price():
    """What the look before each of the 53 reuses costs, and how large the files are."""
    look = "then still_fixed; else"
    timed = "then TIMEFORMAT='look elapsed=%3R user=%3U system=%3S'; { time still_fixed; } 2>> \"$work/times\"; else"
    sizes = ("    fixed=$1\n", "    fixed=$1\n    stat -c 'size %s %n' \"$work/first\"/* >> \"$work/times\"\n")
    ended, result, lines = run("price", "assuming boxes", (look, timed), sizes)
    assert (ended, result["status"]) == (0, "PASSED"), result
    numbers = [re.findall(r"(\w+)=([0-9.]+)", line) for line in lines if line.startswith("look ")]
    looks = [{name: float(number) for name, number in its} for its in numbers]
    assert len(looks) == 53, len(looks)
    for name in ("elapsed", "user", "system"):
        its = sorted(look[name] for look in looks)
        print(f"{name} seconds of a look: all {sum(its):.3f}, median {its[26]:.3f}, most {its[-1]:.3f}", flush=True)
    print("\n".join(line for line in lines if line.startswith("size ")), flush=True)


if __name__ == "__main__":
    OUT.mkdir()
    subprocess.run(
        ["bazelisk", "build", *COMMAND[3:5], "//tests/made:standard", "//bazel:checked_linux_logic"], cwd="rattle", check=True
    )
    # The faults come first: they are short, and a wrong one shows in minutes.
    repeats()
    changes()
    lost_runs()
    price()
    lost_shards(good_shares())
    print("PASS the trial", flush=True)
