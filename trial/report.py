#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""report.py FOLDER: what the jobs measured, from the artifacts out-*. It fails if an image can't be made twice with the same bytes,
if a theorem's files differ, or if something is missing."""

import json
import sys
from pathlib import Path
from statistics import mean

ARMS = "today", "whole-4", "one", "one-4", "two", "two-4"
STAGES = "fresh", "facade", "elaborator"
root, wrong = Path(sys.argv[1]), []


def one(pattern):
    found = sorted(root.glob(pattern))
    if len(found) != 1:
        wrong.append(f"{len(found)} of {pattern}")
        return None
    return found[0]


def seconds(file):
    return float(file.read_text().split(",")[0])


print("## Making the image, in seconds\n")
print("| Image | After | Whole step | Crates before the last | Facade | Units | Taken as they were | Last link | Bytes |")
print("|---|---|---|---|---|---|---|---|---|")
for arm in ARMS:
    for stage in STAGES:
        maker = {"today": "today", "whole-4": "whole"}.get(arm, arm.removesuffix("-4"))
        if not (folder := one(f"out-{maker}/{arm}/{stage}")):
            continue
        steps = [json.loads(line) for line in (folder / "steps").read_text().splitlines()]
        crates = {it["crate"]: it["seconds"] for it in steps if it.get("crate", "___") != "___"}
        units = {it["step"].removeprefix("unit "): it for it in steps if it.get("step", "").startswith("unit ")}
        made = ", ".join(f"{name} {it['seconds']}" for name, it in units.items() if not it.get("taken"))
        taken = ", ".join(name for name, it in units.items() if it.get("taken"))
        others = sum(it for name, it in crates.items() if name not in ("antt_facade", "image"))
        last = next((it["seconds"] for it in steps if it.get("step") == "last link"), crates.get("image"))
        row = arm, stage, seconds(folder / "time"), round(others, 1), crates.get("antt_facade", ""), made, taken, last
        print("|", *(f"{it} |" for it in row), (folder / "bytes").read_text().strip(), "|")
        wanted = {("one", "facade"): {"all"}, ("two", "facade"): {"below", "elaborator"}, ("two", "elaborator"): {"below"}}
        if arm[:3] in ("one", "two") and {it for it in units if units[it].get("taken")} != wanted.get((arm[:3], stage), set()):
            wrong.append(f"{arm} after {stage} took other units than it should: {taken}")
print("\nThe crates are compiled beside each other, so their sum is more than the time. An arm that ends with -4 uses the crates")
print("that the one before it has compiled.\n")

print("## The same bytes from two machines\n")
for arm in ARMS[1:]:
    maker = "whole" if arm == "whole-4" else arm.removesuffix("-4")
    first, second = one(f"out-{maker}/{arm}/fresh/sha256"), one(f"out-again/{arm}/fresh/sha256")
    if first and second:
        same = first.read_text() == second.read_text()
        print(f"- {arm}: {'yes' if same else 'NO'}")
        if not same:
            wrong.append(f"{arm} has other bytes on another machine")
if file := one("out-today/today/as-with-links"):
    links = file.read_text().strip()
    print(f"- today's image from the list of sources, against the one that an earlier run made with links: {links}")
    if links != "same":
        wrong.append("today's image isn't the one made with links")

print("\n## Three theorems, seconds of the whole command, and processor seconds in brackets\n")
for group in sorted(root.glob("out-times-*")):
    rows, outputs = {}, {}
    for folder in sorted(group.glob("times/*")):
        arm, round_, crate = folder.name.rsplit("-", 2)
        wall, user, system = map(float, (folder / "time").read_text().splitlines()[-1].split(",")[:3])
        rows.setdefault((arm, crate), {})[int(round_)] = wall, user + system, (folder / "check").read_text().split()
        outputs.setdefault(crate, {})[arm, round_] = (folder / "outputs").read_text()
    crates = sorted({crate for _, crate in rows})
    arms = [arm for arm in ARMS if (arm, crates[0]) in rows] if crates else []
    if len(crates) != 3 or any(len(it) != 2 for it in rows.values()) or len(rows) != 3 * len(arms):
        wrong.append(f"{group.name} isn't whole")
        continue
    machine = (group / "lscpu").read_text().partition("Model name:")[2].splitlines()[0].strip()
    print(f"{group.name.removeprefix('out-times-')}: {machine}\n")
    print("| Image |", *(f"{crate} |" for crate in crates), "All, processor | Against today | The two rounds differ by |")
    print("|---|" + "---|" * (len(crates) + 3))
    for arm in arms:
        cells = [", ".join(f"{rows[arm, crate][n][0]:.0f} ({rows[arm, crate][n][1]:.0f})" for n in (1, 2)) for crate in crates]
        total = {n: sum(rows[arm, crate][n][1] for crate in crates) for n in (1, 2)}
        old = {n: sum(rows["today", crate][n][1] for crate in crates) for n in (1, 2)}
        share, apart = mean(total.values()) / mean(old.values()) - 1, abs(total[1] / total[2] - 1)
        print(f"| {arm} |", *(f"{it} |" for it in cells), f"{mean(total.values()):.0f} | {share:+.1%} | {apart:.1%} |")
    for crate, found in outputs.items():
        if len({*found.values()}) != 1:
            wrong.append(f"{group.name}: {crate}'s files differ between images")
    print("\nEach theorem left the same files with all images.\n" if not any(group.name in it for it in wrong) else "")

print("## What has to be refused\n")
for arm in ("one", "two-4"):
    if file := one(f"out-refuse-{arm}/refused/{arm}"):
        print(f"- {arm}: {file.read_text().count('PASSED')} of 6 tests passed")
if wrong:
    sys.exit("\n".join(["", "error: this isn't whole or isn't right:", *wrong]))
