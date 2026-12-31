#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""audit.py BEFORE AFTER: compares two runs of variants_test, each a folder with test.log and the notes of see.py in seen/.

It exits with 1 unless both ran the same programs and the same steps, and each step ended alike and said the same. The lists of
cases come from the logs, and not from the script.
"""

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

LIBRARY = ["core", "os", "access", "heap", "global", "alloc", "std"]


def cases(run):
    """Each line of the test's log about a case, a program or a failure, and how long each program took."""
    lines = (run / "test.log").read_text(encoding="utf-8", errors="replace").splitlines()
    kept = [it for it in lines if re.match(r"\S+ (proves:|fails: ) ", it) or it.startswith("FAILED") or "shouldn't" in it]
    took = {it[1]: int(it[2]) for line in lines if (it := re.fullmatch(r"(\w+) took (\d+) seconds", line))}
    (run / "cases.txt").write_text("\n".join(kept) + "\n", encoding="utf-8")
    return kept, took


def steps(run):
    """The notes of each step, by program, each with all that it said. A run's own folders lose their names, and AnTT's
    remark that memory is short goes, since that depends on what else runs."""
    found = {}
    for file in sorted((run / "seen").glob("*.jsonl")):
        rows = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
        for row in rows:
            text = (run / "seen" / file.stem / f"{row['number']:04}.txt").read_text(encoding="utf-8", errors="replace")
            text = re.sub(r"(?m)^antt: memory is short.*\n", "", text)
            text = re.sub(r"[^\s`\"'(]*/_tmp/[0-9a-f]+/", "TMP/", text)
            row["said"] = re.sub(r"[^\s`\"'(]*-sandbox/\d+/", "SANDBOX/", text)
        found[file.stem] = rows
    return found


def divided(row):
    """Processor seconds before the check, in it and after it, then AnTT's own sums for elaboration and the kernel."""
    parts = row.get("divided", {"before": row["cpu"], "in checks": 0.0, "after": 0.0})
    sums = [sum(it[place] for it in row["checks"]) / 1e6 for place in (4, 5)]
    return [parts["before"], parts["in checks"], parts["after"], *sums]


def shown(numbers):
    return "".join(f"{it:8.0f}" for it in numbers)


def main():
    before, after = map(Path, sys.argv[1:3])
    wrong = []
    (old_cases, old_took), (new_cases, new_took) = cases(before), cases(after)
    if old_cases != new_cases or not old_cases:
        wrong.append("the lists of cases differ")
    if any(it.startswith("FAILED") or "shouldn't" in it for it in old_cases + new_cases):
        wrong.append("a program failed")
    print(f"{len(old_cases)} and {len(new_cases)} lines about cases, {len(old_took)} and {len(new_took)} programs that ended")

    old, new = steps(before), steps(after)
    if old.keys() != new.keys() or not old:
        wrong.append(f"other programs: {sorted(old.keys() ^ new.keys())}")
    spent, errors = defaultdict(lambda: [0, 0.0, 0.0]), 0
    for program in sorted(old.keys() & new.keys()):
        one, two = old[program], new[program]
        if len(one) != len(two):
            wrong.append(f"{program}: {len(one)} and {len(two)} steps")
        for a, b in zip(one, two):
            name = f"{program} {a['number']} {a['crate']} {a['step']}"
            if any(a[key] != b[key] for key in ("crate", "step", "status")):
                wrong.append(f"{name}: ended with {a['status']}, and then {b['crate']} {b['step']} with {b['status']}")
            elif a["said"] != b["said"]:
                wrong.append(f"{name}: says something else")
                changed = Counter(b["said"].splitlines()) - Counter(a["said"].splitlines())
                gone = Counter(a["said"].splitlines()) - Counter(b["said"].splitlines())
                wrong += [f"    only before: {it}" for it in list(gone)[:6]] + [f"    only after: {it}" for it in list(changed)[:6]]
            errors += len(re.findall(r"(?m)^error", b["said"]))
            row = spent["library" if a["crate"] in LIBRARY else "programs", a["step"]]
            row[0] += 1
            row[1] += a["cpu"]
            row[2] += b["cpu"]
    print(f"{sum(map(len, new.values()))} steps, with {errors} errors in the second run")

    print("\nprocessor minutes, before and after")
    for (whose, step), (count, a, b) in sorted(spent.items(), key=lambda it: -it[1][1]):
        print(f"  {whose:9}{step:18}{count:5} steps{a / 60:8.1f}{b / 60:8.1f}")
    totals = [sum(it[place] for it in spent.values()) / 60 for place in (1, 2)]
    print(f"  {'all':38}{totals[0]:8.1f}{totals[1]:8.1f}")

    limits = json.loads(Path(__file__).with_name("limits.json").read_text(encoding="utf-8"))
    proofs = [sum(spent["library", step][place] for step in ("contracts", "theorem")) for place in (1, 2)]
    if proofs[0] and totals[0]:
        low, high = limits["expected"]["library, after over before"]
        print(f"  the library's contracts and theorems take {proofs[1] / proofs[0]:.2f} of before, expected {low} to {high}")
        is_gain = totals[1] <= totals[0] * limits["a gain, after over before in a part"]
        print(f"  all steps take {totals[1] / totals[0]:.2f} of before: {'a gain' if is_gain else 'NO GAIN'}")

    print("\neach program's seconds, before and after")
    for program in sorted(old_took, key=lambda it: -old_took[it]):
        print(f"  {program:20}{old_took[program]:6}{new_took.get(program, -1):6}")

    print("\nthe library's proofs, before and after: declarations checked, those of them from records, and processor seconds")
    print("before AnTT's check, in it and after it. The last two are AnTT's sums for elaboration and kernel. Those are elapsed times of tasks that ran side")
    print("by side, so on a machine with more threads than processors they come out too high.")
    from_records = defaultdict(Counter)
    for program, rows in sorted(new.items()):
        for a, b in zip(old.get(program, []), rows):
            if "again" not in b:
                continue
            print(f"  {program} {b['number']} {b['crate']} {b['step']}, status {b['status']}")
            for name, row in (("before", a), ("after", b)):
                checked, taken = (sum(it[place] for it in row["checks"]) for place in (2, 3))
                from_records[program, name] += Counter(checked=checked, taken=taken)
                rest = f"cpu {row['cpu']:.0f}, {row['kib'] >> 10} MiB, {row['options']}"
                print(f"    {name:7}{checked:8}{taken:8} {shown(divided(row))}   {rest}")
            why = Counter()
            for row in b["again"].values():
                why[" ".join(map(str, row[1:]))] += row[0]
            print(f"    made again: {len(b['again'])} of {b['modules']} modules, declarations in them by reason: {dict(why)}")
            refused = [name for name, row in b["again"].items() if "refused" in row]
            count = len(re.findall(r"(?m)^error", b["said"]))
            print(f"    {count} errors, {len(refused)} new files with a refusal: {' '.join(refused[:6])}")
            # The build passed, so none of its files has a refusal, and an error has to come from what this step checked. AnTT
            # may leave a refused module's earlier file as it was, so the files alone can't say this, and what they say was
            # made again can be too little.
            if b["status"] and b["checks"] and not sum(it[2] for it in b["checks"]):
                wrong.append(f"{program} {b['number']}: AnTT checked nothing, and yet the step failed after its check")
            if b["checks"] and not b["samples"]:
                wrong.append(f"{program} {b['number']}: its processor time couldn't be sampled")

    print("\ndeclarations of the library that were checked again, and how many of them came from records")
    for (program, name), count in sorted(from_records.items()):
        print(f"  {program:15}{name:7}{count['checked']:9}{count['taken']:9}{count['taken'] / max(count['checked'], 1):7.1%}")

    print("\nWRONG:" if wrong else "\nboth runs say the same")
    for line in wrong:
        print(" ", line)
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
