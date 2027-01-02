# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Times each proving step in three separate builds on one machine, in the order old, buffers, names, names, buffers, old.

Each of the six passes makes everything from nothing in a folder of its own. So the two passes of a build have to leave the same files. Files of different builds
differ in the stamp of their prover and in what is made from it, so those are compared by name only, and control.py's image answers for their bytes.
"""

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from forms import FORMS, STEPS, differences, left_by, prepared, words_of, write

ORDER = (*FORMS, *reversed(FORMS))
# Processor minutes of a whole run by kind of step, from run 53167619358 (twenty/where/BY-STEP.md).
WHOLE_RUN = {"large": 1089.1, "contracts": 354.0, "verdict": 323.1, "logic": 100.1}
MORE_ROUNDS = 2


def timed(command, cwd, env, name, work, out):
    """It gives wall, user and system seconds, and the most KiB that a process had."""
    os.sync()
    time.sleep(1)
    log, timer = work / "timed.log", out / f"{name}.time"
    with open(log, "wb") as stream:
        status = subprocess.run(
            ["/usr/bin/time", "-f", "%e %U %S %M", "-o", timer, *command], cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT
        ).returncode
    if status:
        print(log.read_text(errors="replace")[-3000:])
        raise SystemExit(f"{name} ended with {status}")
    values = [float(word) for word in timer.read_text().split()]
    print(name, "wall, user, system, KiB:", *values, flush=True)
    return values


def folder_of(work, turn):
    return work / f"pass-{turn + 1}-{ORDER[turn]}"


def one_step(rattles, cwd, actions, work, out, label, turn, name, again=False):
    form, folder = ORDER[turn], folder_of(work, turn)
    words, env = actions[label]
    if again:
        # (its output stands already, and this one goes beside it)
        given, beside = words_of(folder, label, words), work / "beside"
        beside.mkdir()
        target = beside / Path(given[given.index("--output") + 1]).name
        given[given.index("--output") + 1] = str(target)
        before, where = set(), beside
    else:
        before, where = {it.name for it in folder.iterdir()}, folder
        prepared(folder, label)
        given = words_of(folder, label, words)
    values = timed([rattles[form], *given], cwd, env, name, work, out)
    return values, left_by(where, label, before)


def run(rattles, cwd, actions, work, out, keeps):
    """Of the passes in `keeps` the caches stay, for the kernels."""
    assert set(actions) == set(STEPS)
    rows, left = [], {}
    for turn in range(len(ORDER)):
        folder_of(work, turn).mkdir()
    for label in STEPS:
        for turn, form in enumerate(ORDER):
            values, left[label, turn] = one_step(rattles, cwd, actions, work, out, label, turn, f"{label}-{turn + 1}-{form}")
            rows.append([label, 0, turn, form, *values])
            for cache in folder_of(work, turn).glob("*.cache"):
                if turn not in keeps:
                    shutil.rmtree(cache)
        for turn in range(len(FORMS)):
            other = len(ORDER) - 1 - turn
            unlike = differences(left[label, turn], left[label, other])
            assert not unlike, (label, ORDER[turn], "two runs leave different files", unlike[:8])
            write(out / f"{label}.{ORDER[turn]}.files", left[label, turn])
            # (a name may come from the stamp, so this only tells)
            apart = left[label, turn].keys() ^ left[label, 0].keys()
            print(label, ORDER[turn], len(left[label, turn]), "entries, both passes the same;", len(apart), "named otherwise than in old", flush=True)
    for more in range(1, MORE_ROUNDS + 1):
        for turn, form in enumerate(ORDER):
            values, found = one_step(rattles, cwd, actions, work, out, "contracts", turn, f"contracts-more{more}-{turn + 1}-{form}", again=True)
            shutil.rmtree(work / "beside")
            assert not differences(found, left["contracts", turn]), (more, form)
            rows.append(["contracts", more, turn, form, *values])
    (out / "rows.json").write_text(json.dumps(rows) + "\n")
    table(rows, out)


def table(rows, out):
    lines = ["step\tform\tpasses\twall s\tCPU s\tgreatest KiB\tCPU against old %\tfirst half %\tsecond half %"]
    gains = {}
    for label in STEPS:
        mine = [row for row in rows if row[0] == label]
        half = {}
        for form in FORMS:
            these = [row for row in mine if row[3] == form]
            cpu = [row[5] + row[6] for row in these]
            half[form] = (
                sum(cpu) / len(cpu),
                *(sum(c for c, row in zip(cpu, these) if (row[2] < 3) == first) for first in (True, False)),
            )
            less = [100 * (1 - mine_ / old) for mine_, old in zip(half[form], half["old"])]
            gains[label, form] = less
            wall, most = sum(row[4] for row in these) / len(these), max(row[7] for row in these)
            lines.append(f"{label}\t{form}\t{len(these)}\t{wall:.2f}\t{half[form][0]:.2f}\t{most:.0f}\t" + "\t".join(f"{it:.2f}" for it in less))
    lines += ["", "processor minutes of a whole run, calculated from the steps of core and the small program\tboth halves\tfirst half\tsecond half"]
    for what, one, other in (("buffers against old", "buffers", "old"), ("names against buffers", "names", "buffers"), ("names against old", "names", "old")):
        saved = [sum(WHOLE_RUN[label] * (gains[label, one][i] - gains[label, other][i]) / 100 for label in WHOLE_RUN) for i in range(3)]
        lines.append(f"{what}\t" + "\t".join(f"{it:.1f}" for it in saved))
    text = "\n".join(lines) + "\n"
    (out / "table.tsv").write_text(text)
    print(text, flush=True)
