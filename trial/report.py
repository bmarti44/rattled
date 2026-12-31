#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""report.py FOLDER: what the jobs measured, from the artifacts out-*. It fails if anything is missing, if a theorem's files differ
between images, or if something was not refused."""

import sys
from pathlib import Path
from statistics import mean

GROUPS = {"undivided": ("today", "one", "two"), "divided": ("today", "whole-4", "one-4", "two-4")}
CRATES, ROUNDS, REFUSED = ("types", "syntax", "traits"), (1, 2), ("one", "two-4")
root, wrong, outputs = Path(sys.argv[1]), [], {}


def read(name):
    try:
        text = (root / name).read_text()
    except OSError:
        text = ""
    if not text.strip():
        wrong.append(f"{name} is missing or empty")
    return text


def total(rows, arm, n, which):
    return sum(rows[arm, crate, n][which] for crate in CRATES)


print("## Three theorems, seconds of the whole command, and processor seconds in brackets\n")
for group, arms in GROUPS.items():
    here, rows = f"out-times-{group}", {}
    before = len(wrong)
    machine = read(f"{here}/lscpu").partition("Model name:")[2].partition("\n")[0].strip()
    for arm in arms:
        for crate in CRATES:
            for n in ROUNDS:
                folder = f"{here}/times/{arm}-{n}-{crate}"
                last = (read(f"{folder}/time").splitlines() or [""])[-1].split(",")
                read(f"{folder}/check")
                outputs.setdefault(crate, {})[group, arm, n] = read(f"{folder}/outputs")
                if len(last) == 5 and last[4] == "0":
                    rows[arm, crate, n] = float(last[0]), float(last[1]) + float(last[2])
                else:
                    wrong.append(f"{folder} has no time, or its command failed")
    if len(wrong) != before:
        print(f"{group}: not whole\n")
        continue
    print(f"{group}: {machine}\n")
    print(
        "| Image |",
        *(f"{crate} |" for crate in CRATES),
        "All | All, processor | Against today: whole | processor | Rounds apart by |",
    )
    print("|---|" + "---|" * (len(CRATES) + 5))

    for arm in arms:
        cells = [", ".join("{:.0f} ({:.0f})".format(*rows[arm, crate, n]) for n in ROUNDS) for crate in CRATES]
        sums = [mean(total(rows, arm, n, which) for n in ROUNDS) for which in (0, 1)]
        old = [mean(total(rows, "today", n, which) for n in ROUNDS) for which in (0, 1)]
        apart = abs(total(rows, arm, 1, 1) / total(rows, arm, 2, 1) - 1)
        print(f"| {arm} |", *(f"{it} |" for it in cells), f"{sums[0]:.0f} | {sums[1]:.0f} |", end=" ")
        print(f"{sums[0] / old[0] - 1:+.1%} | {sums[1] / old[1] - 1:+.1%} | {apart:.1%} |")
    print()
for crate, found in outputs.items():
    here = [{files for (it, _, _), files in found.items() if it == group} for group in GROUPS]
    same = all(len(it) == 1 and all(it) for it in here)
    print(f"- {crate}: {'the same files with every image and in both rounds' if same else 'OTHER FILES'}", end="")
    print(f"{', and on both machines' if len(set.union(*here)) == 1 else ', but not on both machines'}" if same else "")
    if not same:
        wrong.append(f"{crate}'s files differ or are missing")

print("\n## What has to be refused\n")
for arm in REFUSED:
    lines = read(f"out-refuse-{arm}/refused/{arm}").splitlines()
    passed = sum(" PASSED" in line for line in lines)
    print(f"- {arm}: {passed} of 6 tests passed")
    if passed != 6 or len(lines) != 6:
        wrong += [f"{arm}: {line}" for line in lines if " PASSED" not in line] or [f"{arm}: {len(lines)} tests"]
if wrong:
    sys.exit("\n".join(["", "error: this isn't whole or isn't right:", *wrong]))
