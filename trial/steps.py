# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Read complete fresh reports only, and require both successful independent rechecks."""
import gzip
import json
import re
import sys
from pathlib import Path

LABELS = ("//library/core:core", "//library/std:std", "//compiler/resolve:resolve")


def need(ok, *message):
    if not ok:
        raise ValueError(message)


def commands(log):
    # Bazel's concatenated multi-line JSON objects. Never keep the whole execution log in memory.
    lines = []
    with log.open() as stream:
        for line in stream:
            if not line.startswith("}"):
                lines.append(line)
                continue
            action = json.loads("".join([*lines, "}"]))
            lines = [line[1:]]
            if not action.get("exitCode", 0) and not action.get("status"):
                need(not action.get("cacheHit"), "cached action", action.get("targetLabel"))
                yield action
    need(not "".join(lines).strip(), "truncated execution log")


def theorem(log, label):
    # A contracts step can print a report for the same crate. Only take the theorem action.
    title = f"Checking the theorem of {label}:\n"
    blocks = [part for part in re.split(r"(?m)^INFO: From ", log) if part.startswith(title)]
    need(len(blocks) == 1, "missing or duplicated theorem block", label, len(blocks))
    return blocks[0]


def families(log, crate):
    # The compiler prints count, reused and times independently of the per-family detail.
    blocks, pid = [], None
    for line in log.splitlines():
        words = line.split()
        if words[:1] != ["proof-family-v1"]:
            continue
        if words[2] == "begin":
            need(pid is None, "interrupted report", crate)
            if words[3] != crate:
                continue
            pid = words[1]
            totals = list(map(int, words[4:]))
            need(len(totals) == 4, "bad header", totals)
            blocks.append({})
        elif words[1] == pid:
            if words[2] == "end":
                need(totals == [0] * 4, "incomplete report", crate, totals)
                pid = None
                continue
            row = list(map(int, words[3:]))
            need(len(row) == 16 and words[2] not in blocks[-1], "partial or duplicate", words[2])
            totals = [a-b for a,b in zip(totals, row)]
            blocks[-1][words[2]] = dict(count=row[0], reused=row[1], elab=row[6], kernel=row[7])
    need(pid is None and len(blocks) == 1 and "needs.lemma" in blocks[0], "no unique complete report", crate)
    need(blocks[0]["needs.lemma"]["reused"] == 0 and blocks[0]["needs.lemma"]["elab"] > 0, "no fresh lemmas")
    return blocks[0]


def collect(out):
    summary = {}
    for arm in "AC":
        log = gzip.decompress((out / f"{arm}.families.gz").read_bytes()).decode()
        summary[arm] = {}
        for label in LABELS:
            crate = label.split(":")[-1]
            rows = families(theorem(log, label), crate)
            details = dict(families=rows)
            details.update({k: sum(r[k] for r in rows.values()) for k in ("elab", "kernel", "count", "reused")})
            for kernel in ("new", "proved"):
                details[kernel] = json.loads((out / f"{arm}-{crate}-{kernel}.json").read_text())
            print(arm, crate, "elaboration", details["elab"], "in build", details["kernel"],
                  "Judge", details["new"]["own_steps"], "Proved", details["proved"]["own_steps"],
                  "lemma", rows["needs.lemma"])
            summary[arm][crate] = details
    (out / "steps.json").write_text(json.dumps(summary, indent=1, sort_keys=True))
    for crate in summary["A"]:
        x,y = (summary[a][crate] for a in "AC")
        def sizes(t):
            return {k: (v["count"],v["reused"]) for k,v in t["families"].items()}
        need(sizes(x) == sizes(y), "different declaration counts", crate)
    tests = [(out / f"{a}.tests").read_bytes() for a in "AC"]
    need(tests[0] and tests[0] == tests[1], "refusal suites differ")


if __name__ == "__main__":
    collect(Path(sys.argv[1]))
