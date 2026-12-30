#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Tie diagnostics to a single fresh execution of each named crate."""
from contextlib import redirect_stdout
from pathlib import Path
import re
import sys
import gzip
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/ci"))
import proof_setup
import analyze
import families

MARKERS = re.compile(r"(?:^|\s)(?:(?:rattle|antt)-time|proof-(?:setup|family)|grind-work)-v1\b")


def need(ok, what):
    if not ok:
        raise ValueError(str(what))


def one(items, label):
    items = list(items)
    need(len(items) == 1, (label, len(items)))
    return items[0]


def fresh(events, label):
    name = "Checking the theorem of " + label
    a = one((x for x in events if x.get("cat") == "action processing" and x.get("name") == name
             and x.get("args", {}).get("mnemonic") == "RattleTheorem"), label)
    proc = one((x for x in events if x.get("cat") == "general information"
                and x.get("name") == "subprocess.run" and x.get("ph") == "X"
                and x["pid"] == a["pid"] and x["tid"] == a["tid"]
                and a["ts"] <= x["ts"] < x["ts"] + x["dur"] <= a["ts"] + a["dur"]), label)
    return proc["dur"]


def timed(block, label, maximum, root):
    crate = label.split(":")[1]
    lines = block.splitlines()
    setup = one(proof_setup.actions(lines), (label, "missing setup"))
    c, prove, check, spans = proof_setup.measure(setup)
    need(c == crate and 0 < check <= prove <= maximum and len(spans) == len(proof_setup.STEPS), (label, "intervals"))
    pid, n, wall, decls, reused, elab, kernel = map(int, one(
        re.findall(r"(?m)^antt-time-v1 (\d+) check (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)$", block),
        (label, "check")))
    need(n and decls and reused == 0 and wall == check, (label, "non-fresh check"))
    owners = set(re.findall(r"(?m)^(?:proof-family|grind-work)-v1 (\d+) ", block))
    need(owners == {str(pid)}, (label, "mixed processes", owners))
    owner, totals, groups = one(families.blocks(lines), (label, "family block"))
    need(owner == crate and totals == (decls, reused, elab, kernel), (label, owner, totals))
    need(any(k.startswith("needs.") for k in groups), (label, "no obligations"))
    with (root / (crate + ".txt")).open("w") as out, redirect_stdout(out):
        print(label)
        detail, bad = proof_setup.report(lines)
        need(not bad and detail, (label, "setup"))
        print("\n".join(detail))
        families.report(lines, [crate])
        if "grind-work-v1" in block:
            path = root / (crate + ".grind")
            path.write_text("\n".join(x for x in lines if x.startswith("INFO: From ") or "grind-work-v1" in x) + "\n")
            analyze.report(path, {pid})
        else:
            print("No grind rows.")
    return dict(decls=decls, check_us=check, prove_us=prove, elab_us=elab,
                kernel_us=kernel, setup_us=dict(zip(proof_setup.STEPS, spans)),
                other_us=prove - check - sum(spans), families=groups, grind="grind-work-v1" in block)


def main(root, timing):
    labels = (root / "targets").read_text().splitlines()
    need(len(labels) == len(set(labels)) == 9 and timing in ("on", "off"), "inputs")
    on = timing == "on"
    raw = (root / "job.log").read_text(errors="replace")
    need(bool(MARKERS.search(raw)) == on, "timing switch")
    with gzip.open(root / "profile.gz") as f:
        events = json.load(f)["traceEvents"]
    blocks = re.split(r"(?m)(?=^INFO: From )", raw)
    rows = {}
    for label in labels:
        elapsed = fresh(events, label)
        detail = {}
        if on:
            prefix = "INFO: From Checking the theorem of " + label + ":\n"
            block = one((b for b in blocks if b.startswith(prefix)), label)
            detail = timed(block, label, elapsed, root)
        rows[label] = dict(subprocess_us=elapsed, **detail)
        print(label, f"{elapsed / 1e6:.2f}s subprocess", detail.get("decls", "quiet"))
    if on:
        for crate in ("resolve", "backend/codegen/optimizing/passes/simplify"):
            need(rows["//compiler/" + crate + ":" + crate.split("/")[-1]]["grind"], "missing grind records")
    (root / "summary.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
