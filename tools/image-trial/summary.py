# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Where the extra cold-build seconds went. Don't add overlapping rustc wall times."""

import json
import sys
from pathlib import Path
from statistics import mean

from compare import need, write


def build(directory):
    measured = json.loads((directory / "time.json").read_text())
    rows = [line.split() for line in (directory / "rustc").read_text().splitlines()]
    final = [row for row in rows if row[1] == "image"]
    need(len(final) == 1 and final[0][-1] == "0", "one successful final rustc required")
    final_wall = float(final[0][2])
    cpu = measured["user"] + measured["system"]
    final_cpu = float(final[0][3]) + float(final[0][4])
    return dict(
        total=measured["wall"],
        final=final_wall,
        outside_final=measured["wall"] - final_wall,
        cpu=cpu,
        final_cpu=final_cpu,
        outside_final_cpu=cpu - final_cpu,
        elab_cpu=sum(float(row[3]) + float(row[4]) for row in rows if row[1] == "antt_elab"),
    )


def builds(out):
    rows = {name: build(out / name) for name in ("A1", "B1", "B2", "A2")}
    delta = {k: mean(rows[b][k] - rows[a][k] for b, a in (("B1", "A1"), ("B2", "A2"))) for k in rows["A1"]}
    write(out / "builds.json", dict(seconds=rows, added=delta))
    print("Seconds added", delta)


if __name__ == "__main__":
    mode, folder = sys.argv[1:]
    {"builds": builds}[mode](Path(folder))
