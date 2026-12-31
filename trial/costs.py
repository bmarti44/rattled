#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""costs.py SEEN...: what a proof costs that also writes records of single declarations, by the notes of see.py for cost_core and
cost_std. Those have each proof twice from nothing, as in a build, and twice over files that AnTT can't use, for which it makes
records. The second kind also opens and refuses each of those files, which a compiler that is told to make records wouldn't."""

import json
import re
import sys
from pathlib import Path


def millis(line, what):
    return sum(float(it) for it in re.findall(rf"([\d.]+) ms {what}", line))


def main():
    for folder in map(Path, sys.argv[1:]):
        for file in sorted(folder.glob("cost_*.jsonl")):
            rows = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
            rows = [it for it in rows if "again" in it]
            assert rows and all(it["status"] == 0 and it["checks"] for it in rows), file
            for step in ("contracts", "theorem"):
                print(f"\n{rows[0]['crate']} {step}: processor seconds before, in and after AnTT's check, all, elapsed, and MiB")
                mean = {"nothing": [], "spoiled": []}
                for row in (it for it in rows if it["step"] == step):
                    checked, taken = (sum(it[place] for it in row["checks"]) for place in (2, 3))
                    parts = " ".join(f"{row['divided'][it]:7.1f}" for it in ("before", "in checks", "after"))
                    print(f"  {row['label']:10}{parts} {row['cpu']:8.1f}{row['elapsed']:8.1f}{row['kib'] >> 10:7}   {checked} checked, "
                          f"{taken} from records, {row['packs'][0]} packs with {row['packs'][1] / 1e6:.1f} MB")  # fmt: skip
                    if (way := row["label"].partition("-")[2]) in mean:
                        mean[way].append((row["cpu"], checked, row["packs"]))
                assert [len(it) for it in mean.values()] == [2, 2] and all(it[2][0] for it in mean["spoiled"]), file
                old, new = (sum(it[0] for it in mean[way]) / 2 for way in ("nothing", "spoiled"))
                each = (new - old) / mean["spoiled"][0][1] * 1000
                print(f"  records take {new - old:.1f} s, {new / old:.3f} of before, {each:.2f} ms for each declaration")
                print(f"  packs in the build's way: {mean['nothing'][0][2][0]}")
                for row in (it for it in rows if it["step"] == step and it["label"] == "said"):
                    lines = (folder / file.stem / f"{row['number']:04}.txt").read_text(encoding="utf-8", errors="replace").splitlines()
                    lines = [it for it in lines if "new record(s) made" in it]
                    made = sum(int(it) for line in lines for it in re.findall(r"(\d+) new record\(s\) made", line))
                    print(f"  AnTT says: {made} records in {len(lines)} modules, {millis(' '.join(lines), 'making them') / 1000:.1f} s making them")
                    print("    " + "\n    ".join(sorted(lines, key=lambda it: -millis(it, "making them"))[:3]))


main()
