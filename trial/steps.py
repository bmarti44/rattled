# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Read complete fresh reports only, and require both successful independent rechecks."""

import gzip
import json
import re
import sys
from pathlib import Path

LABELS = ("//library/core:core", "//library/std:std", "//compiler/resolve:resolve")
# Of rattle/logic/checker/tests/src/Refusals.antt: a body that passes, and three that fail at step 3, 4 and 4.
NUMBERED = ("in_turn", "while_lent", "after_its_end", "revived")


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
            totals = [a - b for a, b in zip(totals, row)]
            blocks[-1][words[2]] = dict(count=row[0], reused=row[1], elab=row[6], kernel=row[7])
    need(pid is None and len(blocks) == 1 and "needs.lemma" in blocks[0], "no unique complete report", crate)
    need(blocks[0]["needs.lemma"]["reused"] == 0 and blocks[0]["needs.lemma"]["elab"] > 0, "no fresh lemmas")
    return blocks[0]


def less(one, two):
    return f"{one} > {two}, {two - one:+} ({100 * (two - one) / one:+.3f} %)" if one else f"{one} > {two}"


def collect(out):
    """Puts together what there is, and says what isn't. Returns what is wrong."""
    summary, bad = {"A": {}, "C": {}}, []

    def read(what, work):
        try:
            return work()
        except (OSError, ValueError, KeyError) as error:
            bad.append(f"{what}: {error!r}")

    for arm, its in summary.items():
        for label in LABELS:
            crate = label.split(":")[-1]
            details = its[crate] = {}
            log = read(f"{arm} the reports", lambda a=arm: gzip.decompress((out / f"{a}.families.gz").read_bytes()).decode())
            if rows := log and read(f"{arm} {crate}", lambda it=label, c=crate, text=log: families(theorem(text, it), c)):
                details["families"] = rows
                details.update({k: sum(r[k] for r in rows.values()) for k in ("elab", "kernel", "count", "reused")})
            for kernel in ("new", "proved"):
                file = out / f"{arm}-{crate}-{kernel}.json"
                if found := read(file.name, lambda f=file: json.loads(f.read_text())):
                    details[kernel] = found["own_steps"]
        for kernel in ("new", "proved"):
            file = out / f"{arm}-tests-{kernel}.json"
            if found := read(file.name, lambda f=file: json.loads(f.read_text())):
                its[f"refusals {kernel}"] = found["each"]
    (out / "steps.json").write_text(json.dumps(summary, indent=1, sort_keys=True))

    a, c = summary.values()
    print("Steps without and with the change")
    for crate in (label.split(":")[-1] for label in LABELS):
        x, y = a[crate], c[crate]
        for k, what in (("elab", "elaboration"), ("kernel", "the kernel in the build"), ("new", "Judge"), ("proved", "Proved")):
            if k in x and k in y:
                print(f"  {crate}, {what}: {less(x[k], y[k])}")
        if "families" in x and "families" in y:
            one, two = ({k: (v["count"], v["reused"]) for k, v in it["families"].items()} for it in (x, y))
            if one != two:
                bad.append(f"different declaration counts in {crate}")
            for k in sorted(one.keys() & two.keys()):
                m, n = (it["families"][k]["elab"] + it["families"][k]["kernel"] for it in (x, y))
                if m != n:
                    print(f"    {k}: {less(m, n)}")
    for kernel in ("refusals new", "refusals proved"):
        if kernel in a and kernel in c:
            x, y = a[kernel], c[kernel]
            if x.keys() != y.keys():
                bad.append(f"other tests: {sorted(x.keys() ^ y.keys())[:5]}")
            both = sorted(x.keys() & y.keys(), key=lambda n: y[n] - x[n])
            print(f"  {kernel}, {len(both)} items: {less(sum(x.values()), sum(y.values()))}")
            named = [n for n in both if n.removesuffix(".@unfolding").rpartition(".")[2] in NUMBERED and ".Refusals." in n]
            for n in dict.fromkeys([*named, *both[:5], *both[-15:]]):
                print(f"    {n}: {less(x[n], y[n])}")
    tests = [read(f"{it}.tests", lambda i=it: (out / f"{i}.tests").read_bytes()) for it in "AC"]
    if not tests[0] or tests[0] != tests[1]:
        bad.append("the two arms didn't pass the same tests of refusals")
    return bad


if __name__ == "__main__":
    sys.exit("\n".join(["error: not everything is there, or alike:", *wrong]) if (wrong := collect(Path(sys.argv[1]))) else 0)
