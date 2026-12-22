#!/usr/bin/env python3
"""Runs upstream's Bazel tests, or one part of them, and records a result for each.

    tests.py PART PARTS [TARGET...]    writes results-PART-of-PARTS.json

Bazel's query finds all tests of the targets, by default //..., so none can be forgotten, not even
those marked `manual`, which `//...` skips. One that has no result, such as because its program
didn't build, has failed.
"""

import json
import os
import subprocess
import sys
from collections import Counter
from itertools import groupby
from pathlib import Path
from urllib.parse import unquote, urlparse

RATTLE = Path(__file__).resolve().parents[2] / "rattle"
# About how long a test takes with what it needs built, by Bazel's time limit for it.
WEIGHT = {"short": 1, "moderate": 3, "long": 10, "eternal": 60}


def all_tests(targets):
    """Each test's label with its weight."""
    query = f"tests(set({' '.join(targets or ['//...'])}))"
    command = ["bazelisk", "query", "--noshow_progress", "--output=streamed_jsonproto", query]
    lines = subprocess.run(command, cwd=RATTLE, check=True, stdout=subprocess.PIPE, text=True).stdout.splitlines()
    rules = [json.loads(line)["rule"] for line in lines]
    return {rule["name"]: WEIGHT[value(rule, "timeout")] for rule in sorted(rules, key=lambda rule: rule["name"])}


def value(rule, name):
    return next(attribute.get("stringValue") for attribute in rule["attribute"] if attribute["name"] == name)


def part_of(tests, part, parts):
    """The labels of one part. The parts are about as heavy as each other, and none cuts a folder in two."""
    total, before, chosen = sum(tests.values()), 0, []
    for _, folder in groupby(tests, key=lambda label: label.split(":")[0]):
        labels = list(folder)
        if before * parts // total == part - 1:
            chosen += labels
        before += sum(tests[label] for label in labels)
    return chosen


def results(events, labels, ended):
    """Bazel's status for each of these tests, from its file of events, and each build that failed. `ended` is its exit code."""
    found = {label: {"status": "NO RESULT"} for label in labels}
    if ended:
        found["bazelisk test"] = {"status": f"EXIT CODE {ended}"}
    for event in all_events(events):
        if summary := event.get("testSummary"):
            seconds = round(int(summary.get("totalRunDurationMillis", 0)) / 1000, 1)
            found[event["id"]["testSummary"]["label"]].update(status=summary["overallStatus"], seconds=seconds)
        elif (result := event.get("testResult")) and result["status"] != "PASSED":
            for output in result.get("testActionOutput", []):
                if output["name"] == "test.log":
                    found[event["id"]["testResult"]["label"]]["log"] = lines_of(output)[-40:]
        elif (action := event.get("action")) and not action.get("success"):
            label = event["id"]["actionCompleted"].get("label", "")
            found[f"the build of {label}"] = {"status": "FAILED", "log": lines_of(action.get("stderr"))[:40]}
    return found


def all_events(file):
    with file.open("rb") as lines:
        for line in lines:
            try:
                yield json.loads(line)
            except ValueError:  # Bazel was killed while it wrote this line
                return


def lines_of(output):
    file = Path(unquote(urlparse((output or {}).get("uri", "")).path))
    return file.read_text(encoding="utf-8", errors="replace").splitlines() if file.is_file() else []


def report(found):
    failed = {label: result["status"] for label, result in found.items() if result["status"] != "PASSED"}
    tests = Counter(result["status"] for label, result in found.items() if label.startswith("//"))
    counts = ", ".join(f"{number} {status}" for status, number in tests.most_common())
    lines = [f"{'FAIL' if failed or not tests else 'PASS'} {sum(tests.values())} tests: {counts}"]
    return lines + [f"- {status}: `{label}`" for label, status in sorted(failed.items())]


def main(part, parts, *targets):
    labels = part_of(all_tests(targets), int(part), int(parts))
    names, events = Path("targets").resolve(), Path("events.json").resolve()
    names.write_text("\n".join(labels), encoding="utf-8")
    events.touch()  # Bazel may be killed before it writes any
    command = ["bazelisk", "test", "--noshow_progress", f"--target_pattern_file={names}", f"--build_event_json_file={events}"]
    # GitHub ends the job after 350 minutes. This leaves time to record what has no result by then.
    ended = subprocess.run(["timeout", "--kill-after=2m", "320m", *command], cwd=RATTLE).returncode
    found = results(events, labels, ended)
    Path(f"results-{part}-of-{parts}.json").write_text(json.dumps(found, indent=1), encoding="utf-8")
    lines = report(found)
    print("\n".join(lines[:60]))
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as file:
            file.write("\n".join(lines) + "\n")
    return lines[0].startswith("FAIL")


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]) if len(sys.argv) > 2 else __doc__)
