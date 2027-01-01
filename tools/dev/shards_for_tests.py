# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Good runs of variants_test for the tests of whoever reads its results."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import variant_shards

LABEL = "//tests/programs:variants_test"


def line(share, shard, of, *programs):
    """What a shard says at the end, as note_shard of variants.sh writes it."""
    return f"{variant_shards.SAID}\tshare={share}\tshard={shard}\tof={of}\tprograms={' '.join(programs)}"


def logs(share="1/1", of=4):
    """What each shard of a share finished, of all programs that there are. variants.sh divides them by what they cost."""
    number, shares = map(int, share.split("/"))
    its = variant_shards.programs()[number - 1 :: shares]
    return [line(share, shard, of, *its[shard - 1 :: of]) for shard in range(1, of + 1)]


def kept(share="1/1"):
    """The same as the results of a part keep it."""
    return variant_shards.ran(((1, shard, 1), [said]) for shard, said in enumerate(logs(share), 1))


def event(folder, said, shard, run=1, attempt=1, status="PASSED"):
    """What Bazel writes of one attempt of a shard with this log."""
    log = Path(folder, f"{run}-{shard}-{attempt}.log")
    log.write_text(f"{said}\n", encoding="utf-8")
    which = {"label": LABEL, "run": run, "shard": shard, "attempt": attempt}
    return {
        "id": {"testResult": which},
        "testResult": {"status": status, "testActionOutput": [{"name": "test.log", "uri": log.resolve().as_uri()}]},
    }


def summary(runs=1, shards=4, status="PASSED"):
    """Bazel's word for all runs and shards together, with the number of each."""
    said = {"overallStatus": status, "runCount": runs, "shardCount": shards, "totalRunDurationMillis": "1200"}
    return {"id": {"testSummary": {"label": LABEL}}, "testSummary": said}


def passed_events(folder, share="1/1"):
    """All events of a share that passed."""
    return [*(event(folder, said, shard) for shard, said in enumerate(logs(share), 1)), summary()]
